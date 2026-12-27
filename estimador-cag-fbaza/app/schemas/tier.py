"""Schemas del patron 'tier' (Sesion 5, L3): salida estructurada distinta por perfil de usuario.

Ver la leccion "Prompts adaptativos por perfil de usuario: el patron tier" y
DECISIONS.md D-047. Los tres schemas de salida (DeveloperEstimate, PmEstimate,
ExecutiveEstimate) y sus campos siguen literalmente los ejemplos de la
leccion: la sofisticacion del patron esta en la decision arquitectonica
(tier -> template + schema), no en inventar campos nuevos.
"""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.estimaciones import REGLA_DURACION, semanas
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


# --- Desde v4 el modelo da horas y el codigo pone las semanas (D-075, D-076) ---


class FaseEnHoras(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    risk_level: Literal["low", "medium", "high"]


class HitoTrasFase(BaseModel):
    name: str
    after_phase: int = Field(..., ge=1)


class PmEnHoras(RespuestaPorPerfil):
    phases: list[FaseEnHoras] = Field(..., min_length=1)
    milestones: list[HitoTrasFase]
    roles: list[str]
    blockers: list[str]

    @model_validator(mode="after")
    def _hitos_en_fases_existentes(self) -> "PmEnHoras":
        if any(h.after_phase > len(self.phases) for h in self.milestones):
            raise ValueError(f"after_phase debe estar entre 1 y {len(self.phases)}")
        return self

    def con_semanas(self, equipo: int | None) -> dict:
        personas = equipo or REGLA_DURACION["personas_por_defecto"]
        por_semana = personas * REGLA_DURACION["horas_semana"]
        total = round(sum(f.hours for f in self.phases), 1)
        return {
            "answer": self.answer,
            "phases": [{"name": f.name, "weeks": round(f.hours / por_semana, 1), "risk_level": f.risk_level} for f in self.phases],
            "milestones": [
                {"name": h.name, "week": round(sum(f.hours for f in self.phases[: h.after_phase]) / por_semana, 1)} for h in self.milestones
            ],
            "team_composition": {"roles": self.roles, "size": personas},
            "duration_weeks_range": list(semanas(total, personas)),
            "duration_basis": _base(total, equipo),
            "blockers": self.blockers,
        }


class ExecutiveEnHoras(RespuestaPorPerfil):
    headline_cost_range: CostRange
    total_hours: float = Field(..., ge=0)
    confidence_level: Literal["low", "medium", "high"]
    top_three_risks: list[str]
    go_no_go_recommendation: str

    def con_semanas(self, equipo: int | None) -> dict:
        minimo, maximo = semanas(self.total_hours, equipo or REGLA_DURACION["personas_por_defecto"])
        return {
            "answer": self.answer,
            "headline_cost_range": self.headline_cost_range.model_dump(),
            "headline_duration_range": {"min_weeks": minimo, "max_weeks": maximo},
            "duration_basis": _base(self.total_hours, equipo),
            "confidence_level": self.confidence_level,
            "top_three_risks": self.top_three_risks,
            "go_no_go_recommendation": self.go_no_go_recommendation,
        }


def _base(horas: float, equipo: int | None) -> str:
    personas = equipo or REGLA_DURACION["personas_por_defecto"]
    texto = f"{horas:g} horas de trabajo y {personas} {'persona' if personas == 1 else 'personas'}"
    return texto if equipo else f"{texto} (supuesto: no consta el tamaño del equipo)"


ESQUEMAS_EN_HORAS: dict[str, type[PmEnHoras] | type[ExecutiveEnHoras]] = {
    Tier.PM.value: PmEnHoras,
    Tier.EXECUTIVE.value: ExecutiveEnHoras,
}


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
