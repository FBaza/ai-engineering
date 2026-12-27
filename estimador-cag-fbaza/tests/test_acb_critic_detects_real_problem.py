"""Prueba que el Critic de Actor-Critic-Boss detecta un problema REAL (Fase 0,
D-056/D-057) - cierra el pendiente anotado en BACKLOG.md desde la Sesion 5 en
directo (2026-12-22): hasta ahora `tests/test_actor_critic_boss.py` solo
verificaba que el mecanismo "corre" (opt-in, limite de iteraciones, salida
valida), nunca que el Critic reaccione a una estimacion deliberadamente mala.

Dos niveles:
1. El Critic aislado (`_run_critic`, llamada real a Haiku) sobre un candidato
   fabricado a mano (evals/acb_bad_candidates.py) - aisla la pregunta "¿el
   Critic ve el problema?" sin que el Actor (no determinista) estorbe.
2. El ciclo completo `run_actor_critic_boss()` con el Actor monkeypatcheado
   para devolver el candidato malo en el primer intento: verifica que el
   Boss, tras el feedback del Critic, NO acepta sin mas ("accept") - alguno
   de "iterate"/"synthesize" debe salir.
"""

from __future__ import annotations

import pytest

from app.services.actor_critic_boss import _generar_candidato, _run_critic, run_actor_critic_boss
from app.sessions import ProjectMetadata
from evals.acb_bad_candidates import BAD_CANDIDATES

pytestmark = [pytest.mark.eval, pytest.mark.integration]


def _contexto(bad) -> dict:
    return {"user_prompt": bad.context, "memoria": ProjectMetadata(), "versiones": None, "mensajes_anteriores": []}


@pytest.mark.parametrize("bad", BAD_CANDIDATES, ids=[b.id for b in BAD_CANDIDATES])
def test_critic_detecta_el_problema_fabricado(bad) -> None:
    metadatos: dict = {}
    feedback = _run_critic(contexto=_contexto(bad), candidate_text=bad.candidate_json, metadatos=metadatos)

    assert feedback.issues, f"El Critic no detecto ningun problema en {bad.id} ({bad.razon})"
    categorias_detectadas = {issue.category for issue in feedback.issues}
    assert bad.categoria_esperada in categorias_detectadas, (
        f"{bad.id}: se esperaba la categoria '{bad.categoria_esperada}' entre las detectadas {categorias_detectadas}. "
        f"Issues: {[i.detail for i in feedback.issues]}"
    )


def test_boss_no_acepta_sin_mas_un_candidato_con_error_aritmetico(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ciclo completo: el Actor (monkeypatcheado) entrega el candidato con el
    error aritmetico ya fabricado; se verifica que, tras el feedback real del
    Critic, el Boss no decide "accept" sin mas en la primera iteracion."""
    bad = next(b for b in BAD_CANDIDATES if b.id == "acb-bad-01-arithmetic-error")

    llamadas = {"n": 0}

    def _actor_falso(messages, max_tokens, schema_cls, proveedor_preferido=None, prompt_version="v3"):
        llamadas["n"] += 1
        if llamadas["n"] == 1:
            return bad.candidate_json, {"tokens_in": 10, "tokens_out": 10, "cost_usd": 0.0, "latency_ms": 1.0, "model": "fake", "provider": "fake", "fallback_used": False}
        # En una posible segunda vuelta (accion "iterate"), se deja que el actor
        # falso devuelva el mismo candidato: lo que importa aqui es la decision
        # del Boss en la PRIMERA vuelta, no si el ciclo entero converge.
        return _generar_candidato(messages, max_tokens, schema_cls, proveedor_preferido, prompt_version)

    monkeypatch.setattr("app.services.actor_critic_boss._generar_candidato", _actor_falso)

    from app.schemas.structured_output import PhasesTableEstimate

    _, _, traza = run_actor_critic_boss(
        messages=[{"role": "user", "content": bad.context}],
        max_tokens=1500,
        contexto=_contexto(bad),
        schema_cls=PhasesTableEstimate,
    )

    primera_accion = traza.trace[0].boss_action
    assert primera_accion != "accept", (
        f"El Boss acepto sin mas un candidato con un error aritmetico de 10x (40h de fases vs 400h de total). "
        f"Traza completa: {traza.trace}"
    )
