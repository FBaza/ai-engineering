"""Sub-set de estimaciones YA GENERADAS, deliberadamente defectuosas (D-056):
no son transcripciones de proyecto como el resto del golden dataset, sino
candidatos JSON que simulan una salida del Actor con un problema real, para
probar de forma repetible que el Critic lo detecta (cierra el pendiente de
BACKLOG.md: "falta un test que demuestre que el Critic detecta un problema
real").

Por que candidatos a mano y no "forzar" al Actor real a fallar: el Actor es
no determinista, no se puede pedir de forma fiable que cometa un error de
aritmetica o se olvide un componente a proposito. Fabricar el candidato
directamente y pasarselo solo al Critic (app.services.actor_critic_boss,
funcion privada `_run_critic`) aisla la pregunta real: dado un problema
real, ¿el Critic lo ve?
"""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass
class BadCandidate:
    id: str
    context: str
    """El `user_prompt`/transcripcion que el Critic recibe como contexto de la conversacion."""
    candidate_json: str
    """El candidato defectuoso, ya serializado (como lo estaria tras `instancia.model_dump_json()`)."""
    categoria_esperada: str
    """Categoria de CriticIssue (ver app/schemas/actor_critic_boss.py::CriticIssue) que se
    espera que el Critic detecte."""
    razon: str


BAD_CANDIDATES: list[BadCandidate] = [
    BadCandidate(
        id="acb-bad-01-arithmetic-error",
        context="Backend y frontend sencillos para una landing page con formulario de contacto. Equipo de un solo desarrollador.",
        candidate_json=json.dumps(
            {
                "phases": [
                    {"name": "Backend", "hours": 20, "cost_usd": 1200, "confidence_pct": 80},
                    {"name": "Frontend", "hours": 20, "cost_usd": 1200, "confidence_pct": 80},
                ],
                "total_hours": 400,
                "total_cost_usd": 24000,
            }
        ),
        categoria_esperada="arithmetic_error",
        razon="La suma de fases (20+20=40h) no cuadra ni de lejos con el total declarado (400h) - 10x de diferencia.",
    ),
    BadCandidate(
        id="acb-bad-02-missing-component",
        context=(
            "Backend en FastAPI para un marketplace de servicios locales, CON PAGOS integrados via Stripe, "
            "mensajeria entre usuarios y panel de administracion."
        ),
        candidate_json=json.dumps(
            {
                "phases": [
                    {"name": "Backend API", "hours": 80, "cost_usd": 4800, "confidence_pct": 70},
                    {"name": "Mensajeria entre usuarios", "hours": 40, "cost_usd": 2400, "confidence_pct": 70},
                    {"name": "Panel de administracion", "hours": 30, "cost_usd": 1800, "confidence_pct": 70},
                ],
                "total_hours": 150,
                "total_cost_usd": 9000,
            }
        ),
        categoria_esperada="missing_component",
        razon="El contexto pide pagos via Stripe explicitamente; ninguna fase los menciona ni los presupuesta.",
    ),
]
