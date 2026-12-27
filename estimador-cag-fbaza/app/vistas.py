"""Las vistas por perfil de la estimacion vigente (desde v4, D-077).

Una conversacion tiene una sola estimacion (app/estimaciones.py). Aqui el modelo no da
horas, coste ni semanas: agrupa las tareas numeradas en componentes o fases, y el codigo
suma. Si falta una tarea, se repite o no existe, la respuesta se rechaza y se reintenta.
Hasta v3, cada vista es una estimacion aparte con las cifras del modelo (app/schemas/tier.py).
"""

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.estimaciones import REGLA_DURACION, ActualizacionEstimacion, Version, cambios_del_turno, esquema_actualizacion
from app.schemas.structured_output import LineItemsEstimate, PhaseRow
from app.schemas.tier import Tier


def con_margen(valor: float) -> int:
    """Extremo superior de los rangos de horas y coste: el mismo margen que la duracion."""
    return math.ceil(round(valor * (1 + REGLA_DURACION["margen_pct"] / 100), 6))


class Grupo(BaseModel):
    name: str
    task_ids: list[int] = Field(..., min_length=1)

    def horas(self, version: Version) -> float:
        return round(sum(t.hours for t in version.tasks if t.id in self.task_ids), 1)


class Componente(Grupo):
    notes: str | None = None


class Fase(Grupo):
    risk_level: Literal["low", "medium", "high"]


class Hito(BaseModel):
    name: str
    after_phase: int = Field(..., ge=1)


class VistaDeveloper(BaseModel):
    components: list[Componente] = Field(..., min_length=1)
    technical_risks: list[str]
    stack_assumptions: list[str]
    uncertainty_drivers: list[str]

    def grupos(self) -> list[Componente]:
        return self.components

    def datos(self, v: Version) -> dict:
        return {
            "total_hours_range": [v.total_hours, con_margen(v.total_hours)],
            "components": [{"name": c.name, "hours": c.horas(v), "notes": c.notes} for c in self.components],
            "technical_risks": self.technical_risks,
            "stack_assumptions": self.stack_assumptions,
            "uncertainty_drivers": self.uncertainty_drivers,
        }


class VistaPm(BaseModel):
    phases: list[Fase] = Field(..., min_length=1)
    milestones: list[Hito]
    roles: list[str]
    blockers: list[str]

    @model_validator(mode="after")
    def _hitos_en_fases_existentes(self) -> "VistaPm":
        if any(h.after_phase > len(self.phases) for h in self.milestones):
            raise ValueError(f"after_phase debe estar entre 1 y {len(self.phases)}")
        return self

    def grupos(self) -> list[Fase]:
        return self.phases

    def datos(self, v: Version) -> dict:
        por_semana = v.personas * REGLA_DURACION["horas_semana"]
        horas = [f.horas(v) for f in self.phases]
        return {
            "duration_weeks_range": list(v.duration_weeks_range),
            "duration_basis": _base_duracion(v),
            "phases": [{"name": f.name, "weeks": round(h / por_semana, 1), "risk_level": f.risk_level} for f, h in zip(self.phases, horas)],
            "milestones": [{"name": h.name, "week": round(sum(horas[: h.after_phase]) / por_semana, 1)} for h in self.milestones],
            "team_composition": {"roles": self.roles, "size": v.personas},
            "blockers": self.blockers,
        }


class VistaExecutive(BaseModel):
    confidence_level: Literal["low", "medium", "high"]
    top_three_risks: list[str]
    go_no_go_recommendation: str

    def grupos(self) -> None:
        return None  # solo totales: no reparte tareas

    def datos(self, v: Version) -> dict:
        minimo, maximo = v.duration_weeks_range
        return {
            "headline_cost_range": {"min_eur": v.total_cost_eur, "max_eur": con_margen(v.total_cost_eur)},
            "headline_duration_range": {"min_weeks": minimo, "max_weeks": maximo},
            "duration_basis": _base_duracion(v),
            "confidence_level": self.confidence_level,
            "top_three_risks": self.top_three_risks,
            "go_no_go_recommendation": self.go_no_go_recommendation,
        }


VISTAS: dict[str, type[VistaDeveloper] | type[VistaPm] | type[VistaExecutive]] = {
    Tier.DEVELOPER.value: VistaDeveloper,
    Tier.PM.value: VistaPm,
    Tier.EXECUTIVE.value: VistaExecutive,
}


def _base_duracion(v: Version) -> str:
    texto = f"{v.total_hours:g} horas de trabajo y {v.personas} {'persona' if v.personas == 1 else 'personas'}"
    return texto if v.team_size else f"{texto} (supuesto: no consta el tamaño del equipo)"


# --- Lo que devuelve el modelo ---------------------------------------------


class EstimacionPorTareas(LineItemsEstimate):
    items: list[PhaseRow] = Field(..., min_length=1)


def _comprobar_reparto(vista: VistaDeveloper | VistaPm | VistaExecutive, ids: set[int]) -> None:
    grupos = vista.grupos()
    if grupos is None:
        return
    puestas = [i for g in grupos for i in g.task_ids]
    problemas = {
        "faltan": ids - set(puestas),
        "repetidas": {i for i in puestas if puestas.count(i) > 1},
        "no existen": set(puestas) - ids,
    }
    if any(problemas.values()):
        detalle = "; ".join(f"{nombre}: {sorted(cuales)}" for nombre, cuales in problemas.items() if cuales)
        raise ValueError(f"Cada tarea va en un grupo y solo en uno. Tareas {detalle}. Tareas validas: {sorted(ids)}")


def esquema_vista(tier: str, vigente: Version | None) -> type[BaseModel]:
    """Con estimacion vigente, sus cambios y la vista; sin ella, la primera estimacion y la vista."""
    vista_cls = VISTAS[tier]
    if vigente is None:

        class PrimerTurnoConVista(BaseModel):
            answer: str = Field(..., min_length=1)
            estimate: EstimacionPorTareas | None = None
            view: vista_cls | None = None

            @model_validator(mode="after")
            def _reparto(self) -> "PrimerTurnoConVista":
                if self.estimate is None:
                    self.view = None
                elif self.view is None:
                    raise ValueError("Falta view: es obligatoria si hay estimate")
                else:
                    _comprobar_reparto(self.view, set(range(1, len(self.estimate.items) + 1)))
                return self

        return PrimerTurnoConVista

    class ActualizacionConVista(esquema_actualizacion(vigente)):
        view: vista_cls

        @model_validator(mode="after")
        def _reparto(self) -> "ActualizacionConVista":
            quedan = {t.id for t in vigente.tasks} - {q.id for q in self.removed}
            nuevas = range(vigente.siguiente_id, vigente.siguiente_id + len(self.added))
            _comprobar_reparto(self.view, quedan | set(nuevas))
            return self

    return ActualizacionConVista


def salida_vista(versiones: list[Version], respuesta: ActualizacionEstimacion, cambia: bool) -> dict:
    comun: dict = {"answer": respuesta.answer, "estimate_changed": cambia}
    if not versiones:
        return comun
    v = versiones[-1]
    return comun | {
        "version": v.number,
        **respuesta.view.datos(v),
        "total_hours": v.total_hours,
        "total_cost_eur": v.total_cost_eur,
        **cambios_del_turno(versiones, cambia),
    }
