"""Schemas del patron Actor-Critic-Boss (Sesion 5, L5). Ver app/services/actor_critic_boss.py
y DECISIONS.md D-048 para el razonamiento de las simplificaciones frente al patron
'puro' de la leccion (Boss generico por tier, en vez de un schema de salida
distinto por cada tier)."""

from typing import Literal

from pydantic import BaseModel, Field


class CriticIssue(BaseModel):
    """Un problema detectado por el Critic en la estimacion del Actor.

    Estructurado (categoria + severidad + campo + detalle), no texto libre:
    la leccion marca como anti-patron que el Critic devuelva un parrafo que
    el Boss tenga que interpretar (ver Anti-patron 2 de la leccion).
    """

    category: Literal["arithmetic_error", "missing_component", "inconsistency_with_metadata", "incomplete", "other"]
    severity: Literal["critical", "major", "minor"]
    field: str | None = None
    detail: str


class CriticFeedback(BaseModel):
    issues: list[CriticIssue] = Field(default_factory=list)


class BossDecision(BaseModel):
    """Decision del Boss: que hacer con la estimacion del Actor tras el feedback del Critic.

    `corrected_output` (solo con action="synthesize"): el texto completo
    corregido, no un parche de campos (D-049, generalizacion sobre el
    diseño original de D-048). Antes era `corrected_fields: dict`, un parche
    de campos JSON — pero eso solo tiene sentido cuando hay un schema detras
    (Tier). Desde que Actor-Critic-Boss se aplica tambien a texto libre (sin
    schema, ver D-049), un parche de "campos a sobrescribir" no tiene
    sentido sobre una cadena de texto: el Boss devuelve siempre la version
    final completa, que quien llama valida contra un schema si lo hay, o usa
    tal cual si no lo hay.
    """

    action: Literal["accept", "iterate", "synthesize"]
    reasoning: str
    instructions_for_actor: str | None = None
    corrected_output: str | None = None


class ActorCriticIterationTrace(BaseModel):
    iteration: int
    critic_issues: list[str]
    boss_action: Literal["accept", "iterate", "synthesize"]


class ActorCriticBossTrace(BaseModel):
    """Traza transparente de una ejecucion del patron Actor-Critic-Boss.

    Vive aqui (no en app/schemas/tier.py, donde se definio originalmente en
    D-048) porque desde D-049 se usa tambien en EstimationResponse (texto
    libre, sin tier) - definirla en tier.py habria creado un import
    circular (tier.py ya importa de app.schemas.estimation).
    """

    applied: bool
    iterations_used: int
    accepted_by: Literal["critic_clean", "boss_accept", "boss_synthesize", "max_iterations_reached"]
    trace: list[ActorCriticIterationTrace]
