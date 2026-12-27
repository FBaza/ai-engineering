"""Wrapper de abstraccion de proveedores de LLM, con fallback automatico.

QUE PROBLEMA RESUELVE
Antes (en llm_service.py, Sesion 2), el codigo llamaba directamente al SDK
de Anthropic o al de OpenAI, con el formato propio de cada uno. Si querias
cambiar de proveedor, o si uno de los dos se caia, habia que tocar codigo.

Este wrapper pone una capa en medio: el resto de la aplicacion (el
endpoint FastAPI, Streamlit) le pide "dame una estimacion" sin saber ni
importarle que proveedor responde. Por debajo:
1. Usa la libreria `litellm`, que entiende el formato de muchos
   proveedores distintos con una sola funcion (`litellm.completion`).
2. Si el proveedor principal (el de LLM_PROVIDER en el .env) falla, prueba
   automaticamente con el otro proveedor configurado (fallback).
3. Registra cada llamada con el logging estructurado (modulo
   logging_config.py): que proveedor respondio, cuantos tokens, cuanto
   tardo, cuanto costo aproximadamente.

Ver el apunte de la leccion de esta sesion:
material-lidr/plataforma/sesion-03/04-abstraccion-proveedores-fallback-apunte.md
"""

import random
import time
from collections.abc import Callable, Generator
from typing import Any

import httpx
import litellm
from litellm.exceptions import (
    LITELLM_EXCEPTION_TYPES,
    APIConnectionError,
    AuthenticationError,
    InternalServerError,
    RateLimitError,
    ServiceUnavailableError,
)

from app.config import Settings, get_settings
from app.logging_config import get_logger
from app.services.pricing import calcular_coste_usd

logger = get_logger(componente="wrapper")

# litellm es bastante ruidoso por defecto (imprime avisos propios por su
# cuenta). Lo desactivamos porque ya tenemos nuestro propio logging.
litellm.suppress_debug_info = True

# Fallos que suelen resolverse solos. `Timeout` no esta: ya se ha esperado
# LLM_TIMEOUT_SECONDS, y repetir haria esperar otro tanto.
_PASAJEROS = (RateLimitError, ServiceUnavailableError, InternalServerError, APIConnectionError)
# Solo estos cambian de proveedor. Cualquier otra excepcion es un error de este
# programa: rotar lo disfrazaria de "fallaron todos los proveedores". `httpx` cubre
# un corte de red a mitad de un streaming.
_DEL_PROVEEDOR = (*LITELLM_EXCEPTION_TYPES, httpx.HTTPError)
_ESPERAS_SEGUNDOS = (1.0, 2.0)


class LLMServiceError(Exception):
    """Error al obtener una estimacion del LLM, sea cual sea la causa real.

    PATRON "DOBLE EXCEPT" (ver Playbook de ingenieria de producto con IA):
    quien llama a las funciones de este archivo solo necesita saber
    manejar ESTE unico tipo de error. No necesita conocer las distintas
    excepciones que puede lanzar litellm o cada SDK por debajo - todas se
    convierten aqui en LLMServiceError antes de salir de este modulo.
    """


def _proveedores_en_orden(settings: Settings, proveedor_preferido: str | None = None) -> list[dict]:
    """Construye la lista de proveedores a intentar, principal primero.

    Por defecto, el proveedor elegido en LLM_PROVIDER (.env) va primero.
    `proveedor_preferido` permite que QUIEN LLAMA decida, para esta llamada
    en concreto, cual quiere como principal - sin tocar el .env ni
    reiniciar nada (lo usa el selector de proveedor del Nivel 3 en
    streamlit_app.py, para comparar Anthropic y OpenAI sin salir de la app).

    El otro proveedor se añade como respaldo (fallback) SOLO si tiene su
    propia clave de API configurada - si no la tiene, no lo intentamos
    siquiera, porque fallaria seguro y solo añadiria ruido a los logs. Esto
    tambien significa que, si se pide un `proveedor_preferido` sin clave
    configurada, se usa en su lugar el que si tenga clave (nunca se
    devuelve una lista vacia por elegir mal en el selector).
    """
    principal = proveedor_preferido or settings.LLM_PROVIDER
    candidatos = [
        {"proveedor": "anthropic", "modelo": settings.ANTHROPIC_MODEL, "api_key": settings.ANTHROPIC_API_KEY},
        {"proveedor": "openai", "modelo": settings.OPENAI_MODEL, "api_key": settings.OPENAI_API_KEY},
    ]
    # Ordena para que el proveedor principal quede primero.
    candidatos.sort(key=lambda c: c["proveedor"] != principal)
    return [c for c in candidatos if c["api_key"]]


def _con_reintentos(llamar: Callable[[], Any], call_logger: Any) -> Any:
    """Repite un fallo pasajero con espera creciente antes de darlo por definitivo."""
    for espera in _ESPERAS_SEGUNDOS:
        try:
            return llamar()
        except _PASAJEROS as exc:
            call_logger.warning("llm_call_retry", error_type=type(exc).__name__, espera_segundos=espera)
            # Un poco de azar: si fallan varias peticiones a la vez, que no vuelvan todas juntas.
            time.sleep(espera * random.uniform(1, 1.25))
    return llamar()


def _mensajes(system_prompt: str, transcripcion: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": transcripcion},
    ]


def generar_estimacion_completa(
    system_prompt: str, transcripcion: str, max_tokens: int, proveedor_preferido: str | None = None
) -> dict:
    """Pide una estimacion al LLM y espera la respuesta COMPLETA (sin streaming).

    Recorre los proveedores disponibles en orden. Un fallo pasajero se
    repite con espera (ver _con_reintentos()); si persiste, o si el
    proveedor falla por otro motivo, prueba el siguiente. Si falla por clave invalida, NO prueba
    otro proveedor: eso es un error de configuracion nuestro, no un
    problema del proveedor, y cambiar de proveedor no lo arreglaria (ver
    apunte de la leccion de abstraccion/fallback).

    `max_tokens` limita cuanto puede generar el modelo como maximo. Es una
    decision de negocio (cuanto puede llegar a medir una estimacion), por
    eso la decide quien llama (llm_service.py), no este wrapper.

    `proveedor_preferido` ("anthropic"/"openai"/None): fuerza cual se
    intenta primero para ESTA llamada. None usa el de LLM_PROVIDER (.env).
    """
    return generar_respuesta_chat(_mensajes(system_prompt, transcripcion), max_tokens, proveedor_preferido)


def generar_respuesta_chat(
    mensajes: list[dict],
    max_tokens: int,
    proveedor_preferido: str | None = None,
    response_format: dict | None = None,
) -> dict:
    """Pide una respuesta al LLM a partir de un array `messages` ya construido (sin streaming).

    QUE PROBLEMA RESUELVE (Sesion 5)
    generar_estimacion_completa() siempre construia exactamente dos mensajes
    (system + user), valido para una peticion aislada (Sesion 2-4). La
    Sesion 5 introduce conversaciones multi-turno: el array que hay que
    mandar al LLM es system + N turnos previos (ventana deslizante, ver
    app/sessions.py) + el turno nuevo. Esta funcion acepta ese array ya
    montado por quien llama (app/services/llm_service.py); el flujo de
    peticion unica delega aqui mismo (ver generar_estimacion_completa()
    arriba) para no duplicar la logica de fallback/logging/coste.

    `response_format` (opcional): se pasa tal cual a `litellm.completion()`.
    Lo usa el extractor LLM de memoria (actualizar_metadata_llm_extractor()
    en llm_service.py) con `{"type": "json_object"}` para forzar una
    respuesta JSON parseable - litellm la traduce al mecanismo nativo de
    cada proveedor (Structured Outputs en OpenAI, tool use forzado en
    Anthropic), sin que esta funcion tenga que saber la diferencia.
    """
    settings = get_settings()
    proveedores = _proveedores_en_orden(settings, proveedor_preferido)
    if not proveedores:
        raise LLMServiceError("No hay ninguna clave de API configurada (ANTHROPIC_API_KEY / OPENAI_API_KEY)")

    ultimo_error: Exception | None = None

    for indice, proveedor in enumerate(proveedores):
        es_fallback = indice > 0
        call_logger = logger.bind(proveedor=proveedor["proveedor"], modelo=proveedor["modelo"], fallback=es_fallback)
        call_logger.info("llm_call_started", multi_turno=True)
        inicio = time.time()

        try:
            kwargs_extra = {"response_format": response_format} if response_format else {}
            respuesta = _con_reintentos(
                lambda: litellm.completion(
                    model=proveedor["modelo"],
                    custom_llm_provider=proveedor["proveedor"],
                    api_key=proveedor["api_key"],
                    timeout=settings.LLM_TIMEOUT_SECONDS,
                    messages=mensajes,
                    max_tokens=max_tokens,
                    **kwargs_extra,
                ),
                call_logger,
            )
        except AuthenticationError as exc:
            call_logger.error("llm_call_failed", error_type="AuthenticationError", error_msg=str(exc))
            raise LLMServiceError(f"Clave de API invalida para {proveedor['proveedor']}: {exc}") from exc
        except _DEL_PROVEEDOR as exc:
            latencia_ms = round((time.time() - inicio) * 1000, 1)
            call_logger.warning(
                "llm_call_failed_rotando", error_type=type(exc).__name__, error_msg=str(exc), latency_ms=latencia_ms
            )
            ultimo_error = exc
            continue

        latencia_ms = round((time.time() - inicio) * 1000, 1)
        tokens_in = respuesta.usage.prompt_tokens
        tokens_out = respuesta.usage.completion_tokens
        coste_usd = calcular_coste_usd(proveedor["modelo"], tokens_in, tokens_out, respuesta_litellm=respuesta)
        finish_reason = respuesta.choices[0].finish_reason

        call_logger.info(
            "llm_call_completed",
            latency_ms=latencia_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=coste_usd,
            finish_reason=finish_reason,
        )

        return {
            "estimation": respuesta.choices[0].message.content,
            "model": proveedor["modelo"],
            "provider": proveedor["proveedor"],
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": coste_usd,
            "latency_ms": latencia_ms,
            "finish_reason": finish_reason,
            "fallback_used": es_fallback,
        }

    raise LLMServiceError(f"Fallaron todos los proveedores disponibles: {ultimo_error}") from ultimo_error


def generar_estimacion_streaming(
    system_prompt: str, transcripcion: str, max_tokens: int, proveedor_preferido: str | None = None
) -> tuple[Generator[str, None, None], dict]:
    """Version en streaming: la respuesta se entrega trozo a trozo.

    Devuelve DOS cosas:
    1. Un generador de texto - se puede recorrer con un `for` normal, o
       pasarselo directamente a `st.write_stream()` en Streamlit.
    2. Un diccionario de metadatos, que EMPIEZA VACIO.

    POR QUE UN DICCIONARIO VACIO
    Un generador de Python solo puede entregar trozos de texto, uno a uno;
    no puede "devolver" ademas un resultado aparte al final. Por eso usamos
    este diccionario como un buzon: el generador lo va rellenando por
    dentro mientras trabaja, y en cuanto se ha leido el generador POR
    COMPLETO (hasta que no queda mas texto), el diccionario ya tiene los
    datos reales de la llamada: modelo, proveedor, tokens, coste, latencia.

    Ejemplo de uso en Streamlit:
        generador, metadatos = generar_estimacion_streaming(prompt, texto)
        respuesta_completa = st.write_stream(generador)  # esto agota el generador
        # a partir de aqui, metadatos ya tiene los datos reales

    `proveedor_preferido` ("anthropic"/"openai"/None): igual que en
    generar_estimacion_completa - fuerza cual se intenta primero.
    """
    settings = get_settings()
    proveedores = _proveedores_en_orden(settings, proveedor_preferido)
    if not proveedores:
        raise LLMServiceError("No hay ninguna clave de API configurada (ANTHROPIC_API_KEY / OPENAI_API_KEY)")

    metadatos: dict = {}

    def _generador() -> Generator[str, None, None]:
        ultimo_error: Exception | None = None

        for indice, proveedor in enumerate(proveedores):
            es_fallback = indice > 0
            call_logger = logger.bind(proveedor=proveedor["proveedor"], modelo=proveedor["modelo"], fallback=es_fallback)
            call_logger.info("llm_call_started", streaming=True)
            inicio = time.time()
            trozos_recibidos: list = []

            try:
                stream = _con_reintentos(
                    lambda: litellm.completion(
                        model=proveedor["modelo"],
                        custom_llm_provider=proveedor["proveedor"],
                        api_key=proveedor["api_key"],
                        timeout=settings.LLM_TIMEOUT_SECONDS,
                        messages=_mensajes(system_prompt, transcripcion),
                        max_tokens=max_tokens,
                        stream=True,
                    ),
                    call_logger,
                )
                for trozo in stream:
                    trozos_recibidos.append(trozo)
                    texto = trozo.choices[0].delta.content
                    if texto:
                        yield texto
            except AuthenticationError as exc:
                call_logger.error("llm_call_failed", error_type="AuthenticationError", error_msg=str(exc))
                raise LLMServiceError(f"Clave de API invalida para {proveedor['proveedor']}: {exc}") from exc
            except _DEL_PROVEEDOR as exc:
                if trozos_recibidos:
                    # Ya habiamos empezado a mostrarle texto al usuario.
                    # Cambiar de proveedor a mitad de una respuesta visible
                    # confundiria mas que ayudaria, asi que aqui SI
                    # propagamos el error en vez de rotar.
                    call_logger.error("llm_call_failed_a_mitad", error_type=type(exc).__name__, error_msg=str(exc))
                    raise LLMServiceError(f"La respuesta en streaming se interrumpio: {exc}") from exc
                # Fallo antes de recibir nada: todavia podemos rotar de
                # proveedor sin que el usuario note nada raro.
                latencia_ms = round((time.time() - inicio) * 1000, 1)
                call_logger.warning(
                    "llm_call_failed_rotando", error_type=type(exc).__name__, error_msg=str(exc), latency_ms=latencia_ms
                )
                ultimo_error = exc
                continue

            # El stream termino sin errores: reconstruimos la respuesta
            # completa a partir de los trozos para poder sacar el recuento
            # REAL de tokens (litellm.stream_chunk_builder hace este trabajo).
            latencia_ms = round((time.time() - inicio) * 1000, 1)
            respuesta_completa = litellm.stream_chunk_builder(trozos_recibidos)
            uso = respuesta_completa.usage if respuesta_completa else None
            finish_reason = respuesta_completa.choices[0].finish_reason if respuesta_completa else None
            tokens_in = uso.prompt_tokens if uso else None
            tokens_out = uso.completion_tokens if uso else None
            coste_usd = (
                calcular_coste_usd(proveedor["modelo"], tokens_in, tokens_out, respuesta_litellm=respuesta_completa)
                if tokens_in is not None and tokens_out is not None
                else None
            )

            metadatos.update(
                {
                    "model": proveedor["modelo"],
                    "provider": proveedor["proveedor"],
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "cost_usd": coste_usd,
                    "latency_ms": latencia_ms,
                    "finish_reason": finish_reason,
                    "fallback_used": es_fallback,
                }
            )
            call_logger.info(
                "llm_call_completed",
                latency_ms=latencia_ms,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=coste_usd,
                finish_reason=finish_reason,
            )
            return  # exito: no seguir probando el resto de proveedores

        raise LLMServiceError(f"Fallaron todos los proveedores disponibles: {ultimo_error}") from ultimo_error

    return _generador(), metadatos
