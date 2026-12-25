from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion de la aplicacion, cargada desde variables de entorno / .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    ANTHROPIC_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    LLM_PROVIDER: Literal["anthropic", "openai"] = "anthropic"

    # Antes habia un solo LLM_MODEL que habia que cambiar a mano segun el
    # proveedor. Ahora cada proveedor tiene su propio modelo por defecto, y
    # el wrapper (llm_wrapper.py) usa el de LLM_PROVIDER como principal y el
    # del otro proveedor como respaldo (fallback) si el principal falla.
    ANTHROPIC_MODEL: str = "claude-haiku-4-5"
    OPENAI_MODEL: str = "gpt-4o-mini"

    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # Redis: donde vive el cache de respuestas (ver cache_service.py).
    # "redis://localhost:6379" asume Redis corriendo en este mismo equipo,
    # en el puerto por defecto (es lo que monta docker-compose.yml).
    REDIS_URL: str = "redis://localhost:6379"
    # Cuanto tiempo (en segundos) se conserva una respuesta en cache antes de
    # caducar. 86400 segundos = 24 horas (recomendado en la leccion de
    # cacheo: las transcripciones y el contexto CAG no cambian a menudo).
    CACHE_TTL_SECONDS: int = 86400

    # Sesion 5: cuantos turnos (par user+assistant) conserva la ventana
    # deslizante del historial conversacional antes de descartar los mas
    # antiguos. El project_metadata (ver app/sessions.py) sobrevive al
    # truncado porque vive en una estructura aparte.
    MAX_CONVERSATION_TURNS: int = 6
    # Acotar mensajes no acota contexto: con respuestas largas, 6 turnos pueden
    # ocupar 17.000 tokens (piloto del stress test, D-064). Se aplican los dos limites.
    MAX_HISTORY_TOKENS: int = 2500

    MAX_ATTACHMENT_CHARS: int = 60_000
    MAX_ATTACHMENT_MB: int = 10

    # Sin limite, una llamada colgada ocuparia un hilo del servidor indefinidamente.
    LLM_TIMEOUT_SECONDS: int = 90

    # Politica 2 de "cuando olvidar" (ver la leccion de memoria, Sesion 5):
    # una sesion sin actividad durante este tiempo se considera archivada.
    # No hay tarea en segundo plano: se comprueba de forma perezosa al
    # acceder a la sesion (ver obtener_sesion() en app/sessions.py).
    SESSION_TTL_HOURS: int = 24
    # Archivada no es borrada (se puede heredar su memoria), pero tampoco eterna.
    SESSION_RETENTION_HOURS: int = 168

    # Clave que debe enviar el cliente en X-API-Key. Vacia = API abierta, solo para desarrollo local.
    API_ACCESS_KEY: str | None = None
    RATE_LIMIT_PER_MINUTE: int = 30  # por IP; 0 lo desactiva

    # Patron Actor-Critic-Boss (Sesion 5, L5): maximo de iteraciones
    # Actor<->Critic/Boss antes de aceptar la mejor version disponible (ver
    # Anti-patron 3 de la leccion: "iteraciones sin limite"). 2-3 es el
    # rango que recomienda la leccion.
    ACTOR_CRITIC_MAX_ITERATIONS: int = 2

    @model_validator(mode="after")
    def validar_clave_del_proveedor(self) -> "Settings":
        """Exige la clave del proveedor seleccionado (fail fast al arrancar, no en la primera peticion)."""
        if self.LLM_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY es obligatoria cuando LLM_PROVIDER=anthropic")
        if self.LLM_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY es obligatoria cuando LLM_PROVIDER=openai")
        if self.APP_ENV == "production" and len(self.API_ACCESS_KEY or "") < 16:
            raise ValueError("API_ACCESS_KEY (16 caracteres o mas) es obligatoria cuando APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings como singleton: se valida una sola vez, al arrancar (fail fast)."""
    return Settings()
