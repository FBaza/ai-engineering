from collections.abc import AsyncGenerator

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.schemas.estimation import EstimationRequest, EstimationResponse
from app.services.llm_service import LLMServiceError, generate_estimation, generate_estimation_streaming

router = APIRouter(prefix="/api/v1", tags=["estimations"])


@router.post("/estimate", response_model=EstimationResponse)
async def create_estimation(request: EstimationRequest) -> EstimationResponse:
    """Recibe la descripcion tipada de un proyecto y devuelve una estimacion generada por el LLM.

    Desde la Sesion 4 el contrato es tipado (Pydantic: `EstimationRequest`),
    no texto libre: el prompt se renderiza a partir de plantillas
    versionadas (ver app/prompts/) en vez de construirse en este archivo.
    """
    try:
        resultado = generate_estimation(request)
    except LLMServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return EstimationResponse(**resultado)


@router.post("/estimate/stream")
async def create_estimation_stream(request: EstimationRequest) -> EventSourceResponse:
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
        try:
            generador, _metadatos = generate_estimation_streaming(request)
            for trozo in generador:
                # Cada "yield" aqui es un evento SSE: el navegador (o
                # cualquier cliente con soporte de EventSource) lo recibe
                # y lo añade a la pantalla en cuanto llega, sin esperar a
                # que la respuesta termine entera.
                yield {"event": "estimation_chunk", "data": trozo}
        except LLMServiceError as exc:
            yield {"event": "estimation_error", "data": str(exc)}
            return

        yield {"event": "estimation_done", "data": ""}

    return EventSourceResponse(eventos())
