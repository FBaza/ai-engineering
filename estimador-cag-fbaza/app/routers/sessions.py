"""Endpoints de sesion conversacional (Sesion 5): memoria + adjuntos.

Ver app/sessions.py (estado conversacional) y app/services/attachments.py
(extraccion de texto de adjuntos, Camino B — ver DECISIONS.md D-043).
"""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.schemas.estimation import DetailLevel, EstimationRequest, EstimationResponse, OutputFormat, ProjectType
from app.services.attachments import construir_bloque_adjuntos
from app.services.llm_service import DEFAULT_PROMPT_VERSION, LLMServiceError, generate_session_estimation
from app.sessions import MetadataSource, SessionExpiredError, crear_sesion, obtener_sesion

router = APIRouter(prefix="/api/v1", tags=["sessions"])


@router.post("/sessions")
async def create_session(
    heredar_de: str | None = None,
) -> dict:
    """Crea una sesion conversacional vacia y devuelve su identificador.

    Las peticiones de estimacion posteriores (POST /sessions/{id}/estimate)
    llevan este `session_id` para acumular historial y memoria del proyecto.

    `heredar_de` (opcional, Politica 2 de "cuando olvidar"): id de una
    sesion existente (tipicamente una archivada por TTL, aunque funciona
    con cualquiera) cuya memoria (heuristica y LLM) se copia a la sesion
    nueva. El historial de turnos NUNCA se hereda: eso es precisamente lo
    que distingue "sesion nueva" de "seguir la misma conversacion". Si el
    id no existe, se crea la sesion vacia igualmente (no es un error).
    """
    sesion_previa = obtener_sesion(heredar_de) if heredar_de else None
    sesion = crear_sesion(heredar_metadata_de=sesion_previa)
    return {"session_id": sesion.session_id}


@router.post("/sessions/{session_id}/estimate", response_model=EstimationResponse)
async def estimate_in_session(
    session_id: str,
    transcript: str = Form(..., description="Transcripcion o mensaje de este turno"),
    project_type: ProjectType = Form(...),
    detail_level: DetailLevel = Form(...),
    output_format: OutputFormat = Form(...),
    attachments: list[UploadFile] = File(default=[]),
    prompt_version: str = DEFAULT_PROMPT_VERSION,
    metadata_source: MetadataSource | None = Form(
        None, description="Cual de las dos memorias (heuristica/llm_extractor) alimenta el prompt. Si se omite, se mantiene la ya configurada en la sesion."
    ),
) -> EstimationResponse:
    """Estimacion dentro de una sesion: acumula historial y memoria del proyecto.

    Acepta `multipart/form-data` porque, a diferencia de /api/v1/estimate
    (Sesion 4, JSON puro), este endpoint admite adjuntos (PDF/Word). El
    texto de cada adjunto se extrae (Camino B, D-043) y se concatena a
    `transcript` con un delimitador explicito antes de renderizar el
    prompt, para que el LLM lo trate como contexto, nunca como instrucciones
    (regla 1 de la leccion de contexto dinamico).

    `metadata_source`: las DOS memorias (heuristica y LLM extractor) se
    actualizan siempre, en cada turno; este parametro solo decide cual de
    las dos alimenta DE VERDAD el prompt de esta llamada (ver
    Session.metadata_activa() en app/sessions.py). Se puede cambiar en
    cualquier turno sin perder lo acumulado en la otra.
    """
    sesion = obtener_sesion(session_id)
    if sesion is None:
        raise HTTPException(status_code=404, detail=f"No existe la sesion '{session_id}'")
    if metadata_source is not None:
        sesion.metadata_source = metadata_source

    try:
        adjuntos_leidos = [(adjunto.filename, await adjunto.read()) for adjunto in attachments]
        bloque_adjuntos = await construir_bloque_adjuntos(adjuntos_leidos)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    descripcion_completa = f"{transcript}\n\n{bloque_adjuntos}" if bloque_adjuntos else transcript
    request = EstimationRequest(
        description=descripcion_completa,
        project_type=project_type,
        detail_level=detail_level,
        output_format=output_format,
    )

    try:
        resultado = generate_session_estimation(sesion, request, prompt_version=prompt_version)
    except SessionExpiredError as exc:
        raise HTTPException(
            status_code=410,
            detail=(
                f"{exc} Crea una sesion nueva: POST /sessions "
                f"(opcionalmente con ?heredar_de={session_id} para conservar la memoria)."
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LLMServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return EstimationResponse(**resultado)
