"""Cache "exact match" de respuestas del LLM, usando Redis.

QUE PROBLEMA RESUELVE
Si alguien pega la MISMA transcripcion dos veces (por error, o porque quiere
volver a ver la estimacion de ayer), sin cache el sistema llamaria dos veces
al LLM: paga dos veces los tokens y el usuario espera dos veces los
3-5 segundos de respuesta. Con cache, la segunda vez la respuesta sale al
instante y no cuesta nada.

POR QUE "EXACT MATCH"
Es el tipo de cache mas simple: solo hay "cache hit" (acierto) si el texto
de entrada es IDENTICO, caracter a caracter, a uno que ya se proceso antes.
Si el usuario reformula la pregunta de otra forma, no hay acierto (eso se
llama cache "semantico" y es mas complejo: queda fuera de este ejercicio,
ver el apunte de la leccion).

COMO SE CALCULA LA "CLAVE" DEL CACHE
No basta con usar el texto de la transcripcion como clave: si cambia el
modelo, el proveedor o el system prompt (que en este proyecto incluye los
ejemplos CAG), la respuesta tambien cambiaria aunque la transcripcion sea
igual. Por eso la clave se calcula con un "hash" (una huella digital unica)
de TODOS esos datos juntos. Si cambia cualquiera de ellos, la huella
cambia, y automaticamente dejamos de usar las respuestas antiguas (esto se
llama "invalidacion implicita": no hay que borrar nada a mano).

Ver el apunte de la leccion de esta sesion:
material-lidr/plataforma/sesion-03/05-cacheo-inteligente-apunte.md
"""

import hashlib
import json

import redis

from app.logging_config import get_logger

logger = get_logger(componente="cache")


class CacheService:
    """Envoltorio sencillo sobre Redis para guardar y leer respuestas cacheadas."""

    def __init__(self, redis_url: str, ttl_segundos: int) -> None:
        # decode_responses=True hace que Redis nos devuelva texto normal de
        # Python (str) en vez de bytes, mas comodo de usar aqui.
        self._redis = redis.from_url(redis_url, decode_responses=True)
        self._ttl_segundos = ttl_segundos

    def _calcular_clave(self, transcripcion: str, modelo: str, system_prompt: str) -> str:
        """Genera la huella digital (hash) que identifica esta llamada concreta."""
        datos = json.dumps(
            {"transcripcion": transcripcion, "modelo": modelo, "system_prompt": system_prompt},
            sort_keys=True,  # sort_keys: para que el mismo contenido siempre de el mismo hash
        )
        huella = hashlib.sha256(datos.encode()).hexdigest()
        return f"estimacion:{huella}"

    def buscar(self, transcripcion: str, modelo: str, system_prompt: str) -> dict | None:
        """Busca si ya existe una respuesta guardada para esta llamada exacta.

        Devuelve el diccionario guardado si hay acierto ("cache hit"), o
        None si no hay nada guardado todavia ("cache miss").
        """
        clave = self._calcular_clave(transcripcion, modelo, system_prompt)
        try:
            guardado = self._redis.get(clave)
        except redis.RedisError as exc:
            # Si Redis no responde (por ejemplo, el contenedor Docker no
            # esta levantado), no queremos que el estimador entero deje de
            # funcionar: avisamos y seguimos sin cache, como si no hubiera
            # acierto. Mejor una respuesta mas lenta que una app rota.
            logger.warning("cache_no_disponible", error=str(exc))
            return None

        if guardado is None:
            return None

        return json.loads(guardado)

    def guardar(self, transcripcion: str, modelo: str, system_prompt: str, resultado: dict) -> None:
        """Guarda una respuesta en el cache, con caducidad (TTL)."""
        clave = self._calcular_clave(transcripcion, modelo, system_prompt)
        try:
            self._redis.setex(clave, self._ttl_segundos, json.dumps(resultado))
        except redis.RedisError as exc:
            logger.warning("cache_no_disponible", error=str(exc))
