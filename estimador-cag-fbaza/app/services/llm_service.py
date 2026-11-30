"""Logica de negocio: construir el prompt CAG y pedir la estimacion al LLM.

Arquitectura CAG: el contexto (ejemplos de estimaciones previas) se inyecta
integro en el system prompt de cada llamada. No hay base de datos ni
recuperacion: todo el "conocimiento" del sistema viaja en el propio mensaje.

Desde la Sesion 3, la llamada real al LLM ya no se hace aqui directamente:
se delega al wrapper de abstraccion (llm_wrapper.py), que gestiona el
proveedor, el fallback y el logging. Este archivo se encarga de lo propio
del negocio: el prompt CAG (aqui) y el cache (abajo, delante del wrapper).
"""

from collections.abc import Generator

from app.config import Settings, get_settings
from app.context.examples import ESTIMATION_EXAMPLES, format_examples_for_prompt
from app.logging_config import get_logger
from app.services import llm_wrapper
from app.services.cache_service import CacheService
from app.services.llm_wrapper import LLMServiceError  # re-exportado: quien ya importaba esto desde aqui sigue funcionando

__all__ = ["LLMServiceError", "build_system_prompt", "generate_estimation", "generate_estimation_streaming"]

logger = get_logger(componente="llm_service")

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


def build_system_prompt() -> str:
    """Construye el system prompt: rol, formato esperado y ejemplos de contexto (CAG).

    Orden deliberado (ver apunte de gestion de contexto): el formato de
    salida esperado se especifica antes de los ejemplos, y la transcripcion
    del usuario llega aparte, como ultimo mensaje.
    """
    ejemplos = format_examples_for_prompt(ESTIMATION_EXAMPLES)
    return (
        "Eres un estimador de software experto, con anos de experiencia "
        "calculando presupuestos de proyectos a partir de reuniones con clientes.\n\n"
        "IMPORTANTE: nunca respondas pidiendo mas informacion. Si la "
        "transcripcion es breve o ambigua, haz las asunciones razonables que "
        "haria un consultor senior (indicalas brevemente al final, bajo "
        "'Supuestos') y genera igualmente la estimacion completa.\n\n"
        "A partir de la transcripcion de una reunion que te enviara el usuario, "
        "genera una estimacion con este formato: un titulo, un desglose de "
        "tareas con horas y coste, el total de horas y coste, el equipo "
        "recomendado y la duracion estimada.\n\n"
        "A continuacion tienes ejemplos de estimaciones previas. Usalos como "
        "referencia de formato, nivel de detalle y criterio para desglosar "
        "tareas:\n\n"
        f"{ejemplos}"
    )


def generate_estimation(transcription: str, proveedor_preferido: str | None = None) -> dict:
    """Llama al LLM (con cache y fallback) y devuelve la estimacion con sus metadatos.

    `proveedor_preferido` ("anthropic"/"openai"/None): fuerza cual se
    intenta primero para esta llamada, sin tocar el .env.
    """
    system_prompt = build_system_prompt()
    settings = get_settings()
    modelo = _modelo_principal(settings, proveedor_preferido)
    cache = _obtener_cache()

    en_cache = cache.buscar(transcription, modelo, system_prompt)
    if en_cache is not None:
        logger.info("cache_hit", modelo=modelo)
        return {**en_cache, "cache_hit": True}

    resultado = llm_wrapper.generar_estimacion_completa(
        system_prompt, transcription, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
    )
    resultado["cache_hit"] = False

    # Solo se guarda en cache si NO vino de un fallback: si el proveedor
    # principal estaba caido, la proxima vez puede que ya funcione, y no
    # queremos que esa proxima vez reciba (desde cache) una respuesta que
    # en realidad generó el proveedor de respaldo.
    if not resultado["fallback_used"]:
        cache.guardar(transcription, modelo, system_prompt, resultado)

    return resultado


def generate_estimation_streaming(
    transcription: str, proveedor_preferido: str | None = None
) -> tuple[Generator[str, None, None], dict]:
    """Version en streaming de generate_estimation().

    Mismo contrato "generador + diccionario de metadatos" que
    llm_wrapper.generar_estimacion_streaming (ver los comentarios alli): el
    diccionario de metadatos esta vacio al principio y se rellena solo
    cuando el generador se ha consumido ENTERO.

    `proveedor_preferido` ("anthropic"/"openai"/None): igual que en
    generate_estimation.
    """
    system_prompt = build_system_prompt()
    settings = get_settings()
    modelo = _modelo_principal(settings, proveedor_preferido)
    cache = _obtener_cache()
    metadatos: dict = {}

    en_cache = cache.buscar(transcription, modelo, system_prompt)
    if en_cache is not None:
        logger.info("cache_hit", modelo=modelo, streaming=True)
        metadatos.update({**en_cache, "cache_hit": True})

        def _generador_desde_cache() -> Generator[str, None, None]:
            # La respuesta ya esta completa en cache: la "simulamos" como
            # streaming entregandola de una vez, para que quien llama
            # (Streamlit, el endpoint SSE) pueda tratar este caso exacto
            # igual que uno que si vino del LLM en tiempo real.
            yield en_cache["estimation"]

        return _generador_desde_cache(), metadatos

    generador_wrapper, metadatos_wrapper = llm_wrapper.generar_estimacion_streaming(
        system_prompt, transcription, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
    )
    texto_recibido: list[str] = []

    def _generador() -> Generator[str, None, None]:
        for trozo in generador_wrapper:
            texto_recibido.append(trozo)
            yield trozo

        # El generador del wrapper ya se agoto por completo: en este punto
        # metadatos_wrapper ya tiene los datos reales (modelo, tokens,
        # coste, latencia...) rellenados por el wrapper.
        metadatos_wrapper["estimation"] = "".join(texto_recibido)
        metadatos_wrapper["cache_hit"] = False
        if not metadatos_wrapper.get("fallback_used"):
            cache.guardar(transcription, modelo, system_prompt, metadatos_wrapper)
        metadatos.update(metadatos_wrapper)

    return _generador(), metadatos
