"""Esquemas de la respuesta por formato (D-049). El texto que los pide al modelo esta en
app/prompts/structured_output/: hasta v3, una estimacion completa por turno; desde v4,
una respuesta y, si procede, la estimacion (D-069).
"""

from pydantic import BaseModel, Field, create_model, model_validator

from app.estimaciones import Extra

from app.schemas.estimation import OutputFormat


class ResumenEstimacion(BaseModel):
    """Lo comun a los tres formatos: las cifras que se ven arriba y lo que el modelo ha supuesto."""

    total_hours: float = Field(..., ge=0)
    total_cost_eur: float = Field(..., ge=0)
    duration_weeks_range: tuple[float, float]
    assumptions: list[str] = Field(..., description="Lo que el modelo supone y el usuario no ha confirmado")
    optional_extras: list[Extra] = Field(default_factory=list, description="Recomendado pero no pedido: no suma en el total")

    @model_validator(mode="after")
    def _duracion_en_orden(self) -> "ResumenEstimacion":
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


class NarrativaSinTareas(ResumenEstimacion):
    """La narrativa hasta v3: el total no se puede comprobar porque no lleva tareas."""

    text: str = Field(..., min_length=1)


def esquema_estimacion_completa(output_format: OutputFormat) -> type[BaseModel]:
    """Lo que piden v1, v2 y v3 en cada turno."""
    return NarrativaSinTareas if output_format is OutputFormat.NARRATIVE else OUTPUT_FORMAT_SCHEMAS[output_format]


def esquema_primer_turno(output_format: OutputFormat) -> type[BaseModel]:
    return create_model(
        f"PrimerTurno{OUTPUT_FORMAT_SCHEMAS[output_format].__name__}",
        answer=(str, Field(..., min_length=1)),
        estimate=(OUTPUT_FORMAT_SCHEMAS[output_format] | None, None),
    )
