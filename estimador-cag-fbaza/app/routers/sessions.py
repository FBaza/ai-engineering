"""Endpoints de sesion conversacional (Sesion 5): memoria + adjuntos.

Ver app/sessions.py (estado conversacional) y app/services/attachments.py
(extraccion de texto de adjuntos, Camino B — ver DECISIONS.md D-043).
"""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.schemas.estimation import ConversationTurnRequest, DetailLevel, EstimationResponse, OutputFormat, ProjectType
from app.routers.estimations import error_502
from app.schemas.tier import Tier, TieredEstimationRequest, TieredEstimationResponse
from app.services.attachments import BloqueAdjuntos, construir_bloque_adjuntos
from app.services.llm_service import (
    DEFAULT_PROMPT_VERSION,
    LLMServiceError,
    generate_session_estimation,
    generate_tiered_estimation,
)
from app.sessions import MetadataSource, SessionBusyError, SessionExpiredError, borrar_sesion, crear_sesion, obtener_sesion

router = APIRouter(prefix="/api/v1", tags=["sessions"])


def _error_422(exc: ValueError) -> HTTPException:
    """Sin el valor recibido: el mensaje por defecto de Pydantic lo incluye."""
    if isinstance(exc, ValidationError):
        detalle = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return HTTPException(status_code=422, detail=detalle)
    return HTTPException(status_code=422, detail=str(exc))


async def _leer_adjuntos(attachments: list[UploadFile]) -> BloqueAdjuntos:
    try:
        return await construir_bloque_adjuntos([(a.filename or "", await a.read()) for a in attachments])
    except ValueError as exc:
        raise _error_422(exc) from exc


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


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: str) -> None:
    """Borra el historial y la memoria de una sesion."""
    if not borrar_sesion(session_id):
        raise HTTPException(status_code=404, detail="No existe esa sesion")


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
    validar_formato: bool = Form(
        False,
        description=(
            "D-049 (revive D-041/D-042): fuerza y valida la respuesta contra un schema Pydantic segun "
            "`output_format` (con reintento ante fallo), en vez de confiar en que el LLM siga la instruccion "
            "del prompt. Si es False (por defecto), comportamiento identico a antes: texto libre, sin validar."
        ),
    ),
    apply_actor_critic_boss: bool = Form(
        False,
        description=(
            "Activa el patron Actor-Critic-Boss (L5): revision y correccion antes de devolver la estimacion. "
            "Independiente de validar_formato (D-049): funciona con texto libre o con schema. Triplica las "
            "llamadas al LLM - usar solo cuando el coste del error lo justifique (ver la leccion)."
        ),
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

    `validar_formato` y `apply_actor_critic_boss` son EJES INDEPENDIENTES
    (D-049): los 4 estados (ninguno / solo uno / solo el otro / los dos) son
    validos. Para una estructura por PERFIL de usuario (no por formato), usar
    en su lugar /estimate-tiered.
    """
    sesion = obtener_sesion(session_id)
    if sesion is None:
        raise HTTPException(status_code=404, detail=f"No existe la sesion '{session_id}'")
    if metadata_source is not None:
        sesion.metadata_source = metadata_source

    adjuntos = await _leer_adjuntos(attachments)

    try:
        request = ConversationTurnRequest(
            description=transcript,
            project_type=project_type,
            detail_level=detail_level,
            output_format=output_format,
            attachments_text=adjuntos.texto,
        )
        resultado = await run_in_threadpool(
            generate_session_estimation,
            sesion,
            request,
            prompt_version=prompt_version,
            validar_formato=validar_formato,
            apply_actor_critic_boss=apply_actor_critic_boss,
        )
    except SessionExpiredError as exc:
        raise HTTPException(
            status_code=410,
            detail=(
                f"{exc} Crea una sesion nueva: POST /sessions "
                f"(opcionalmente con ?heredar_de={session_id} para conservar la memoria)."
            ),
        )
    except SessionBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise _error_422(exc) from exc
    except LLMServiceError as exc:
        raise error_502(exc) from exc

    return EstimationResponse(**resultado, attachments_truncated=adjuntos.recortado)


@router.post("/sessions/{session_id}/estimate-tiered", response_model=TieredEstimationResponse)
async def estimate_tiered_in_session(
    session_id: str,
    transcript: str = Form(..., description="Transcripcion o mensaje de este turno"),
    project_type: ProjectType = Form(...),
    attachments: list[UploadFile] = File(default=[]),
    tier: Tier | None = Form(
        None, description="Cambia el tier de la sesion (developer/pm/executive). Si se omite, se usa el ya configurado."
    ),
    prompt_version: str = DEFAULT_PROMPT_VERSION,
    apply_actor_critic_boss: bool = Form(
        False,
        description=(
            "Activa el patron Actor-Critic-Boss (L5): revision y correccion antes de devolver la estimacion. "
            "Triplica las llamadas al LLM - usar solo cuando el coste del error lo justifique (ver la leccion)."
        ),
    ),
) -> TieredEstimationResponse:
    """Estimacion con salida estructurada segun perfil de usuario (Sesion 5, L3) + revision opcional (L5).

    Separado de /estimate (memoria/adjuntos, Paso 6 del enunciado) porque el
    tier cambia la FORMA de la respuesta (JSON estructurado por perfil, no
    texto libre con output_format/detail_level) - ver TieredEstimationRequest
    en app/schemas/tier.py.
    """
    sesion = obtener_sesion(session_id)
    if sesion is None:
        raise HTTPException(status_code=404, detail=f"No existe la sesion '{session_id}'")
    if tier is not None:
        sesion.tier = tier

    adjuntos = await _leer_adjuntos(attachments)

    try:
        request = TieredEstimationRequest(
            description=transcript, project_type=project_type, attachments_text=adjuntos.texto
        )
        resultado = await run_in_threadpool(
            generate_tiered_estimation,
            sesion,
            request,
            apply_actor_critic_boss=apply_actor_critic_boss,
            prompt_version=prompt_version,
        )
    except SessionExpiredError as exc:
        raise HTTPException(
            status_code=410,
            detail=(
                f"{exc} Crea una sesion nueva: POST /sessions "
                f"(opcionalmente con ?heredar_de={session_id} para conservar la memoria)."
            ),
        )
    except SessionBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise _error_422(exc) from exc
    except LLMServiceError as exc:
        raise error_502(exc) from exc

    return TieredEstimationResponse(**resultado, attachments_truncated=adjuntos.recortado)
