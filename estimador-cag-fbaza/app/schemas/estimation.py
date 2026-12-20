from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.actor_critic_boss import ActorCriticBossTrace


class ProjectType(str, Enum):
    """Tipo de proyecto a estimar. Afecta al tono y a los ejemplos few-shot del prompt."""

    MOBILE_APP = "mobile_app"
    WEB_SAAS = "web_saas"
    INTERNAL_TOOL = "internal_tool"
    DATA_PIPELINE = "data_pipeline"


class DetailLevel(str, Enum):
    """Cuanto detalle debe dar el LLM en la estimacion. Ver `app/prompts/estimation/`."""

    SUMMARY = "summary"
    MEDIUM = "medium"
    DETAILED = "detailed"


class OutputFormat(str, Enum):
    """Como debe formatear el LLM la estimacion. Ver `app/prompts/estimation/`."""

    PHASES_TABLE = "phases_table"
    LINE_ITEMS = "line_items"
    NARRATIVE = "narrative"


class ReferenceProject(BaseModel):
    """Proyecto similar ya ejecutado, para dar contexto adicional al LLM (Nivel 2, opcional).

    Si se aporta, el template lo recorre con un `{% for %}` (ver
    app/prompts/estimation/v1/user.j2) para que el modelo pueda ajustar la
    estimacion por comparacion con casos reales, no solo con los ejemplos
    estaticos de `examples.j2`.
    """

    name: str = Field(..., min_length=1, max_length=120, description="Nombre o referencia breve del proyecto similar")
    summary: str = Field(..., min_length=10, max_length=500, description="Que se hizo, en una o dos frases")
    actual_hours: float | None = Field(None, ge=0, description="Horas reales que costo, si se conocen")


class EstimationRequest(BaseModel):
    """Peticion de estimacion: la descripcion tipada de un proyecto de software.

    Sustituye, desde la Sesion 4, a la transcripcion libre de una reunion
    (Sesion 2-3): el formulario de Streamlit ya produce estos campos
    tipados en vez de un textarea, y el servicio IA ya no tiene que inferir
    el tipo de proyecto ni el formato de salida a partir de texto libre.
    """

    description: str = Field(..., min_length=20, max_length=2000, description="Descripcion del proyecto a estimar")
    project_type: ProjectType
    detail_level: DetailLevel
    output_format: OutputFormat
    reference_projects: list[ReferenceProject] | None = Field(
        None, description="Proyectos similares ya ejecutados, como contexto adicional (opcional, Nivel 2)"
    )


class EstimationResponse(BaseModel):
    """Estimacion generada por el LLM, con metadatos de la llamada.

    `text` y `prompt_version` son los campos que pide el enunciado de la
    Sesion 4. El resto (model, tokens, coste, latencia, cache, fallback) ya
    existian desde la Sesion 3 (wrapper de abstraccion con cache y
    logging) y se mantienen por el mismo valor operativo de entonces: no
    los pide el enunciado, pero quitarlos seria un paso atras sin motivo.
    """

    text: str = Field(..., description="Estimacion generada. Si validar_formato=True, es el JSON de structured_output formateado legible")
    structured_output: dict | None = Field(
        None, description="Presente solo si se pidio validar_formato=True (D-049): la salida validada contra el schema de output_format"
    )
    request_id: str = Field(
        ..., description="Id corto que une, en los logs, el render del prompt, el cache y la llamada al LLM de esta misma peticion"
    )
    prompt_version: str = Field(..., description="Version de la plantilla de prompt usada (ver app/prompts/estimation/)")
    model: str = Field(..., description="Modelo del LLM usado")
    provider: str = Field(..., description="Proveedor del LLM usado")
    tokens_in: int | None = Field(None, description="Tokens de entrada consumidos")
    tokens_out: int | None = Field(None, description="Tokens de salida generados")
    cost_usd: float | None = Field(None, description="Coste aproximado en USD de esta llamada")
    latency_ms: float | None = Field(None, description="Tiempo que tardo la llamada, en milisegundos")
    cache_hit: bool = Field(False, description="Si la respuesta vino del cache, sin llamar al LLM")
    fallback_used: bool = Field(False, description="Si se tuvo que usar el proveedor de respaldo")
    actor_critic_boss: ActorCriticBossTrace | None = Field(
        None, description="Presente solo si se pidio apply_actor_critic_boss=True (D-049)"
    )
