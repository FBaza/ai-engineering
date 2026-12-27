"""Schemas del patron 'tier' (Sesion 5, L3): salida estructurada distinta por perfil de usuario.

Ver la leccion "Prompts adaptativos por perfil de usuario: el patron tier" y
DECISIONS.md D-047. Los tres schemas de salida (DeveloperEstimate, PmEstimate,
ExecutiveEstimate) y sus campos siguen literalmente los ejemplos de la
leccion: la sofisticacion del patron esta en la decision arquitectonica
(tier -> template + schema), no en inventar campos nuevos.
"""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.actor_critic_boss import ActorCriticBossTrace
from app.schemas.estimation import ProjectType, ReferenceProject, TurnObservation


class Tier(str, Enum):
    """Perfil de usuario que determina que estructura de salida recibe (ver app/sessions.py).

    Vive en la sesion, no en cada peticion del cliente (Anti-patron 1 de la
    leccion: 'el tier vive en el frontend'). Sigue sin ser una fuente de
    confianza real porque este proyecto no tiene autenticacion ni backend de
    negocio (ver DECISIONS.md D-047) - es la mejor aproximacion posible sin
    esas piezas, no el patron completo de la leccion.
    """

    DEVELOPER = "developer"
    PM = "pm"
    EXECUTIVE = "executive"


class RespuestaPorPerfil(BaseModel):
    answer: str = Field("", description="Respuesta directa al ultimo mensaje")


class ComponentEstimate(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    notes: str | None = None


class DeveloperEstimate(RespuestaPorPerfil):
    """Salida para el tier 'developer': desglose tecnico por componente."""

    components: list[ComponentEstimate]
    technical_risks: list[str]
    stack_assumptions: list[str]
    uncertainty_drivers: list[str]
    total_hours_range: tuple[float, float]


class Milestone(BaseModel):
    name: str
    # float, no int: el LLM expresa a veces una semana intermedia (p. ej.
    # "3.5" para mitad de la semana 4) - mismo motivo que TeamComposition.size.
    week: float = Field(..., ge=0)


class TeamComposition(BaseModel):
    roles: list[str]
    # float, no int: el LLM a veces expresa dedicacion parcial (p. ej. "1.5"
    # para medio QA compartido con otro proyecto) - una estimacion real
    # admite esa fraccion, forzar a entero solo rompia la validacion.
    size: float = Field(..., gt=0)


class PhaseEstimate(BaseModel):
    name: str
    weeks: float = Field(..., ge=0)
    risk_level: Literal["low", "medium", "high"]


class PmEstimate(RespuestaPorPerfil):
    """Salida para el tier 'pm': fases, hitos y composicion de equipo."""

    phases: list[PhaseEstimate]
    milestones: list[Milestone]
    team_composition: TeamComposition
    duration_weeks_range: tuple[float, float]
    blockers: list[str]


class CostRange(BaseModel):
    min_eur: float = Field(..., ge=0)
    max_eur: float = Field(..., ge=0)


class DurationRange(BaseModel):
    min_weeks: float = Field(..., ge=0)
    max_weeks: float = Field(..., ge=0)


class ExecutiveEstimate(RespuestaPorPerfil):
    """Salida para el tier 'executive': cifras agregadas y recomendacion go/no-go."""

    headline_cost_range: CostRange
    headline_duration_range: DurationRange
    confidence_level: Literal["low", "medium", "high"]
    top_three_risks: list[str]
    go_no_go_recommendation: str


TIER_CONFIG: dict[str, dict] = {
    Tier.DEVELOPER.value: {"template": "developer.j2", "schema": DeveloperEstimate},
    Tier.PM.value: {"template": "pm.j2", "schema": PmEstimate},
    Tier.EXECUTIVE.value: {"template": "executive.j2", "schema": ExecutiveEstimate},
}


class TieredEstimationRequest(BaseModel):
    """Peticion de estimacion por tier: mas simple que EstimationRequest.

    Sin `detail_level` ni `output_format`: el tier ya decide la estructura de
    salida (ver la leccion, seccion 5: 'adaptar un sistema CAG a perfiles
    distintos significa adaptar la estructura de salida, no solo el tono'),
    asi que esos dos campos quedarian huerfanos aqui.
    """

    description: str = Field(..., min_length=2, max_length=2000)
    project_type: ProjectType
    reference_projects: list[ReferenceProject] | None = None
    attachments_text: str = Field("", exclude=True)


class TieredEstimationResponse(BaseModel):
    tier: Tier
    structured_output: dict = Field(..., description="La salida validada contra el schema del tier (DeveloperEstimate/PmEstimate/ExecutiveEstimate), como dict")
    request_id: str
    prompt_version: str
    model: str
    provider: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    cache_hit: bool = False
    fallback_used: bool = False
    actor_critic_boss: ActorCriticBossTrace | None = Field(
        None, description="Presente solo si se pidio apply_actor_critic_boss=True"
    )
    attachments_truncated: bool = False
    observation: TurnObservation | None = None
