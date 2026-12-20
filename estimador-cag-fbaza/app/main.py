from fastapi import FastAPI

from app.config import get_settings
from app.logging_config import configure_logging
from app.routers import estimations, sessions

# Antes del resto: sin esto, structlog usa su configuracion por defecto y
# nunca aplica APP_ENV (JSON en produccion) ni LOG_LEVEL.
configure_logging()

# Fail fast: valida la configuracion (clave del proveedor, etc.) al arrancar
# el servicio, no en la primera peticion real.
get_settings()

app = FastAPI(
    title="Estimador CAG",
    description=(
        "Servicio que recibe la descripcion tipada de un proyecto de software y "
        "devuelve una estimacion generada por un LLM, con el prompt renderizado "
        "desde plantillas Jinja2 versionadas (app/prompts/estimation/)."
    ),
    version="0.1.0",
)

app.include_router(estimations.router)
app.include_router(sessions.router)


@app.get("/health")
async def health() -> dict:
    """Estado del servicio."""
    return {"status": "ok"}
