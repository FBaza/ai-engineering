"""Acceso, limite de peticiones, borrado y configuracion segura. LLM simulado: sin coste."""

from datetime import datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app import security, sessions
from app.config import Settings, get_settings
from app.main import app, crear_app
from app.services import llm_wrapper
from app.sessions import crear_sesion, obtener_sesion

CLAVE = "clave-de-prueba-larga"
DATOS = {
    "transcript": "Una tienda online con pagos",
    "project_type": "web_saas",
    "detail_level": "summary",
    "output_format": "narrative",
}


def _cliente(aplicacion=app) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=aplicacion, raise_app_exceptions=False), base_url="http://test")


@pytest.fixture
def ajustes(monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = get_settings()
    for campo in ("API_ACCESS_KEY", "RATE_LIMIT_PER_MINUTE", "APP_ENV"):
        monkeypatch.setattr(settings, campo, getattr(settings, campo))
    security._peticiones.clear()
    return settings


@pytest.mark.asyncio
async def test_con_clave_configurada_solo_health_es_publico(ajustes: Settings) -> None:
    ajustes.API_ACCESS_KEY = CLAVE
    async with _cliente() as c:
        assert (await c.get("/health")).status_code == 200
        assert (await c.post("/api/v1/sessions")).status_code == 401
        assert (await c.post("/api/v1/sessions", headers={"X-API-Key": "otra"})).status_code == 401
        assert (await c.post("/api/v1/estimate", json={**DATOS, "description": "x" * 30})).status_code == 401
        assert (await c.post("/api/v1/sessions", headers={"X-API-Key": CLAVE})).status_code == 200


@pytest.mark.asyncio
async def test_limite_de_peticiones_devuelve_429_con_espera(ajustes: Settings) -> None:
    ajustes.RATE_LIMIT_PER_MINUTE = 2
    async with _cliente() as c:
        codigos = [(await c.post("/api/v1/sessions")).status_code for _ in range(2)]
        bloqueada = await c.post("/api/v1/sessions")
    assert codigos == [200, 200]
    assert bloqueada.status_code == 429
    assert 0 < int(bloqueada.headers["Retry-After"]) <= 61


@pytest.mark.asyncio
async def test_borrar_una_sesion_elimina_sus_datos(ajustes: Settings) -> None:
    async with _cliente() as c:
        sid = (await c.post("/api/v1/sessions")).json()["session_id"]
        assert (await c.delete(f"/api/v1/sessions/{sid}")).status_code == 204
        assert obtener_sesion(sid) is None
        assert (await c.delete(f"/api/v1/sessions/{sid}")).status_code == 404


def test_las_sesiones_muy_antiguas_se_purgan() -> None:
    antigua, archivada = crear_sesion(), crear_sesion()
    retencion = get_settings().SESSION_RETENTION_HOURS
    antigua.updated_at = datetime.utcnow() - timedelta(hours=retencion + 1)
    archivada.updated_at = datetime.utcnow() - timedelta(hours=retencion - 1)
    crear_sesion()
    assert antigua.session_id not in sessions._sesiones
    assert archivada.session_id in sessions._sesiones


def test_produccion_exige_clave_de_acceso() -> None:
    with pytest.raises(ValidationError, match="API_ACCESS_KEY"):
        Settings(_env_file=None, ANTHROPIC_API_KEY="x", APP_ENV="production", API_ACCESS_KEY=None)
    Settings(_env_file=None, ANTHROPIC_API_KEY="x", APP_ENV="production", API_ACCESS_KEY=CLAVE)


@pytest.mark.asyncio
async def test_la_documentacion_no_se_publica_en_produccion(ajustes: Settings) -> None:
    ajustes.APP_ENV = "production"
    async with _cliente(crear_app()) as c:
        assert [(await c.get(r)).status_code for r in ("/docs", "/redoc", "/openapi.json")] == [404] * 3


@pytest.mark.asyncio
async def test_el_error_del_proveedor_no_llega_al_cliente(ajustes: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    def falla(*_args, **_kwargs):
        raise llm_wrapper.LLMServiceError("Clave de API invalida: sk-ant-secreta")

    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", falla)
    async with _cliente() as c:
        sid = (await c.post("/api/v1/sessions")).json()["session_id"]
        r = await c.post(f"/api/v1/sessions/{sid}/estimate", data=DATOS)
    assert r.status_code == 502
    assert "sk-ant" not in r.text
