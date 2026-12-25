"""Configuracion del logging estructurado (con la libreria structlog).

QUE ES "LOGGING"
Es el registro de lo que va pasando mientras el programa se ejecuta: "se
recibio una peticion", "se llamo al LLM", "fallo tal cosa". Sin esto, cuando
algo va mal no hay forma de reconstruir que paso.

QUE ES "ESTRUCTURADO"
En vez de escribir frases sueltas ("La llamada tardo 3.2 segundos"),
registramos cada evento como un diccionario con campos con nombre
(modelo, proveedor, tokens, latencia...). Eso permite despues filtrar,
sumar costes o detectar picos de latencia sin tener que leer frases y
adivinar los numeros a mano.

Ver el apunte de la leccion de esta sesion:
material-lidr/plataforma/sesion-03/07-observabilidad-logging-trazabilidad-apunte.md
"""

import logging

import structlog

from app.config import get_settings


def configure_logging() -> None:
    """Prepara structlog. Se llama una sola vez, al arrancar la aplicacion.

    Dos salidas distintas segun el entorno (variable APP_ENV):
    - "development" (por defecto en este proyecto): texto en color, facil
      de leer en la terminal mientras programamos.
    - "production": JSON (una linea = un diccionario completo). Las
      herramientas de monitorizacion (Elasticsearch, Loki, CloudWatch...)
      esperan este formato para poder indexar y buscar en los logs.
    """
    # get_settings(), no os.environ: los valores de .env no llegan al entorno del proceso.
    settings = get_settings()
    log_level = settings.LOG_LEVEL.upper()

    # Estos "processors" se aplican en orden a cada evento de log, uno
    # detras de otro, como una cadena de montaje: cada uno añade o cambia
    # algo antes de pasarlo al siguiente.
    shared_processors = [
        # Vuelca en cada evento las variables puestas con bind_contextvars()
        # (p. ej. request_id, ver llm_service.py): asi una misma peticion deja
        # el mismo campo en el log del render del prompt, el del cache y el
        # de la llamada al LLM, sin tener que pasarlo a mano por cada funcion.
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,  # añade el nivel: info/warning/error
        structlog.processors.TimeStamper(fmt="iso"),  # añade la fecha/hora exacta
        # Archivo + linea desde donde se llamo a logger.info()/.warning()/etc.
        # Sin esto, un evento repetido en varios sitios (p. ej. "cache_hit" en
        # llm_service.py) no se puede distinguir de donde salio exactamente -
        # comentario del profesor en la Sesion 3 en directo (2026-12-01),
        # pendiente desde entonces (ver BACKLOG.md).
        structlog.processors.CallsiteParameterAdder(
            {structlog.processors.CallsiteParameter.FILENAME, structlog.processors.CallsiteParameter.LINENO}
        ),
    ]

    if settings.APP_ENV == "production":
        processors = shared_processors + [structlog.processors.JSONRenderer()]
    else:
        # ConsoleRenderer: salida en color, pensada para leerla una persona
        # en la terminal mientras desarrolla, no para que la procese una
        # maquina.
        processors = shared_processors + [structlog.dev.ConsoleRenderer()]

    structlog.configure(
        processors=processors,
        # Filtra por nivel: con LOG_LEVEL=INFO (el valor por defecto), los
        # mensajes de tipo "debug" (muy detallados) no se muestran.
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, log_level)),
    )


def get_logger(**contexto_inicial: object) -> structlog.BoundLogger:
    """Devuelve un logger listo para usar.

    `contexto_inicial` son campos que se repetiran en TODAS las lineas que
    se registren con este logger, sin tener que volver a escribirlos cada
    vez (p. ej. get_logger(componente="wrapper") hace que cada linea que
    salga de ahi lleve ya componente="wrapper").
    """
    return structlog.get_logger().bind(**contexto_inicial)
