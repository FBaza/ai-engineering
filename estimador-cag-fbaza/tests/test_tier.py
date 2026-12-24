"""Tests de integracion del patron 'tier' (Sesion 5, L3, D-047).

Tests de INTEGRACION reales (llaman al LLM de verdad), mismo patron que
tests/test_sessions.py: necesitan una clave de API real configurada
(ANTHROPIC_API_KEY u OPENAI_API_KEY en .env).
"""

import io
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_tier_developer_devuelve_desglose_por_componente() -> None:
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "App móvil de reservas para un gimnasio, con pagos integrados y notificaciones push.",
                "project_type": "mobile_app",
                "tier": "developer",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["tier"] == "developer"
    salida = cuerpo["structured_output"]
    assert "components" in salida
    assert len(salida["components"]) > 0
    assert "total_hours_range" in salida


async def test_tier_executive_devuelve_cifras_agregadas_sin_desglose_tecnico() -> None:
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Plataforma web SaaS de gestión de inventario para pymes, con facturación integrada.",
                "project_type": "web_saas",
                "tier": "executive",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["tier"] == "executive"
    salida = cuerpo["structured_output"]
    assert "headline_cost_range" in salida
    assert "headline_duration_range" in salida
    assert salida["confidence_level"] in {"low", "medium", "high"}
    assert "components" not in salida  # no es el schema de developer


async def test_tier_vive_en_la_sesion_no_en_cada_peticion() -> None:
    """El tier persiste en la sesion: una peticion posterior sin `tier` mantiene el ultimo elegido."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Herramienta interna de seguimiento de incidencias para el equipo de soporte.",
                "project_type": "internal_tool",
                "tier": "pm",
            },
        )

        segunda = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Añade un modulo de reportes semanales a la misma herramienta.",
                "project_type": "internal_tool",
                # sin "tier": debe seguir usando "pm", el ya fijado en la sesion
            },
        )

    assert segunda.status_code == 200
    cuerpo = segunda.json()
    assert cuerpo["tier"] == "pm"
    assert "phases" in cuerpo["structured_output"]


async def test_tier_con_adjunto_pdf_influye_en_la_estimacion() -> None:
    """El endpoint /estimate-tiered admite adjuntos igual que /estimate (reusa construir_bloque_adjuntos,
    nunca verificado antes contra ESTE endpoint). Mismo patron que
    test_sessions.py::test_peticion_con_adjunto_pdf_influye_en_la_estimacion: PDF minimo en memoria con un
    requisito muy especifico, y se comprueba que aparece citado en la salida estructurada."""
    import pymupdf

    documento_pdf = pymupdf.open()
    pagina = documento_pdf.new_page()
    requisito_especifico = "Integracion obligatoria con el lector de tarjetas sanitarias Mediflex-7."
    pagina.insert_text((72, 72), requisito_especifico)
    bytes_pdf = documento_pdf.tobytes()
    documento_pdf.close()

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Backend en FastAPI para un sistema de citas médicas online.",
                "project_type": "web_saas",
                "tier": "developer",
            },
            files={"attachments": ("spec.pdf", io.BytesIO(bytes_pdf), "application/pdf")},
        )

    assert respuesta.status_code == 200
    salida_texto = json.dumps(respuesta.json()["structured_output"]).lower()
    assert "mediflex" in salida_texto


async def test_tier_con_adjunto_docx_influye_en_la_estimacion() -> None:
    """Mismo patron que el test anterior pero con un adjunto Word (.docx), nunca probado antes
    en TODO el proyecto (solo PDF estaba cubierto por tests hasta ahora, ver test_sessions.py)."""
    from docx import Document

    documento_docx = Document()
    requisito_especifico = "El sistema debe exportar los pagos mensuales al ERP Contavia-Plus en formato CSV."
    documento_docx.add_paragraph(requisito_especifico)
    buffer_docx = io.BytesIO()
    documento_docx.save(buffer_docx)
    buffer_docx.seek(0)

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Plataforma web SaaS de gestión de inventario para pymes.",
                "project_type": "web_saas",
                "tier": "pm",
            },
            files={
                "attachments": (
                    "spec.docx",
                    buffer_docx,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )

    assert respuesta.status_code == 200
    salida_texto = json.dumps(respuesta.json()["structured_output"]).lower()
    assert "contavia" in salida_texto
