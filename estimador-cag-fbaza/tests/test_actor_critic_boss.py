"""Tests de integracion del patron Actor-Critic-Boss (Sesion 5, L5, D-048).

Tests de INTEGRACION reales (llaman al LLM de verdad, varias veces por test:
Actor + Critic + posible Boss/reintento), mismo patron que tests/test_sessions.py.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_actor_critic_boss_opt_in_devuelve_traza_y_respeta_el_limite_de_iteraciones() -> None:
    """Paso 4 de la leccion verificado con una llamada real: con apply_actor_critic_boss=True
    aparece la traza (iterations_used, accepted_by, trace), y nunca supera ACTOR_CRITIC_MAX_ITERATIONS."""
    from app.config import get_settings

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": (
                    "Backend en FastAPI para un marketplace de servicios locales, con pagos, "
                    "mensajeria entre usuarios y un panel de administracion."
                ),
                "project_type": "web_saas",
                "tier": "developer",
                "apply_actor_critic_boss": "true",
            },
        )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    traza = cuerpo["actor_critic_boss"]
    assert traza is not None
    assert traza["accepted_by"] in {"critic_clean", "boss_accept", "boss_synthesize", "max_iterations_reached"}
    assert 1 <= traza["iterations_used"] <= get_settings().ACTOR_CRITIC_MAX_ITERATIONS
    assert len(traza["trace"]) == traza["iterations_used"]
    # Sigue siendo una estimacion valida del tier pedido.
    assert "components" in cuerpo["structured_output"]


async def test_sin_actor_critic_boss_no_hay_traza() -> None:
    """Por defecto (opt-in, D-048) no se aplica ACB: el campo viene vacio y la llamada es mas barata."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate-tiered",
            data={
                "transcript": "Pipeline de datos que ingiere ventas diarias de varias tiendas y genera un dashboard.",
                "project_type": "data_pipeline",
                "tier": "pm",
            },
        )

    assert respuesta.status_code == 200
    assert respuesta.json()["actor_critic_boss"] is None
