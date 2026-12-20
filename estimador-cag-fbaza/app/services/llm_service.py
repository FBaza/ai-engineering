"""Logica de negocio: renderizar el prompt versionado y pedir la estimacion al LLM.

Desde la Sesion 4, el prompt ya no es un f-string en este archivo (ver
`build_system_prompt()` de la Sesion 2-3, eliminado): vive en plantillas
Jinja2 versionadas (`app/prompts/estimation/v1/`) y este modulo solo las
renderiza con `render_estimation_prompt()` y llama al LLM con el resultado.

La llamada real al LLM sigue sin hacerse aqui: se delega al wrapper de
abstraccion (llm_wrapper.py, sin tocar desde la Sesion 3), que gestiona el
proveedor, el fallback y el logging. Este archivo se encarga de lo propio
del negocio: renderizar el prompt (arriba) y el cache (abajo, delante del
wrapper).
"""

import uuid
from collections.abc import Generator
from datetime import datetime

import structlog

from app.config import Settings, get_settings
from app.logging_config import get_logger
from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import EstimationRequest
from app.services import llm_wrapper
from app.services.cache_service import CacheService
from app.services.llm_wrapper import LLMServiceError  # re-exportado: quien ya importaba esto desde aqui sigue funcionando
from app.sessions import Session, actualizar_metadata

__all__ = ["LLMServiceError", "generate_estimation", "generate_estimation_streaming", "generate_session_estimation"]

logger = get_logger(componente="llm_service")

DEFAULT_PROMPT_VERSION = "v1"

# 2000-4000 tokens recomendado para estimaciones (ver apunte de arquitectura de
# conversaciones): por debajo de eso la respuesta puede quedar truncada.
MAX_TOKENS = 3000

# El cache (cache_service.py) necesita una conexion a Redis. Se crea una
# sola vez la primera vez que hace falta (patron "singleton perezoso"), en
# vez de conectar en cada peticion.
_cache: CacheService | None = None


def _obtener_cache() -> CacheService:
    global _cache
    if _cache is None:
        settings = get_settings()
        _cache = CacheService(redis_url=settings.REDIS_URL, ttl_segundos=settings.CACHE_TTL_SECONDS)
    return _cache


def _modelo_principal(settings: Settings, proveedor_preferido: str | None = None) -> str:
    """El modelo del proveedor principal: el elegido en LLM_PROVIDER (.env),
    o el que pida `proveedor_preferido` si se indica uno (lo usa el
    selector de proveedor del Nivel 3 en streamlit_app.py).

    Se usa como parte de la clave del cache: si cambia el proveedor
    principal, las entradas de cache antiguas quedan huerfanas
    automaticamente (invalidacion implicita, ver apunte de la leccion de
    cacheo) - con el selector, esto significa que cada proveedor tiene su
    propio cache separado, lo cual es justo lo que se quiere: son
    respuestas de modelos distintos, no deberian mezclarse.
    """
    proveedor = proveedor_preferido or settings.LLM_PROVIDER
    return settings.ANTHROPIC_MODEL if proveedor == "anthropic" else settings.OPENAI_MODEL


def generate_estimation(
    request: EstimationRequest, proveedor_preferido: str | None = None, prompt_version: str = DEFAULT_PROMPT_VERSION
) -> dict:
    """Renderiza el prompt (system + user) y pide la estimacion al LLM (con cache y fallback).

    `proveedor_preferido` ("anthropic"/"openai"/None): fuerza cual se
    intenta primero para esta llamada, sin tocar el .env.

    `prompt_version` ("v1"/"v2"...): que carpeta de app/prompts/estimation/
    usar para renderizar. Cambiar de version no exige tocar este modulo ni
    el wrapper; el endpoint la expone como query param (Nivel 2, bonus).

    HILO DE CORRELACION (request_id)
    Se genera un id corto por peticion y se ata a structlog con
    `bind_contextvars`: todo log que se emita DENTRO de este `with` (el
    render del prompt, el acierto/fallo de cache, la llamada al LLM en
    llm_wrapper.py) lleva automaticamente el mismo `request_id`, sin tener
    que pasarlo a mano por cada funcion. Antes, esas tres lineas de log
    quedaban sueltas, sin nada que las uniera como una misma peticion.
    """
    request_id = uuid.uuid4().hex[:8]
    with structlog.contextvars.bound_contextvars(request_id=request_id):
        system_prompt, user_prompt = render_estimation_prompt(request, version=prompt_version)
        settings = get_settings()
        modelo = _modelo_principal(settings, proveedor_preferido)
        cache = _obtener_cache()

        en_cache = cache.buscar(user_prompt, modelo, system_prompt)
        if en_cache is not None:
            logger.info("cache_hit", modelo=modelo)
            return {**en_cache, "cache_hit": True, "request_id": request_id}

        resultado_wrapper = llm_wrapper.generar_estimacion_completa(
            system_prompt, user_prompt, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
        )
        resultado = {
            "text": resultado_wrapper["estimation"],
            "prompt_version": prompt_version,
            "model": resultado_wrapper["model"],
            "provider": resultado_wrapper["provider"],
            "tokens_in": resultado_wrapper["tokens_in"],
            "tokens_out": resultado_wrapper["tokens_out"],
            "cost_usd": resultado_wrapper["cost_usd"],
            "latency_ms": resultado_wrapper["latency_ms"],
            "fallback_used": resultado_wrapper["fallback_used"],
            "cache_hit": False,
            "request_id": request_id,
        }

        # Solo se guarda en cache si NO vino de un fallback: si el proveedor
        # principal estaba caido, la proxima vez puede que ya funcione, y no
        # queremos que esa proxima vez reciba (desde cache) una respuesta que
        # en realidad generó el proveedor de respaldo.
        if not resultado["fallback_used"]:
            cache.guardar(user_prompt, modelo, system_prompt, resultado)

        return resultado


def generate_session_estimation(
    session: Session, request: EstimationRequest, prompt_version: str = DEFAULT_PROMPT_VERSION
) -> dict:
    """Estimacion DENTRO de una sesion conversacional (Sesion 5): con memoria e historial.

    Diferencias deliberadas frente a generate_estimation():

    1. El system prompt se renderiza con `project_metadata` de la sesion
       (ver render_estimation_prompt()), asi que los hechos ya establecidos
       del proyecto en curso viajan en CADA turno, sobrevivan o no en la
       ventana deslizante del historial.
    2. Los mensajes que se mandan al LLM son system + historial (ventana
       deslizante, `session.history.to_messages_list()`) + el turno nuevo,
       via `llm_wrapper.generar_respuesta_chat()` (no
       `generar_estimacion_completa()`, pensada solo para peticiones
       aisladas de dos mensajes).
    3. NO pasa por el cache de Redis (cache_service.py): el cache cachea por
       hash de system+user, y aqui el mismo texto de usuario puede repetirse
       en conversaciones distintas con historiales distintos - devolver una
       respuesta cacheada ignoraria el contexto real de ESTA sesion. El
       cache sigue aplicando normalmente al flujo de peticion unica
       (generate_estimation()).
    4. Tras la respuesta, actualiza el historial Y el project_metadata de la
       sesion (mutacion in-place: `session` es el mismo objeto guardado en
       el diccionario en memoria de app/sessions.py).
    """
    request_id = uuid.uuid4().hex[:8]
    with structlog.contextvars.bound_contextvars(request_id=request_id, session_id=session.session_id):
        system_prompt, user_prompt = render_estimation_prompt(
            request, version=prompt_version, project_metadata=session.project_metadata
        )
        mensajes = [{"role": "system", "content": system_prompt}, *session.history.to_messages_list(), {"role": "user", "content": user_prompt}]

        resultado_wrapper = llm_wrapper.generar_respuesta_chat(mensajes, max_tokens=MAX_TOKENS)
        texto_respuesta = resultado_wrapper["estimation"]

        session.history.add_turn(user_prompt, texto_respuesta)
        session.project_metadata = actualizar_metadata(session.project_metadata, user_prompt, texto_respuesta)
        session.updated_at = datetime.utcnow()

        logger.info("session_metadata_updated", project_metadata=session.project_metadata.model_dump())

        return {
            "text": texto_respuesta,
            "prompt_version": prompt_version,
            "model": resultado_wrapper["model"],
            "provider": resultado_wrapper["provider"],
            "tokens_in": resultado_wrapper["tokens_in"],
            "tokens_out": resultado_wrapper["tokens_out"],
            "cost_usd": resultado_wrapper["cost_usd"],
            "latency_ms": resultado_wrapper["latency_ms"],
            "fallback_used": resultado_wrapper["fallback_used"],
            "cache_hit": False,
            "request_id": request_id,
        }


def generate_estimation_streaming(
    request: EstimationRequest, proveedor_preferido: str | None = None, prompt_version: str = DEFAULT_PROMPT_VERSION
) -> tuple[Generator[str, None, None], dict]:
    """Version en streaming de generate_estimation().

    Mismo contrato "generador + diccionario de metadatos" que
    llm_wrapper.generar_estimacion_streaming (ver los comentarios alli): el
    diccionario de metadatos esta vacio al principio y se rellena solo
    cuando el generador se ha consumido ENTERO.

    `proveedor_preferido` ("anthropic"/"openai"/None) y `prompt_version`
    ("v1"/"v2"...): igual que en generate_estimation.

    HILO DE CORRELACION (request_id)
    Mismo `request_id` que en generate_estimation (ver su docstring), con
    una diferencia: aqui el trabajo real (la llamada al LLM) no ocurre al
    invocar esta funcion, sino mas tarde, cuando quien llama CONSUME el
    generador devuelto. Por eso el `request_id` se ata con
    `bind_contextvars` (sin bloque `with`) y solo se desata (`unbind_...`)
    cuando el generador termina de agotarse o si algo falla antes de
    devolverlo - para que siga activo durante todo ese tiempo, no solo
    durante esta llamada.
    """
    request_id = uuid.uuid4().hex[:8]
    structlog.contextvars.bind_contextvars(request_id=request_id)
    try:
        system_prompt, user_prompt = render_estimation_prompt(request, version=prompt_version)
        settings = get_settings()
        modelo = _modelo_principal(settings, proveedor_preferido)
        cache = _obtener_cache()
        metadatos: dict = {}

        en_cache = cache.buscar(user_prompt, modelo, system_prompt)
        if en_cache is not None:
            logger.info("cache_hit", modelo=modelo, streaming=True)
            metadatos.update({**en_cache, "cache_hit": True, "request_id": request_id})

            def _generador_desde_cache() -> Generator[str, None, None]:
                # La respuesta ya esta completa en cache: la "simulamos" como
                # streaming entregandola de una vez, para que quien llama
                # (Streamlit, el endpoint SSE) pueda tratar este caso exacto
                # igual que uno que si vino del LLM en tiempo real.
                try:
                    yield en_cache["text"]
                finally:
                    structlog.contextvars.unbind_contextvars("request_id")

            return _generador_desde_cache(), metadatos

        generador_wrapper, metadatos_wrapper = llm_wrapper.generar_estimacion_streaming(
            system_prompt, user_prompt, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
        )
        texto_recibido: list[str] = []

        def _generador() -> Generator[str, None, None]:
            try:
                for trozo in generador_wrapper:
                    texto_recibido.append(trozo)
                    yield trozo

                # El generador del wrapper ya se agoto por completo: en este
                # punto metadatos_wrapper ya tiene los datos reales (modelo,
                # tokens, coste, latencia...) rellenados por el wrapper.
                metadatos_wrapper["text"] = "".join(texto_recibido)
                metadatos_wrapper["prompt_version"] = prompt_version
                metadatos_wrapper["cache_hit"] = False
                metadatos_wrapper["request_id"] = request_id
                if not metadatos_wrapper.get("fallback_used"):
                    cache.guardar(user_prompt, modelo, system_prompt, metadatos_wrapper)
                metadatos.update(metadatos_wrapper)
            finally:
                structlog.contextvars.unbind_contextvars("request_id")

        return _generador(), metadatos
    except Exception:
        # Si algo falla antes de llegar a devolver un generador (p. ej.
        # version de prompt inexistente), no queda ningun generador cuyo
        # `finally` lo desate: lo hacemos aqui para no dejarlo colgado.
        structlog.contextvars.unbind_contextvars("request_id")
        raise
