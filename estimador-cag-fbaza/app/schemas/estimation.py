from pydantic import BaseModel, Field


class EstimationRequest(BaseModel):
    """Peticion de estimacion: la transcripcion de una reunion con el cliente."""

    transcription: str = Field(..., min_length=20, description="Transcripcion de la reunion a estimar")


class EstimationResponse(BaseModel):
    """Estimacion generada por el LLM, con metadatos de la llamada.

    Los campos de metadatos (tokens, coste, latencia, cache, fallback) se
    añadieron en la Sesion 3, al pasar por el wrapper de abstraccion con
    cache y logging (antes solo se devolvian estimation/model/provider).
    """

    estimation: str = Field(..., description="Estimacion generada, en markdown")
    model: str = Field(..., description="Modelo del LLM usado")
    provider: str = Field(..., description="Proveedor del LLM usado")
    tokens_in: int | None = Field(None, description="Tokens de entrada consumidos")
    tokens_out: int | None = Field(None, description="Tokens de salida generados")
    cost_usd: float | None = Field(None, description="Coste aproximado en USD de esta llamada")
    latency_ms: float | None = Field(None, description="Tiempo que tardo la llamada, en milisegundos")
    cache_hit: bool = Field(False, description="Si la respuesta vino del cache, sin llamar al LLM")
    fallback_used: bool = Field(False, description="Si se tuvo que usar el proveedor de respaldo")
