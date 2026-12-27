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
    attachments_text: str = Field(
        "", exclude=True, description="Texto extraido de los adjuntos. Aparte de `description`: su limite es otro (MAX_ATTACHMENT_CHARS)"
    )


class ConversationTurnRequest(EstimationRequest):
    """Turno de una conversacion: admite mensajes cortos ('si, adelante'), que en una peticion unica no bastan."""

    description: str = Field(..., min_length=2, max_length=2000)


class TurnObservation(BaseModel):
    """Evento agregado de un turno conversacional (Sesion 6, Bloque 1, D-059).

    Un unico evento con todo lo relevante de una llamada a
    generate_session_estimation(), en vez de los logs sueltos que ya emitia
    el sistema (cache_hit, session_metadata_updated...) - pensado para que
    el runner del stress test (evals/stress/run.py) pueda volcarlo a una
    fila de CSV de una pasada, sin reconciliar timestamps de logs distintos.

    DOS CAMPOS SIEMPRE EN CERO, A PROPOSITO (no un hueco a rellenar):
    `anchors_count` y `summary_chars` corresponden a piezas que esta
    arquitectura nunca implemento (anclas y resumen acumulativo - D-046,
    aparcadas sin fecha; aqui solo hay ventana deslizante + doble memoria
    de project_metadata). Se dejan en el evento para que el CSV tenga
    siempre las mismas columnas que el enunciado pide, pero su valor real
    es "no aplica", documentado asi en evals/stress/REPORT.md, no un bug.
    """

    turn_index: int = Field(..., description="1-based, contado dentro de la sesion (Session.total_turns)")
    session_id: str
    enriched_transcript_chars: int = Field(..., description="len(transcript + adjuntos concatenados) = len(request.description)")
    attachments_total_chars: int = Field(0, description="0 si no hay adjuntos en este turno")
    messages_in_window: int = Field(..., description="len(history.turns) TRAS la compresion de la ventana deslizante")
    turns_forgotten: int = Field(0, description="Turnos antiguos de la sesion que ya no se envian al modelo")
    anchors_count: int = Field(0, description="Siempre 0: esta arquitectura no implementa anclas (D-046)")
    summary_chars: int = Field(0, description="Siempre 0: esta arquitectura no implementa resumen acumulativo (D-046)")
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    total_cost_usd: float | None = Field(None, description="Coste del turno incluida la extraccion de memoria")
    total_latency_ms: float | None = Field(None, description="Latencia sumada de todas las llamadas del turno")
    memory_updated: bool = Field(True, description="False si la extraccion de memoria con LLM fallo en este turno")
    cache_hit_kind: str = Field(
        "none", description="Siempre 'none' en el flujo de sesion: no usa cache_service.py por diseno (ver README)"
    )
    last_resolved_tier: str = Field(..., description="session.tier actual - no hay resolucion automatica en este proyecto, es el valor fijado")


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
    truncated: bool = Field(False, description="True si la respuesta se corto al llegar al maximo de tokens")
    attachments_truncated: bool = Field(False, description="True si los adjuntos superaban el maximo y solo se leyo el principio")
    actor_critic_boss: ActorCriticBossTrace | None = Field(
        None, description="Presente solo si se pidio apply_actor_critic_boss=True (D-049)"
    )
    observation: TurnObservation | None = Field(
        None, description="Presente solo en el flujo de sesion conversacional (Sesion 6, Bloque 1, D-059)"
    )
