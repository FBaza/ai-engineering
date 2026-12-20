"""Generacion de JSON validado con reintento ("ciclo fix·retry"), D-049.

QUE PROBLEMA RESUELVE
Hasta ahora (Tier, D-047), si el LLM devolvia un JSON que no pasaba la
validacion Pydantic, el error se propagaba sin mas — una sola oportunidad.
Esta es la pieza central que se aparco en D-041 de la Sesion 4
("structured output con Instructor + ciclo fix·retry"): si la validacion
falla, se le devuelve al modelo el error exacto y se le pide que lo
corrija, antes de rendirse. Aqui se construye a mano (litellm + Pydantic +
app/services/json_utils.py), reutilizando lo que ya existia en el proyecto,
en vez de anadir `instructor` como dependencia nueva - ver DECISIONS.md
D-049 para el porque.
"""

from pydantic import BaseModel, ValidationError

from app.logging_config import get_logger
from app.services import llm_wrapper
from app.services.json_utils import extraer_primer_json

logger = get_logger(componente="structured_generation")

DEFAULT_INTENTOS_MAXIMOS = 2


def generar_json_validado(
    mensajes: list[dict],
    max_tokens: int,
    schema_cls: type[BaseModel],
    intentos_maximos: int = DEFAULT_INTENTOS_MAXIMOS,
    proveedor_preferido: str | None = None,
) -> tuple[BaseModel, dict]:
    """Pide JSON al LLM y lo valida contra `schema_cls`, reintentando con el error si falla.

    Devuelve `(instancia_validada, metadatos_acumulados)`. `metadatos_acumulados` suma
    tokens/coste/latencia de TODOS los intentos (normalmente 1; 2 solo si el primero
    no valida); `model`/`provider`/`fallback_used` reflejan el ULTIMO intento.

    `proveedor_preferido`: igual que en `llm_wrapper.generar_respuesta_chat()` - se
    respeta en TODOS los reintentos, no solo el primero.
    """
    metadatos: dict = {}
    mensajes_intento = list(mensajes)
    tokens_intento = max_tokens
    ultimo_error: Exception | None = None

    for intento in range(1, intentos_maximos + 1):
        resultado = llm_wrapper.generar_respuesta_chat(
            mensajes_intento,
            max_tokens=tokens_intento,
            response_format={"type": "json_object"},
            proveedor_preferido=proveedor_preferido,
        )
        metadatos["tokens_in"] = (metadatos.get("tokens_in") or 0) + (resultado.get("tokens_in") or 0)
        metadatos["tokens_out"] = (metadatos.get("tokens_out") or 0) + (resultado.get("tokens_out") or 0)
        metadatos["cost_usd"] = (metadatos.get("cost_usd") or 0.0) + (resultado.get("cost_usd") or 0.0)
        metadatos["latency_ms"] = (metadatos.get("latency_ms") or 0.0) + (resultado.get("latency_ms") or 0.0)
        metadatos["fallback_used"] = metadatos.get("fallback_used", False) or resultado.get("fallback_used", False)
        metadatos["model"] = resultado.get("model")
        metadatos["provider"] = resultado.get("provider")

        try:
            texto_json = extraer_primer_json(resultado["estimation"])
            instancia = schema_cls.model_validate_json(texto_json)
            if intento > 1:
                logger.info("structured_output_fix_retry_recuperado", schema=schema_cls.__name__, intento=intento)
            return instancia, metadatos
        except (ValidationError, ValueError) as exc:
            # ValueError cubre tambien json.JSONDecodeError (subclase) cuando
            # extraer_primer_json no encuentra JSON valido en absoluto, no
            # solo cuando el JSON es valido pero no cumple el schema.
            ultimo_error = exc
            if intento >= intentos_maximos:
                break

            if resultado.get("finish_reason") == "length":
                # HALLAZGO REAL (D-049, verificado en vivo con tier=developer +
                # Actor-Critic-Boss): el error no era JSON mal formado, era JSON
                # TRUNCADO - el modelo se quedo sin tokens a mitad de una cadena
                # ("Unterminated string..."). Reintentar con el mismo presupuesto
                # de tokens falla por la misma razon, no por azar (visto fallar
                # dos veces seguidas con identico sintoma). Aqui se amplia el
                # presupuesto en vez de pedir una "correccion": el contenido ya
                # generado era correcto, solo necesitaba mas espacio para acabar.
                tokens_intento = int(tokens_intento * 1.6)
                logger.warning(
                    "structured_output_truncado_ampliando_tokens",
                    schema=schema_cls.__name__,
                    intento=intento,
                    nuevo_max_tokens=tokens_intento,
                )
            else:
                logger.warning(
                    "structured_output_validacion_fallida_reintentando",
                    schema=schema_cls.__name__,
                    intento=intento,
                    error=str(exc),
                )
                mensajes_intento = [
                    *mensajes_intento,
                    {"role": "assistant", "content": resultado["estimation"]},
                    {
                        "role": "user",
                        "content": (
                            f"Tu respuesta anterior no es un JSON valido para el schema esperado. Error de validacion:\n{exc}\n\n"
                            "Corrigela y devuelve EXCLUSIVAMENTE el JSON completo corregido, con el mismo formato que se te pidio."
                        ),
                    },
                ]

    assert ultimo_error is not None  # el bucle solo sale sin return si hubo al menos un ValidationError
    raise ultimo_error
