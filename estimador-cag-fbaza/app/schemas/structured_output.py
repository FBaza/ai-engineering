"""Esquemas de la respuesta por formato (D-049). El texto que los pide al modelo esta en
app/prompts/structured_output/: hasta v3, una estimacion completa por turno; desde v4,
una respuesta y, si procede, la estimacion (D-069).
"""

from typing import Literal

from pydantic import BaseModel, Field, create_model, model_validator

from app.estimaciones import Extra

from app.schemas.estimation import OutputFormat
from app.totales import DE_LA_ESTIMACION, comprobar_marcadores


class ResumenEstimacion(BaseModel):
    """Lo comun a los tres formatos: las cifras que se ven arriba y lo que el modelo ha supuesto."""

    total_hours: float = Field(..., ge=0)
    total_cost_eur: float = Field(..., ge=0)
    assumptions: list[str] = Field(..., description="Lo que el modelo supone y el usuario no ha confirmado")
    optional_extras: list[Extra] = Field(default_factory=list, description="Recomendado pero no pedido: no suma en el total")


class DuracionDelModelo(BaseModel):
    """Solo hasta v3. Desde v4 la duracion la calcula app/estimaciones.py (D-075)."""

    duration_weeks_range: tuple[float, float]

    @model_validator(mode="after")
    def _duracion_en_orden(self) -> "DuracionDelModelo":
        self.duration_weeks_range = (min(self.duration_weeks_range), max(self.duration_weeks_range))
        return self


class PhaseRow(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    cost_eur: float = Field(..., ge=0)
    confidence_pct: float = Field(..., ge=0, le=100)


class PhasesTableEstimate(ResumenEstimacion):
    phases: list[PhaseRow] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _totales(self) -> "PhasesTableEstimate":
        return _recalcular_totales(self, self.phases)


class LineItem(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    cost_eur: float = Field(..., ge=0)


class LineItemsEstimate(ResumenEstimacion):
    items: list[LineItem] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _totales(self) -> "LineItemsEstimate":
        return _recalcular_totales(self, self.items)


def _recalcular_totales(estimacion, filas: list):
    """La suma la hace el codigo: un LLM se equivoca sumando, y el total se ve en grande."""
    estimacion.total_hours = round(sum(f.hours for f in filas), 1)
    estimacion.total_cost_eur = round(sum(f.cost_eur for f in filas), 2)
    return estimacion


class NarrativeEstimate(LineItemsEstimate):
    """Lleva tareas ademas del texto: sin ellas, el total no se podria comprobar."""

    text: str = Field(..., min_length=1)


OUTPUT_FORMAT_SCHEMAS: dict[OutputFormat, type[BaseModel]] = {
    OutputFormat.PHASES_TABLE: PhasesTableEstimate,
    OutputFormat.LINE_ITEMS: LineItemsEstimate,
    OutputFormat.NARRATIVE: NarrativeEstimate,
}


class PhasesTableConDuracion(PhasesTableEstimate, DuracionDelModelo):
    pass


class LineItemsConDuracion(LineItemsEstimate, DuracionDelModelo):
    pass


class NarrativaSinTareas(ResumenEstimacion, DuracionDelModelo):
    """La narrativa hasta v3: el total no se puede comprobar porque no lleva tareas."""

    text: str = Field(..., min_length=1)


def esquema_estimacion_completa(output_format: OutputFormat) -> type[BaseModel]:
    """Lo que piden v1, v2 y v3 en cada turno."""
    return {
        OutputFormat.PHASES_TABLE: PhasesTableConDuracion,
        OutputFormat.LINE_ITEMS: LineItemsConDuracion,
        OutputFormat.NARRATIVE: NarrativaSinTareas,
    }[output_format]


class PrimerTurno(BaseModel):
    """El modelo clasifica el encargo antes de estimar y el codigo comprueba que cumple: con un encargo
    claro hay estimacion; si no se sabe que construir o se contradice, no la hay y se pregunta (D-080)."""

    brief: Literal["clear", "unknown", "contradictory", "none"] | None = None
    answer: str = Field(..., min_length=1)
    estimate: BaseModel | None = None

    @model_validator(mode="after")
    def _estimar_o_preguntar(self) -> "PrimerTurno":
        if self.estimate is None and self.brief in (None, "clear"):
            raise ValueError("Falta estimate: es obligatoria si brief es 'clear'")
        if self.estimate is not None and self.brief in ("unknown", "contradictory", "none"):
            raise ValueError(f"Con brief '{self.brief}', estimate es null")
        if self.brief in ("unknown", "contradictory") and "?" not in self.answer:
            raise ValueError(f"Con brief '{self.brief}', answer contiene al menos una pregunta")
        return self

    @model_validator(mode="after")
    def _marcadores(self) -> "PrimerTurno":
        comprobar_marcadores(self, DE_LA_ESTIMACION if self.estimate else frozenset())
        return self


def esquema_primer_turno(output_format: OutputFormat) -> type[PrimerTurno]:
    return create_model(
        f"PrimerTurno{OUTPUT_FORMAT_SCHEMAS[output_format].__name__}",
        __base__=PrimerTurno,
        estimate=(OUTPUT_FORMAT_SCHEMAS[output_format] | None, None),
    )
