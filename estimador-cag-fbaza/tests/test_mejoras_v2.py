"""Regresiones de los fallos hallados al revisar el stress test 1 (D-064). LLM simulado: sin coste."""

import asyncio
import io
import json
import time

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app
from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import ConversationTurnRequest
from app.services import llm_service, llm_wrapper
from app.sessions import (
    MAX_HECHOS,
    ConversationHistory,
    MemoryUpdate,
    ProjectMetadata,
    actualizar_metadata_heuristica,
    obtener_sesion,
)

DATOS = {
    "transcript": "Una tienda online con pagos",
    "project_type": "web_saas",
    "detail_level": "summary",
    "output_format": "narrative",
}


class LLMSimulado:
    def __init__(self) -> None:
        self.memoria = "{}"
        self.finish = "stop"
        self.espera = 0.0
        self.principales: list[list[dict]] = []
        self.extracciones: list[str] = []

    def __call__(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        time.sleep(self.espera)
        es_memoria = response_format is not None
        if es_memoria:
            self.extracciones.append(mensajes[0]["content"])
        else:
            self.principales.append(mensajes)
        return {
            "estimation": self.memoria if es_memoria else "Estimacion de prueba",
            "model": "m",
            "provider": "p",
            "tokens_in": 10,
            "tokens_out": 5,
            "cost_usd": 0.001 if es_memoria else 0.01,
            "latency_ms": 100.0 if es_memoria else 1000.0,
            "finish_reason": "stop" if es_memoria else self.finish,
            "fallback_used": False,
        }


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> LLMSimulado:
    simulado = LLMSimulado()
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", simulado)
    return simulado


def _cliente() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test")


async def _url(cliente: AsyncClient, ruta: str = "estimate") -> str:
    sid = (await cliente.post("/api/v1/sessions")).json()["session_id"]
    return f"/api/v1/sessions/{sid}/{ruta}"


def _sesion(url: str):
    return obtener_sesion(url.split("/")[4])


# --- Historial


def test_historial_acotado_en_tokens_y_conserva_el_ultimo_turno() -> None:
    historial = ConversationHistory()
    for i in range(6):
        historial.add_turn(f"turno {i}", "x" * 3000)
    assert historial.tokens_estimados() <= get_settings().MAX_HISTORY_TOKENS
    assert historial.turns[-2].content == "turno 5"
    historial.add_turn("gigante", "x" * 100_000)
    assert [t.role for t in historial.turns] == ["user", "assistant"]
    assert historial.turns[0].content == "gigante"


@pytest.mark.asyncio
async def test_M5_se_cuentan_los_turnos_que_ya_no_recibe_el_modelo(llm: LLMSimulado) -> None:
    async with _cliente() as c:
        url = await _url(c)
        olvidados = [(await c.post(url, data=DATOS)).json()["observation"]["turns_forgotten"] for _ in range(8)]
    assert olvidados == [0] * 6 + [1, 2]


# --- Memoria


@pytest.mark.parametrize(
    "frase",
    ["Queremos un rediseño", "El usuario vuelve", "Vista rectangular", "Mantenimiento reactivo", "Con guardrails"],
)
def test_no_inventa_tecnologias_por_subcadena(frase: str) -> None:
    assert actualizar_metadata_heuristica(ProjectMetadata(), frase, "").mentioned_technologies == []


def test_el_equipo_que_dice_el_usuario_prevalece_sobre_el_del_asistente() -> None:
    memoria = actualizar_metadata_heuristica(ProjectMetadata(), "Facturacion", "Recomiendo un equipo de 3 personas.")
    assert memoria.assumed_team_size == 3
    memoria = actualizar_metadata_heuristica(memoria, "El equipo sera de 2 desarrolladores.", "Con 5 personas mejor.")
    assert memoria.assumed_team_size == 2
    memoria = actualizar_metadata_heuristica(memoria, "La usaran 50 personas.", "")
    assert memoria.assumed_team_size == 2


def test_solo_el_usuario_puede_recuperar_una_tecnologia_descartada() -> None:
    memoria = actualizar_metadata_heuristica(ProjectMetadata(), "Frontend en React", "")
    memoria = actualizar_metadata_heuristica(memoria, "Ya no usamos React, vamos a Angular", "De acuerdo, sin React.")
    memoria = actualizar_metadata_heuristica(memoria, "Anade modo oscuro", "Mas sencillo que en React.")
    assert memoria.mentioned_technologies == ["angular"]
    memoria = actualizar_metadata_heuristica(memoria, "Al final volvemos a React", "")
    assert "react" in memoria.mentioned_technologies
    assert memoria.discarded_technologies == []


def test_alcance_estricto_no_se_confunde_con_alcance_es() -> None:
    memoria = actualizar_metadata_heuristica(ProjectMetadata(), "", "Un alcance estricto (recomendado urgentemente).")
    assert memoria.agreed_scope is None


def test_memory_update_corrige_un_hecho_y_mantiene_el_tope() -> None:
    memoria = ProjectMetadata(additional_facts=["Con SSO", "Presupuesto: 30.000 EUR"], mentioned_technologies=["React"])
    cambios = MemoryUpdate(
        facts_corrected=[{"number": 2, "new_text": "Presupuesto: 80.000 EUR"}], technologies_discarded=["react"]
    )
    nueva = cambios.aplicar(memoria)
    assert nueva.additional_facts == ["Con SSO", "Presupuesto: 80.000 EUR"]
    assert nueva.mentioned_technologies == []
    assert nueva.discarded_technologies == ["react"]
    assert memoria.additional_facts[1] == "Presupuesto: 30.000 EUR"
    sin_sso = MemoryUpdate(facts_corrected=[{"number": 1, "new_text": None}, {"number": 9, "new_text": "x"}]).aplicar(memoria)
    assert sin_sso.additional_facts == ["Presupuesto: 30.000 EUR"]
    llena = MemoryUpdate(facts_added=[f"hecho {i}" for i in range(MAX_HECHOS + 10)]).aplicar(memoria)
    assert len(llena.additional_facts) == MAX_HECHOS


@pytest.mark.asyncio
async def test_la_memoria_sigue_viva_tras_20_turnos_y_llega_al_prompt(llm: LLMSimulado) -> None:
    async with _cliente() as c:
        url = await _url(c)
        for i in range(20):
            llm.memoria = json.dumps({"facts_added": [f"Requisito {i}"], "technologies_added": None})
            r = await c.post(url, data={**DATOS, "metadata_source": "llm_extractor"})
            assert r.status_code == 200
    assert len(_sesion(url).project_metadata_llm.additional_facts) == 20
    assert "Requisito 18" in llm.principales[-1][0]["content"]


@pytest.mark.asyncio
async def test_fallo_del_extractor_es_visible_y_no_filtra_contenido(
    llm: LLMSimulado, capsys: pytest.CaptureFixture
) -> None:
    async with _cliente() as c:
        url = await _url(c)
        llm.memoria = '{"facts_added": "ClienteSecreto SA"}'
        r = await c.post(url, data=DATOS)
        assert r.status_code == 200
        assert r.json()["observation"]["memory_updated"] is False
        assert _sesion(url).memoria_llm_al_dia is False
        salida = capsys.readouterr().out
        assert "metadata_llm_extractor_failed" in salida
        assert "ClienteSecreto" not in salida
        llm.memoria = "{}"
        await c.post(url, data=DATOS)
        assert _sesion(url).memoria_llm_al_dia is True


@pytest.mark.asyncio
async def test_observacion_suma_la_extraccion_y_avisa_si_se_corta(llm: LLMSimulado) -> None:
    llm.finish = "length"
    async with _cliente() as c:
        cuerpo = (await c.post(await _url(c), data=DATOS)).json()
    assert cuerpo["truncated"] is True
    assert cuerpo["observation"]["cost_usd"] == 0.01
    assert cuerpo["observation"]["total_cost_usd"] == pytest.approx(0.011)
    assert cuerpo["observation"]["total_latency_ms"] == 1100


# --- Servidor


@pytest.mark.asyncio
async def test_sesiones_distintas_en_paralelo_y_misma_sesion_en_exclusiva(llm: LLMSimulado) -> None:
    llm.espera = 0.3
    async with _cliente() as c:
        urls = [await _url(c) for _ in range(3)]
        inicio = time.perf_counter()
        respuestas = await asyncio.gather(*[c.post(u, data=DATOS) for u in urls])
        assert [r.status_code for r in respuestas] == [200] * 3
        assert time.perf_counter() - inicio < 1.5  # en serie serian al menos 1,8 s

        tarea = asyncio.create_task(c.post(urls[0], data=DATOS))
        await asyncio.sleep(0.1)
        inicio = time.perf_counter()
        assert (await c.get("/health")).status_code == 200
        assert time.perf_counter() - inicio < 0.2
        assert (await c.post(urls[0], data=DATOS)).status_code == 409
        assert (await tarea).status_code == 200
    assert _sesion(urls[0]).total_turns == 2


@pytest.mark.asyncio
async def test_tras_un_error_la_sesion_queda_libre_y_el_turno_no_cuenta(
    llm: LLMSimulado, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(*_args, **_kwargs):
        raise llm_wrapper.LLMServiceError("caido")

    async with _cliente() as c:
        url = await _url(c)
        monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", falla)
        assert (await c.post(url, data=DATOS)).status_code == 502
        monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", llm)
        r = await c.post(url, data=DATOS)
    assert r.json()["observation"]["turn_index"] == 1


class SinCache:
    def buscar(self, *_args) -> None:
        return None

    def guardar(self, *_args) -> None:
        return None


@pytest.mark.asyncio
async def test_streaming_entrega_los_trozos_en_orden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm_service, "_obtener_cache", SinCache)
    monkeypatch.setattr(llm_wrapper, "generar_estimacion_streaming", lambda *_a, **_k: (iter(["uno", "dos"]), {}))
    cuerpo = {**DATOS, "description": DATOS["transcript"]}
    async with _cliente() as c:
        texto = (await c.post("/api/v1/estimate/stream", json=cuerpo)).text
        malo = (await c.post("/api/v1/estimate/stream", params={"prompt_version": "no_existe"}, json=cuerpo)).text
    assert texto.index("uno") < texto.index("dos") < texto.index("estimation_done")
    assert "estimation_error" in malo


# --- Entradas invalidas


@pytest.mark.asyncio
@pytest.mark.parametrize("ruta", ["estimate", "estimate-tiered"])
async def test_entradas_invalidas_dan_422_sin_repetir_el_contenido(llm: LLMSimulado, ruta: str) -> None:
    async with _cliente() as c:
        url = await _url(c, ruta)
        largo = await c.post(url, data={**DATOS, "transcript": "secreto" * 400})
        pdf = await c.post(url, data=DATOS, files={"attachments": ("roto.pdf", b"no soy un pdf", "application/pdf")})
        docx = await c.post(url, data=DATOS, files={"attachments": ("roto.docx", b"tampoco", "application/msword")})
    assert [largo.status_code, pdf.status_code, docx.status_code] == [422, 422, 422]
    assert "secreto" not in largo.text
    assert llm.principales == []


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["." * 2, "v1/" + "." * 2 + "/v2", "no_existe", ""])
async def test_prompt_version_es_una_lista_cerrada(llm: LLMSimulado, version: str) -> None:
    async with _cliente() as c:
        r = await c.post(await _url(c), params={"prompt_version": version}, data=DATOS)
    assert r.status_code == 422
    assert "FBaza" not in r.text


# --- Adjuntos


def _pdf(texto: str, paginas: int = 1) -> bytes:
    import pymupdf

    documento = pymupdf.open()
    for _ in range(paginas):
        documento.new_page().insert_textbox((40, 40, 560, 800), texto, fontsize=6)
    return documento.tobytes()


@pytest.mark.asyncio
async def test_adjunto_normal_entra_entero_y_el_enorme_se_recorta_avisando(llm: LLMSimulado) -> None:
    async with _cliente() as c:
        url = await _url(c)
        pdf = io.BytesIO(_pdf("Integracion Zarathustra. " * 200))
        normal = (await c.post(url, data=DATOS, files={"attachments": ("spec.pdf", pdf, "application/pdf")})).json()
        assert normal["attachments_truncated"] is False
        assert normal["observation"]["attachments_total_chars"] > 2000
        assert "Zarathustra" in llm.principales[-1][-1]["content"]
        assert len(llm.extracciones[-1]) < 12_000

        pdf = io.BytesIO(_pdf("Requisito largo. " * 400, paginas=20))
        enorme = (await c.post(url, data=DATOS, files={"attachments": ("spec.pdf", pdf, "application/pdf")})).json()
    assert enorme["attachments_truncated"] is True
    assert enorme["observation"]["attachments_total_chars"] < 61_000


@pytest.mark.parametrize("version", ["v1", "v2", "v3"])
def test_todas_las_versiones_de_prompt_incluyen_los_adjuntos(version: str) -> None:
    request = ConversationTurnRequest(
        description="ok",
        project_type="web_saas",
        detail_level="summary",
        output_format="narrative",
        attachments_text="CONTENIDO-ADJUNTO",
    )
    _system, user = render_estimation_prompt(request, version=version)
    assert "CONTENIDO-ADJUNTO" in user


# --- Respuesta estructurada


def test_los_totales_los_suma_el_codigo_y_la_duracion_va_en_orden() -> None:
    from app.schemas.estimation import OutputFormat
    from app.schemas.structured_output import esquema_estimacion_completa

    fase = {"name": "API", "hours": 10, "cost_eur": 550, "confidence_pct": 80}
    estimacion = esquema_estimacion_completa(OutputFormat.PHASES_TABLE)(
        phases=[fase, fase], total_hours=999, total_cost_eur=1, duration_weeks_range=(5, 3), assumptions=[]
    )
    assert (estimacion.total_hours, estimacion.total_cost_eur) == (20, 1100)
    assert estimacion.duration_weeks_range == (3, 5)


def test_la_edicion_manual_de_la_ficha_llega_al_prompt() -> None:
    from app.sessions import crear_sesion

    sesion = crear_sesion()
    sesion.editar_memoria("Ledger", 2, "", ["Python", " "], ["Presupuesto: 80.000 EUR", ""])
    assert sesion.metadata_activa().additional_facts == ["Presupuesto: 80.000 EUR"]
    request = ConversationTurnRequest(
        description="ok", project_type="web_saas", detail_level="summary", output_format="narrative"
    )
    system, _user = render_estimation_prompt(request, version="v3", project_metadata=sesion.metadata_activa())
    assert "80.000 EUR" in system


@pytest.mark.parametrize(
    ("cita", "equipo"),
    [("Somos  4 desarrolladores", 4), ("equipo de 4 personas", None), (None, None), ("", None)],
    ids=["lo dice el usuario", "lo propone el asistente", "sin cita", "cita vacia"],
)
@pytest.mark.parametrize("version", ["v3", "v4"])
def test_desde_v4_el_equipo_solo_cuenta_si_lo_dice_el_usuario(monkeypatch: pytest.MonkeyPatch, version: str, cita: str | None, equipo: int | None) -> None:
    respuesta = {"assumed_team_size": 4, "development_team_quote": cita, "facts_added": ["Una web"]}
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", lambda *a, **k: {
        "estimation": json.dumps(respuesta), "cost_usd": 0.0, "latency_ms": 1.0, "finish_reason": "stop",
    })
    memoria, info = llm_service.actualizar_metadata_llm_extractor(ProjectMetadata(), "Una web. Somos 4\ndesarrolladores.", "Con un equipo de 4 personas.", prompt_version=version)
    assert info["ok"] and memoria.additional_facts == ["Una web"]
    assert memoria.assumed_team_size == (equipo if version == "v4" else 4)
