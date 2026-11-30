"""Calculo del coste aproximado (en USD) de una llamada al LLM.

DOS FUENTES DE PRECIO, POR ORDEN DE PREFERENCIA

1. `litellm.completion_cost()` (la que se usa casi siempre). La propia
   libreria `litellm` mantiene una base de datos de precios por modelo,
   sacada de las paginas oficiales de tarifas de cada proveedor, y la
   actualiza con cada nueva version de la libreria. Es la misma fuente que
   usa la funcion de "tracking de costes" de LiteLLM mencionada en la
   leccion de abstraccion de proveedores de esta sesion. No es la factura
   exacta (los proveedores pueden cambiar precios entre una actualizacion
   de litellm y la siguiente), pero es mucho mas fiable que escribir
   nosotros mismos una tabla de precios a mano.

2. Nuestra tabla de respaldo (mas abajo), SOLO para cuando litellm no
   reconoce el modelo (por ejemplo, un nombre de modelo muy nuevo que
   todavia no esta en su base de datos). Si se usa este camino, queda
   registrado en el log como aviso, para que se note que el numero es
   menos fiable que el de litellm.

En ningun caso esto sustituye a la factura real: esa siempre la da la
consola del proveedor (console.anthropic.com o platform.openai.com).
"""

from dataclasses import dataclass

import litellm

from app.logging_config import get_logger

logger = get_logger(componente="pricing")


@dataclass(frozen=True)
class PrecioModelo:
    """Precio de un modelo concreto, en dolares por cada 1000 tokens."""

    usd_por_1000_tokens_entrada: float
    usd_por_1000_tokens_salida: float


# Tabla de RESPALDO, solo para cuando litellm no conoce el modelo. Son
# precios aproximados a fecha de escribir este codigo: si se usan de
# verdad, conviene revisarlos contra la pagina de precios oficial del
# proveedor.
PRECIOS_DE_RESPALDO: dict[str, PrecioModelo] = {
    "claude-haiku-4-5": PrecioModelo(usd_por_1000_tokens_entrada=0.001, usd_por_1000_tokens_salida=0.005),
    "gpt-4o-mini": PrecioModelo(usd_por_1000_tokens_entrada=0.00015, usd_por_1000_tokens_salida=0.0006),
}
PRECIO_DESCONOCIDO = PrecioModelo(usd_por_1000_tokens_entrada=0.001, usd_por_1000_tokens_salida=0.003)


def _coste_de_respaldo(modelo: str, tokens_entrada: int, tokens_salida: int) -> float:
    precio = PRECIOS_DE_RESPALDO.get(modelo, PRECIO_DESCONOCIDO)
    coste_entrada = (tokens_entrada / 1000) * precio.usd_por_1000_tokens_entrada
    coste_salida = (tokens_salida / 1000) * precio.usd_por_1000_tokens_salida
    return round(coste_entrada + coste_salida, 6)


def calcular_coste_usd(modelo: str, tokens_entrada: int, tokens_salida: int, respuesta_litellm: object = None) -> float:
    """Calcula el coste de una llamada. Intenta primero con litellm; si no
    puede (modelo no reconocido), usa la tabla de respaldo.

    `respuesta_litellm` es el objeto de respuesta completo que devuelve
    litellm (con `.usage`, `.model`, etc.) - si se pasa, litellm puede
    calcular el coste de forma mas fiable que si solo le damos el nombre
    del modelo y los numeros de tokens sueltos.
    """
    if respuesta_litellm is not None:
        try:
            return round(litellm.completion_cost(completion_response=respuesta_litellm), 6)
        except Exception as exc:  # noqa: BLE001 - litellm no reconoce este modelo todavia
            logger.warning("coste_por_tabla_de_respaldo", modelo=modelo, motivo=str(exc))

    return _coste_de_respaldo(modelo, tokens_entrada, tokens_salida)
