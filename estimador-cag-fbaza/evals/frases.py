"""Busca en las frases del estimador totales que no son los de su tabla (D-078).

No hace falta saber de que habla la frase: una cifra de horas o de euros del tamano del total
(desde el 70 %) tiene que ser una que conste. Si no consta, es un total equivocado.
Las semanas no se comprueban: \u00abquedan 6 semanas\u00bb o \u00abla semana 1\u00bb son correctas y no son la duracion.
"""

import re
from itertools import combinations
from typing import Any

from app.vistas import con_margen

_NUMERO = r"\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+(?:[.,]\d+)?"
_CIFRA = re.compile(rf"({_NUMERO})\s*(mil\b|k\b)?\s*(horas?\b|h\b|\u20ac|euros?\b|eur\b)", re.IGNORECASE)
_SUELTO = re.compile(rf"({_NUMERO})\s*(mil\b|k\b)?", re.IGNORECASE)
# Una posibilidad que aun no se aplica: "si lo quitaras, bajarias a 295 horas".
_HIPOTESIS = re.compile(r"\bsi\b|\bsin\b|quit|ahorr|reduc|elimin|a\u00f1ad|opcional|r\u00eda", re.IGNORECASE)
_DESDE = 0.7
_TOLERANCIA = 0.005


def _valor(numero: str, miles: str | None) -> float:
    entero = re.fullmatch(r"\d{1,3}([.,]\d{3})+", numero)
    valor = float(re.sub(r"[.,]", "", numero) if entero else numero.replace(",", "."))
    return valor * 1000 if miles else valor


def _textos(dato: Any) -> list[str]:
    if isinstance(dato, str):
        return [dato]
    if isinstance(dato, dict):
        dato = list(dato.values())
    return [t for x in dato for t in _textos(x)] if isinstance(dato, list) else []


def _validas(salida: dict, anteriores: list[dict], mensajes: list[str], total: str, parte: str) -> tuple[set[float], set[float]]:
    """Las cifras que constan y, aparte, las de quitar o anadir hasta dos cosas."""
    actual = salida[total]
    totales = {actual, *(s[total] for s in anteriores)}
    dichas = {_valor(*m) for t in mensajes for m in _SUELTO.findall(t)}
    filas = [f for s in [*anteriores, salida] for clave in ("phases", "items", "components") for f in s.get(clave) or []]
    partes = {f[parte] for f in filas if f.get(parte)}
    constan = totales | {con_margen(t) for t in totales} | dichas | {abs(d - t) for d in dichas for t in totales} | partes
    extras = [e["hours"] for s in [*anteriores, salida] for e in s.get("optional_extras") or []] if parte == "hours" else []
    juegos = [c for n in (1, 2) for c in combinations(sorted(partes), n)]
    posibles = {actual - sum(c) for c in juegos} | {actual + sum(c) for n in (1, 2) for c in combinations(extras, n)}
    return constan, posibles


def totales_erroneos(salida: dict, anteriores: list[dict], mensajes: list[str]) -> list[str]:
    """Las frases con un total que no consta. `anteriores`: las estimaciones de los mensajes previos."""
    if not salida.get("total_hours"):
        return []
    anteriores = [s for s in anteriores if s.get("total_hours")]
    por_unidad = {
        "h": (salida["total_hours"], _validas(salida, anteriores, mensajes, "total_hours", "hours")),
        "eur": (salida["total_cost_eur"], _validas(salida, anteriores, mensajes, "total_cost_eur", "cost_eur")),
    }
    malas = []
    for texto in _textos(salida):
        for frase in re.split(r"(?<=[.;:?!])\s+|\n", texto):
            for m in _CIFRA.finditer(frase):
                valor = _valor(m[1], m[2])
                total, (constan, posibles) = por_unidad["h" if m[3].lower().startswith("h") else "eur"]
                admitidas = constan | posibles if _HIPOTESIS.search(frase) else constan
                if valor >= _DESDE * total and not any(abs(valor - a) <= _TOLERANCIA * valor for a in admitidas):
                    malas.append(f"{m[0].strip()} (total: {total:g}): {frase.strip()}")
    return malas
