import contextvars
from collections.abc import AsyncGenerator

from fastapi import APIRouter, HTTPException, Query
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from app.logging_config import get_logger
from app.schemas.estimation import EstimationRequest, EstimationResponse
from app.services.llm_service import DEFAULT_PROMPT_VERSION, LLMServiceError, generate_estimation, generate_estimation_streaming

router = APIRouter(prefix="/api/v1", tags=["estimations"])
logger = get_logger(componente="api")

_ERROR_PROVEEDOR = "El proveedor de IA no ha podido responder. Intentalo de nuevo en unos minutos."


def error_502(exc: LLMServiceError) -> HTTPException:
    """El detalle del proveedor puede llevar datos de la cuenta: va al log, no al cliente."""
    logger.error("llm_service_error", error=str(exc))
    return HTTPException(status_code=502, detail=_ERROR_PROVEEDOR)


@router.post("/estimate", response_model=EstimationResponse)
def create_estimation(
    request: EstimationRequest,
    prompt_version: str = Query(
        DEFAULT_PROMPT_VERSION, description="Version de la plantilla de prompt a usar (ver app/prompts/estimation/)"
    ),
) -> EstimationResponse:
    """Recibe la descripcion tipada de un proyecto y devuelve una estimacion generada por el LLM.

    `def`, no `async def`: la llamada al LLM es bloqueante, y asi FastAPI la
    ejecuta en un hilo sin parar al resto de peticiones.

    Desde la Sesion 4 el contrato es tipado (Pydantic: `EstimationRequest`),
    no texto libre: el prompt se renderiza a partir de plantillas
    versionadas (ver app/prompts/) en vez de construirse en este archivo.
    `?prompt_version=v2` permite comparar versiones de prompt sin tocar
    codigo (Nivel 2, bonus).
    """
    try:
        resultado = generate_estimation(request, prompt_version=prompt_version)
    except ValueError as exc:
        # render_estimation_prompt() lanza ValueError si la version no existe.
        raise HTTPException(status_code=422, detail=str(exc))
    except LLMServiceError as exc:
        raise error_502(exc) from exc

    return EstimationResponse(**resultado)


@router.post("/estimate/stream")
async def create_estimation_stream(
    request: EstimationRequest,
    prompt_version: str = Query(DEFAULT_PROMPT_VERSION, description="Version de la plantilla de prompt a usar"),
) -> EventSourceResponse:
    """Misma estimacion que /estimate, pero en streaming (Server-Sent Events).

    PARA QUIEN ES ESTE ENDPOINT
    Streamlit (el ejercicio de esta sesion) NO llama a este endpoint: habla
    directamente con el wrapper (ver streamlit_app.py), sin pasar por HTTP,
    porque `st.write_stream()` ya sabe consumir un generador de texto en
    Python sin necesitar SSE.

    Este endpoint es para CUALQUIER OTRO cliente que no sea Streamlit (una
    pagina web hecha a mano, una app movil, otro servicio) y que necesite
    recibir la estimacion token a token por HTTP. SSE (Server-Sent Events)
    es el mecanismo que usan OpenAI y Anthropic en sus propias APIs de
    streaming (ver apunte de la leccion de streaming de esta sesion).
    """

    async def eventos() -> AsyncGenerator[dict, None]:
        # Un mismo contexto para todos los trozos: cada paso corre en un hilo
        # distinto y, sin el, los logs perderian el request_id.
        contexto = contextvars.copy_context()
        try:
            generador, metadatos = await run_in_threadpool(
                contexto.run, generate_estimation_streaming, request, prompt_version=prompt_version
            )
            while (trozo := await run_in_threadpool(contexto.run, next, generador, None)) is not None:
                # Cada "yield" aqui es un evento SSE: el navegador (o
                # cualquier cliente con soporte de EventSource) lo recibe
                # y lo añade a la pantalla en cuanto llega, sin esperar a
                # que la respuesta termine entera.
                yield {"event": "estimation_chunk", "data": trozo}
        except LLMServiceError as exc:
            yield {"event": "estimation_error", "data": error_502(exc).detail}
            return
        except ValueError as exc:
            yield {"event": "estimation_error", "data": str(exc)}
            return

        # `metadatos` ya esta rellenado (incluido request_id): el bucle de
        # arriba agoto el generador por completo antes de llegar aqui.
        yield {"event": "estimation_done", "data": metadatos.get("request_id", "")}

    return EventSourceResponse(eventos())
