"""Los totales que aparecen en las frases del modelo los pone el codigo (desde v4, D-078).

El modelo escribe marcadores, como [HORAS], y aqui se cambian por la misma cifra que se ve
en la tabla. Antes redactaba la frase con un total calculado a ojo, y podia no coincidir.
"""

import re
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

if TYPE_CHECKING:  # estimaciones.py usa este modulo
    from app.estimaciones import Version

DE_LA_ESTIMACION = frozenset({"HORAS", "COSTE", "SEMANAS", "PERSONAS"})
DEL_CAMBIO = frozenset({"CAMBIO_HORAS", "CAMBIO_COSTE"})

# Si el modelo repite la unidad detras ("[HORAS] horas"), se absorbe.
_MARCADOR = re.compile(r"\[(CAMBIO_HORAS|CAMBIO_COSTE|HORAS|COSTE|SEMANAS|PERSONAS)\](?:\s*(?:horas?|h|euros?|eur|\u20ac|semanas?|personas?)(?!\w))?", re.IGNORECASE)
_PARECIDO = re.compile(r"\[((?:CAMBIO|HORAS|COSTE|SEMANAS|PERSONAS)[A-Z_]*)\]", re.IGNORECASE)


def comprobar_marcadores(respuesta: BaseModel, permitidos: frozenset[str]) -> None:
    """Un marcador que no se puede rellenar acabaria en la pantalla: se rechaza para reintentar."""
    sobran = {m.upper() for m in _PARECIDO.findall(respuesta.model_dump_json())} - permitidos
    if sobran:
        raise ValueError(f"Marcadores no validos: {sorted(sobran)}. Validos en esta respuesta: {sorted(permitidos) or 'ninguno'}")


def _numero(valor: float) -> str:
    texto = f"{valor:,.1f}".removesuffix(".0")
    return texto.translate(str.maketrans(",.", ".,"))


def _con_unidad(valor: float, unidad: str) -> str:
    return f"{_numero(valor)} {unidad if valor == 1 else unidad + 's'}"


def valores(versiones: "list[Version]", cambia: bool) -> dict[str, str]:
    v = versiones[-1]
    anterior = versiones[-2] if cambia and len(versiones) > 1 else v
    minimo, maximo = v.duration_weeks_range
    return {
        "HORAS": _con_unidad(v.total_hours, "hora"),
        "COSTE": f"{_numero(round(v.total_cost_eur))} \u20ac",
        "SEMANAS": _con_unidad(minimo, "semana") if minimo == maximo else f"{minimo}-{maximo} semanas",
        "PERSONAS": _con_unidad(v.personas, "persona"),
        "CAMBIO_HORAS": _con_unidad(round(abs(v.total_hours - anterior.total_hours), 1), "hora"),
        "CAMBIO_COSTE": f"{_numero(round(abs(v.total_cost_eur - anterior.total_cost_eur)))} \u20ac",
    }


def rellenar(dato: Any, cifras: dict[str, str]) -> Any:
    """Cambia los marcadores en un texto, o en todos los textos de una lista o un diccionario."""
    if isinstance(dato, str):
        return _MARCADOR.sub(lambda m: cifras[m[1].upper()], dato)
    if isinstance(dato, list):
        return [rellenar(x, cifras) for x in dato]
    if isinstance(dato, dict):
        return {k: rellenar(x, cifras) for k, x in dato.items()}
    return dato


def rellenar_version(v: "Version", cifras: dict[str, str]) -> "Version":
    """Lo que escribio el modelo y se conserva. El mensaje del usuario no se toca."""
    return v.model_copy(update=rellenar({"assumptions": v.assumptions, "reasons": v.reasons, "text": v.text}, cifras))
