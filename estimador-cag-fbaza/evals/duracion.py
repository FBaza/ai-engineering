"""Comprueba si una respuesta de texto libre cumple la regla de duracion (D-076).

En texto libre las semanas las escribe el modelo: el codigo no las corrige, solo las
comprueba. Es informativo y no cuenta como fallo en el golden dataset, para que los
resultados sigan siendo comparables con los de v1.
"""

import re

from app.estimaciones import semanas

_NUMERO = r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
_RANGO_SEMANAS = re.compile(rf"{_NUMERO}(?:\s*(?:-|–|a|y)\s*{_NUMERO})?\s*semanas?\b", re.IGNORECASE)
_HORAS = re.compile(rf"{_NUMERO}\s*(?:horas|h)\b", re.IGNORECASE)


def _a_numero(texto: str) -> float:
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", texto):
        return float(re.sub(r"[.,]", "", texto))
    return float(texto.replace(",", "."))


def _frase(texto: str, clave: str, patron: re.Pattern) -> re.Match | None:
    """La cifra de la ultima linea que contiene `clave`, a partir de esa palabra."""
    for linea in reversed(texto.replace("*", "").splitlines()):
        posicion = linea.lower().rfind(clave)
        if posicion >= 0 and (hallado := patron.search(linea, posicion)):
            return hallado
    return None


def cumple_la_regla(texto: str, personas: int | None = None) -> bool | None:
    """None si no se encuentran las horas totales o la duracion: hay que leerlo a mano."""
    horas = _frase(texto, "total", _HORAS)
    duracion = _frase(texto, "duraci", _RANGO_SEMANAS) or _frase(texto, "total", _RANGO_SEMANAS)
    if horas is None or duracion is None:
        return None
    minimo = _a_numero(duracion[1])
    maximo = _a_numero(duracion[2]) if duracion[2] else minimo
    esperado = semanas(_a_numero(horas[1]), personas or 2)
    return esperado[0] <= minimo <= maximo <= esperado[1]
