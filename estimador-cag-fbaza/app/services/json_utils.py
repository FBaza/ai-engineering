"""Utilidad compartida para limpiar JSON envuelto en Markdown.

Extraida de llm_service.py (donde vivia como funcion privada) para que
app/services/actor_critic_boss.py pueda reutilizarla sin crear un import
circular entre ambos modulos (ver DECISIONS.md D-048).
"""

import json
import re

_PATRON_BLOQUE_CODIGO = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def limpiar_json_markdown(texto: str) -> str:
    """Quita el envoltorio ```json ... ``` que algunos proveedores anaden pese a `response_format`.

    HALLAZGO REAL (verificado con una llamada real a Anthropic, no de memoria,
    Sesion 5, D-044): `response_format={"type": "json_object"}` esta
    documentado como soportado por litellm para forzar JSON, pero con
    Anthropic via litellm el modelo (aqui `claude-haiku-4-5`) sigue
    devolviendo el JSON envuelto en un bloque de codigo Markdown
    (```json ... ```), lo que rompe `model_validate_json()` con un error de
    parseo. Se quita el envoltorio aqui, de forma defensiva, en vez de
    asumir que `response_format` ya deja el texto limpio.
    """
    return _PATRON_BLOQUE_CODIGO.sub("", texto.strip()).strip()


def extraer_primer_json(texto: str) -> str:
    """Extrae el primer objeto JSON completo de `texto`, ignorando cualquier texto detras.

    SEGUNDO HALLAZGO REAL (D-047/D-048, estimaciones por tier con schemas mas
    grandes que ProjectMetadata): ademas del envoltorio Markdown (ver
    `limpiar_json_markdown`), Anthropic via litellm a veces anade una frase
    de cierre DESPUES del JSON pese a la instruccion "devuelve EXCLUSIVAMENTE
    JSON" (p. ej. "...}\\n\\nEspero que esto ayude a dar cierre de horas."),
    lo que rompe `model_validate_json()` con 'trailing characters'. En vez de
    asumir que el texto entero es JSON valido, se localiza el primer `{` y se
    decodifica solo ESE objeto con `json.JSONDecoder.raw_decode`, que se
    detiene en cuanto el objeto esta completo sin importar que venga despues.
    """
    texto_limpio = limpiar_json_markdown(texto)
    inicio = texto_limpio.find("{")
    if inicio == -1:
        return texto_limpio
    objeto, _ = json.JSONDecoder().raw_decode(texto_limpio, inicio)
    return json.dumps(objeto)
