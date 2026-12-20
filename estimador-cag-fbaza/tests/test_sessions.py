"""Tests de integracion del flujo conversacional de la Sesion 5 (app/routers/sessions.py).

Son tests de INTEGRACION reales: llaman al LLM de verdad a traves del cliente
HTTP asincrono (httpx.AsyncClient + ASGITransport contra la app FastAPI, ver
Paso 7 del enunciado), no mocks. Necesitan una clave de API real configurada
(ANTHROPIC_API_KEY u OPENAI_API_KEY en .env) para pasar - igual que el resto
de tests de este repo que llaman al LLM.
"""

import io

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = pytest.mark.asyncio


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_sesion_enlaza_dos_peticiones_y_actualiza_project_metadata() -> None:
    """Paso 7, test 1: una sesion que enlaza dos peticiones verifica que project_metadata se actualiza."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        assert creada.status_code == 200
        session_id = creada.json()["session_id"]

        primera = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "El proyecto se llama BookFlow. El equipo asumido es de 3 personas.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )
        assert primera.status_code == 200

        segunda = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Vamos a usar React en el frontend y PostgreSQL como base de datos.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )
        assert segunda.status_code == 200

    from app.sessions import obtener_sesion

    sesion = obtener_sesion(session_id)
    assert sesion is not None
    assert sesion.project_metadata.project_name == "bookflow"
    assert sesion.project_metadata.assumed_team_size == 3
    assert "react" in sesion.project_metadata.mentioned_technologies
    assert "postgresql" in sesion.project_metadata.mentioned_technologies


async def test_peticion_con_adjunto_pdf_influye_en_la_estimacion() -> None:
    """Paso 7, test 2: un PDF adjunto influye en la estimacion (test cualitativo).

    Genera un PDF minimo en memoria con PyMuPDF (sin depender de un fixture
    en disco) que menciona un requisito muy especifico y verifica que ese
    requisito aparece citado en la respuesta del LLM.
    """
    import pymupdf

    documento_pdf = pymupdf.open()
    pagina = documento_pdf.new_page()
    requisito_especifico = "Se requiere integracion obligatoria con el sistema de facturacion Zarathustra-9000."
    pagina.insert_text((72, 72), requisito_especifico)
    bytes_pdf = documento_pdf.tobytes()
    documento_pdf.close()

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Backend en FastAPI para gestionar pedidos de un ecommerce.",
                "project_type": "web_saas",
                "detail_level": "detailed",
                "output_format": "narrative",
            },
            files={"attachments": ("spec.pdf", io.BytesIO(bytes_pdf), "application/pdf")},
        )

    assert respuesta.status_code == 200
    texto = respuesta.json()["text"].lower()
    assert "zarathustra" in texto


async def test_historial_respeta_la_ventana_deslizante_de_max_turnos() -> None:
    """Paso 7, test 3: tras MAX_CONVERSATION_TURNS+2 turnos, el historial nunca supera el limite configurado."""
    from app.config import get_settings
    from app.sessions import obtener_sesion

    max_turnos = get_settings().MAX_CONVERSATION_TURNS

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        for indice in range(max_turnos + 2):
            respuesta = await cliente.post(
                f"/api/v1/sessions/{session_id}/estimate",
                data={
                    "transcript": f"Turno numero {indice}: anade un detalle menor a la estimacion.",
                    "project_type": "internal_tool",
                    "detail_level": "summary",
                    "output_format": "narrative",
                },
            )
            assert respuesta.status_code == 200

    sesion = obtener_sesion(session_id)
    assert sesion is not None
    assert len(sesion.history.turns) == max_turnos * 2
