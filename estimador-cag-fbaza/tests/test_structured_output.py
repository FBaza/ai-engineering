"""Tests de integracion de D-049: `validar_formato` (revive D-041/D-042) y
Actor-Critic-Boss desacoplado de tier (funciona tambien con texto libre).

Tests de INTEGRACION reales (llaman al LLM de verdad), mismo patron que
tests/test_sessions.py.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_validar_formato_false_es_texto_libre_sin_structured_output() -> None:
    """Comportamiento por defecto IDENTICO a antes de D-049: sin validar_formato, no hay structured_output."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Backend en Django para un sistema de reservas de salas de reuniones.",
                "project_type": "internal_tool",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["structured_output"] is None
    assert cuerpo["actor_critic_boss"] is None
    assert isinstance(cuerpo["text"], str) and len(cuerpo["text"]) > 0


async def test_validar_formato_true_produce_schema_valido_segun_output_format() -> None:
    """D-049: con validar_formato=True, la respuesta valida contra el schema de phases_table."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Plataforma de e-learning con videos, quizzes y certificados.",
                "project_type": "web_saas",
                "detail_level": "medium",
                "output_format": "phases_table",
                "validar_formato": "true",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["structured_output"] is not None
    assert "phases" in cuerpo["structured_output"]
    assert len(cuerpo["structured_output"]["phases"]) > 0
    assert "total_hours" in cuerpo["structured_output"]


async def test_actor_critic_boss_funciona_en_texto_libre_sin_tier() -> None:
    """D-049: ACB ya NO depende de tier - se puede aplicar a texto libre (validar_formato=False)."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Backend en FastAPI para un marketplace de servicios locales, con pagos y mensajeria.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
                "apply_actor_critic_boss": "true",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["structured_output"] is None  # sigue siendo texto libre, no JSON
    assert cuerpo["actor_critic_boss"] is not None
    assert cuerpo["actor_critic_boss"]["accepted_by"] in {
        "critic_clean",
        "boss_accept",
        "boss_synthesize",
        "max_iterations_reached",
    }
    assert isinstance(cuerpo["text"], str) and len(cuerpo["text"]) > 0


async def test_validar_formato_y_actor_critic_boss_combinados() -> None:
    """D-049: los 4 estados son independientes - aqui los dos ejes activos a la vez."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Pipeline de datos que ingiere ventas diarias de varias tiendas y genera un dashboard.",
                "project_type": "data_pipeline",
                "detail_level": "medium",
                "output_format": "line_items",
                "validar_formato": "true",
                "apply_actor_critic_boss": "true",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["structured_output"] is not None
    assert "items" in cuerpo["structured_output"]
    assert cuerpo["actor_critic_boss"] is not None
