"""Schemas de 'structured output' por formato (Sesion 4, D-041/D-042, base retomada el 2026-12-20, D-049).

QUE PROBLEMA RESUELVE
Desde la Sesion 4, `output_format` (phases_table/line_items/narrative) es solo
una INSTRUCCION en el prompt (ver app/prompts/estimation/v1/system.j2,
bloque <output_format>): el LLM la sigue por buena voluntad, pero nada la
hace cumplir. Es exactamente el hueco que se aparco en D-041 ("structured
output con Instructor") tras el directo de la Sesion 4 - aqui se retoma la
pieza base (schema + validacion + reintento), sin el pulido visual del plan
"wow" de D-042, que sigue aparcado en BACKLOG.md.

Un schema Pydantic por formato, mas fiel al propio texto del prompt que a
una generalizacion artificial: `phases_table` ya pedia "fases con horas,
coste y confidence_pct"; `line_items`, "partidas con horas y coste
individuales"; `narrative`, "texto narrativo corrido".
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
    """Lleva tareas ademas del texto: sin ellas, el total no se podia comprobar (decia 420 y sumaba 380)."""

    text: str = Field(..., min_length=1)


OUTPUT_FORMAT_SCHEMAS: dict[OutputFormat, type[BaseModel]] = {
    OutputFormat.PHASES_TABLE: PhasesTableEstimate,
    OutputFormat.LINE_ITEMS: LineItemsEstimate,
    OutputFormat.NARRATIVE: NarrativeEstimate,
}

# Instrucciones de formato JSON por schema, en lenguaje natural (igual que ya
# se hace en app/prompts/tier/*.j2): mas fiable con Anthropic via litellm que
# pasar el `model_json_schema()` completo como "json_schema" (ver D-047).
_RESUMEN_HINT = '"total_hours": number, "total_cost_eur": number, "duration_weeks_range": [number, number], "assumptions": [string], "optional_extras": [{"name": string, "hours": number}]}'

_FORMAT_HINTS: dict[OutputFormat, str] = {
    OutputFormat.PHASES_TABLE: (
        '{"phases": [{"name": string, "hours": number, "cost_eur": number, "confidence_pct": number}], '
        + _RESUMEN_HINT
    ),
    OutputFormat.LINE_ITEMS: (
        '{"items": [{"name": string, "hours": number, "cost_eur": number}], '
        + _RESUMEN_HINT
    ),
    OutputFormat.NARRATIVE: '{"text": string, "items": [{"name": string, "hours": number, "cost_eur": number}], ' + _RESUMEN_HINT,
}


def esquema_primer_turno(output_format: OutputFormat) -> type[BaseModel]:
    return create_model(
        f"PrimerTurno{OUTPUT_FORMAT_SCHEMAS[output_format].__name__}",
        answer=(str, Field(..., min_length=1)),
        estimate=(OUTPUT_FORMAT_SCHEMAS[output_format] | None, None),
    )


def instruccion_primer_turno(output_format: OutputFormat) -> str:
    """Bloque que se añade al system prompt cuando se pide validar_formato=True y aún no hay estimación."""
    texto = "- text: explica la estimación sin repetir las cifras, que se muestran aparte.\n" if output_format is OutputFormat.NARRATIVE else ""
    return (
        "\n\n<output_schema>\n"
        "Devuelve EXCLUSIVAMENTE un JSON válido con este formato exacto, sin texto adicional antes ni después:\n"
        f'{{"answer": string, "estimate": {_FORMAT_HINTS[output_format]} o null}}\n'
        "- answer: respuesta directa al mensaje, en 1 a 4 frases. Si el usuario da un presupuesto o un plazo, di si la estimación cabe.\n"
        "- estimate: null solo si el mensaje no describe ningún proyecto que se pueda estimar.\n"
        "- Todos los costes en euros.\n"
        "- assumptions: como máximo 6 frases breves con lo que has supuesto por tu cuenta. Nada que haya dicho el usuario.\n"
        "- optional_extras: lo que recomendarías y el usuario no ha pedido (formación, soporte prolongado, colchones, manuales...). "
        "No lo incluyas en las tareas ni en el total. El presupuesto disponible no justifica añadir trabajo.\n"
        f"{texto}"
        "</output_schema>"
    )
