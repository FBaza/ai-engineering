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

from pydantic import BaseModel, Field

from app.schemas.estimation import OutputFormat


class PhaseRow(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    cost_usd: float = Field(..., ge=0)
    confidence_pct: float = Field(..., ge=0, le=100)


class PhasesTableEstimate(BaseModel):
    phases: list[PhaseRow]
    total_hours: float = Field(..., ge=0)
    total_cost_usd: float = Field(..., ge=0)


class LineItem(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    cost_usd: float = Field(..., ge=0)


class LineItemsEstimate(BaseModel):
    items: list[LineItem]
    total_hours: float = Field(..., ge=0)
    total_cost_usd: float = Field(..., ge=0)


class NarrativeEstimate(BaseModel):
    """Incluso el formato narrativo se valida: solo garantiza que `text` llega, pero
    cierra la puerta a que el LLM devuelva, p. ej., una lista o una tabla por error."""

    text: str = Field(..., min_length=1)


OUTPUT_FORMAT_SCHEMAS: dict[OutputFormat, type[BaseModel]] = {
    OutputFormat.PHASES_TABLE: PhasesTableEstimate,
    OutputFormat.LINE_ITEMS: LineItemsEstimate,
    OutputFormat.NARRATIVE: NarrativeEstimate,
}

# Instrucciones de formato JSON por schema, en lenguaje natural (igual que ya
# se hace en app/prompts/tier/*.j2): mas fiable con Anthropic via litellm que
# pasar el `model_json_schema()` completo como "json_schema" (ver D-047).
_FORMAT_HINTS: dict[OutputFormat, str] = {
    OutputFormat.PHASES_TABLE: (
        '{"phases": [{"name": string, "hours": number, "cost_usd": number, "confidence_pct": number}], '
        '"total_hours": number, "total_cost_usd": number}'
    ),
    OutputFormat.LINE_ITEMS: (
        '{"items": [{"name": string, "hours": number, "cost_usd": number}], '
        '"total_hours": number, "total_cost_usd": number}'
    ),
    OutputFormat.NARRATIVE: '{"text": string}',
}


def instruccion_schema_json(output_format: OutputFormat) -> str:
    """Bloque de prompt que se añade al system prompt existente cuando se pide validar_formato=True."""
    return (
        "\n\n<output_schema>\n"
        "Devuelve EXCLUSIVAMENTE un JSON válido con este formato exacto, sin texto adicional antes ni después:\n"
        f"{_FORMAT_HINTS[output_format]}\n"
        "</output_schema>"
    )
