from fastapi import Depends, FastAPI

from app.config import get_settings
from app.logging_config import configure_logging
from app.routers import estimations, sessions
from app.security import exigir_acceso, limitar_ritmo

# Antes del resto: sin esto, structlog usa su configuracion por defecto y
# nunca aplica APP_ENV (JSON en produccion) ni LOG_LEVEL.
configure_logging()

# Fail fast: valida la configuracion (clave del proveedor, etc.) al arrancar
# el servicio, no en la primera peticion real.
get_settings()


def crear_app() -> FastAPI:
    en_produccion = get_settings().APP_ENV == "production"
    aplicacion = FastAPI(
        title="Estimador CAG",
        description=(
            "Servicio que recibe la descripcion tipada de un proyecto de software y "
            "devuelve una estimacion generada por un LLM, con el prompt renderizado "
            "desde plantillas Jinja2 versionadas (app/prompts/estimation/)."
        ),
        version="0.2.0",
        openapi_url=None if en_produccion else "/openapi.json",  # sin el, tampoco hay /docs ni /redoc
    )
    proteccion = [Depends(exigir_acceso), Depends(limitar_ritmo)]
    aplicacion.include_router(estimations.router, dependencies=proteccion)
    aplicacion.include_router(sessions.router, dependencies=proteccion)

    @aplicacion.get("/health")
    async def health() -> dict:
        """Estado del servicio."""
        return {"status": "ok"}

    return aplicacion


app = crear_app()
