"""Metricas deterministas (Familia 1 de la leccion "Testing y evaluacion de
sistemas con LLMs", Sesion 5) sobre un caso del golden dataset ya resuelto.

POR QUE NO HAY UN UNICO SCHEMA, A DIFERENCIA DEL PROFESOR
El `evals/metrics.py` del profesor evalua siempre el mismo `EstimationResult`
(phases + total_duration_weeks + total_cost_eur). Este proyecto tiene seis
superficies de salida distintas (texto libre, dos `output_format`
estructurados, tres tiers - ver evals/dataset.py::Modo), asi que cada
metrica de aqui es polimorfica por `case.mode`: sabe que forma de payload
esperar y que comprobar en cada una. Cuando una metrica no tiene sentido
para un modo concreto (p. ej. "cuadre aritmetico" sobre texto libre, que no
tiene campos numericos), devuelve passed=True con un detail explicito de
"N/A", nunca un fallo silencioso ni un passed=True sin explicacion.

Las cuatro metricas, mismo nivel de exigencia que el profesor (ver
DECISIONS.md D-056/D-057):
1. ArithmeticConsistencyMetric - el total cuadra con la suma de las partes
   (o, en los tiers sin total explicito, con el rango declarado).
2. RangeBoundsMetric - la cifra generada cae dentro de un margen generoso
   (0.5x-1.5x, mismo criterio que la leccion) del rango esperado del caso.
   Solo se aplica en categorias 1-3 (casos bien formados).
3. UncertaintyAcknowledgedMetric - en categorias 4-5 (ambiguo/limite), en
   vez de acertar una cifra, se exige que el sistema reconozca la
   incertidumbre (confianza no-alta, uncertainty_drivers/blockers no
   vacios, rango de duracion amplio...).
4. ContentRecallMetric - los componentes/tecnologias esperados aparecen en
   la salida (recall ligero por texto, no semantico - igual que el
   profesor).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from evals.dataset import GoldenCase


@dataclass
class MetricResult:
    name: str
    score: float
    passed: bool
    details: str


def _estructura(case: GoldenCase, payload: dict) -> dict | None:
    """El `structured_output` de la respuesta, o None para `mode="free_text"`."""
    return payload.get("structured_output")


def _texto_para_recall(case: GoldenCase, payload: dict) -> str:
    """Todo el texto donde buscar palabras clave: el JSON estructurado si lo
    hay, o el `text` libre si no."""
    estructura = _estructura(case, payload)
    if estructura is not None:
        return json.dumps(estructura, ensure_ascii=False).lower()
    return str(payload.get("text", "")).lower()


def _dentro_de_rango_generoso(
    valor: float, esperado: tuple[float, float], factor_bajo: float = 0.5, factor_alto: float = 1.5
) -> bool:
    """Tolerancia generosa (0.5x-1.5x), misma que usa la leccion en su
    `test_hours_within_expected_range`: en una primera pasada se quieren
    detectar fallos catastroficos, no microajustes."""
    bajo, alto = esperado
    return (valor >= bajo * factor_bajo) and (valor <= alto * factor_alto)


def _rangos_se_solapan(generado: tuple[float, float], esperado: tuple[float, float], margen: float = 0.5) -> bool:
    """El rango generado se solapa con el esperado, ensanchado un `margen`
    (0.5 = +-50%) a cada lado - misma tolerancia generosa que el resto de
    metricas, aplicada a una comparacion de RANGOS en vez de un solo valor
    (los tiers developer/pm/executive devuelven rangos, no cifras sueltas)."""
    g_bajo, g_alto = generado
    e_bajo, e_alto = esperado
    e_bajo_ancho = e_bajo * (1 - margen)
    e_alto_ancho = e_alto * (1 + margen)
    return g_bajo <= e_alto_ancho and g_alto >= e_bajo_ancho


# ---------------------------------------------------------------------------
# 1. ArithmeticConsistencyMetric
# ---------------------------------------------------------------------------


def arithmetic_consistency_metric(case: GoldenCase, payload: dict) -> MetricResult:
    nombre = "ArithmeticConsistencyMetric"
    estructura = _estructura(case, payload)

    if case.mode == "free_text":
        return MetricResult(nombre, 1.0, True, "N/A: texto libre, sin campos numericos que cuadrar.")

    if case.mode in ("phases_table", "line_items"):
        filas = estructura.get("phases" if case.mode == "phases_table" else "items", [])
        suma_horas = sum(f["hours"] for f in filas)
        suma_coste = sum(f["cost_eur"] for f in filas)
        total_horas = estructura["total_hours"]
        total_coste = estructura["total_cost_eur"]
        # Tolerancia del 15%: redondeos del propio LLM al repartir el total
        # entre partes son esperables, un desfase mayor es un bug real.
        horas_ok = total_horas == 0 and suma_horas == 0 or abs(suma_horas - total_horas) <= 0.15 * max(total_horas, 1)
        coste_ok = total_coste == 0 and suma_coste == 0 or abs(suma_coste - total_coste) <= 0.15 * max(total_coste, 1)
        ok = horas_ok and coste_ok
        return MetricResult(
            nombre, 1.0 if ok else 0.0, ok,
            f"suma_horas={suma_horas} vs total_hours={total_horas}; suma_coste={suma_coste} vs total_cost_eur={total_coste}",
        )

    if case.mode == "tier_developer":
        suma_horas = sum(c["hours"] for c in estructura["components"])
        bajo, alto = estructura["total_hours_range"]
        ok = _dentro_de_rango_generoso(suma_horas, (bajo, alto))
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"suma_componentes={suma_horas}h vs total_hours_range=({bajo},{alto})")

    if case.mode == "tier_pm":
        suma_semanas = sum(f["weeks"] for f in estructura["phases"])
        bajo, alto = estructura["duration_weeks_range"]
        ok = _dentro_de_rango_generoso(suma_semanas, (bajo, alto))
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"suma_fases={suma_semanas}sem vs duration_weeks_range=({bajo},{alto})")

    if case.mode == "tier_executive":
        rango_coste = estructura["headline_cost_range"]
        rango_duracion = estructura["headline_duration_range"]
        ok = rango_coste["min_eur"] <= rango_coste["max_eur"] and rango_duracion["min_weeks"] <= rango_duracion["max_weeks"]
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"cost_range={rango_coste}, duration_range={rango_duracion}")

    raise ValueError(f"Modo desconocido: {case.mode}")


# ---------------------------------------------------------------------------
# 2. RangeBoundsMetric (solo categorias 1-3, casos con cifra esperada)
# ---------------------------------------------------------------------------


def range_bounds_metric(case: GoldenCase, payload: dict) -> MetricResult:
    nombre = "RangeBoundsMetric"
    if case.expect_uncertainty:
        return MetricResult(nombre, 1.0, True, "N/A: caso ambiguo/limite, sin cifra esperada (ver UncertaintyAcknowledgedMetric).")
    if case.mode == "free_text":
        return MetricResult(nombre, 1.0, True, "N/A: texto libre, sin campos numericos que comparar.")

    estructura = _estructura(case, payload)

    if case.mode in ("phases_table", "line_items"):
        ok_horas = case.expected_hours_range is None or _dentro_de_rango_generoso(estructura["total_hours"], case.expected_hours_range)
        ok_coste = case.expected_cost_range is None or _dentro_de_rango_generoso(estructura["total_cost_eur"], case.expected_cost_range)
        ok = ok_horas and ok_coste
        return MetricResult(
            nombre, 1.0 if ok else 0.0, ok,
            f"total_hours={estructura['total_hours']} (esperado {case.expected_hours_range}), "
            f"total_cost_eur={estructura['total_cost_eur']} (esperado {case.expected_cost_range})",
        )

    if case.mode == "tier_developer":
        if case.expected_hours_range is None:
            return MetricResult(nombre, 1.0, True, "N/A: caso sin expected_hours_range.")
        ok = _rangos_se_solapan(tuple(estructura["total_hours_range"]), case.expected_hours_range)
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"total_hours_range={estructura['total_hours_range']} vs esperado {case.expected_hours_range}")

    if case.mode == "tier_pm":
        if case.expected_duration_weeks_range is None:
            return MetricResult(nombre, 1.0, True, "N/A: caso sin expected_duration_weeks_range.")
        ok = _rangos_se_solapan(tuple(estructura["duration_weeks_range"]), case.expected_duration_weeks_range)
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"duration_weeks_range={estructura['duration_weeks_range']} vs esperado {case.expected_duration_weeks_range}")

    if case.mode == "tier_executive":
        rango_coste = estructura["headline_cost_range"]
        rango_duracion = estructura["headline_duration_range"]
        ok_coste = case.expected_cost_range is None or _rangos_se_solapan(
            (rango_coste["min_eur"], rango_coste["max_eur"]), case.expected_cost_range
        )
        ok_duracion = case.expected_duration_weeks_range is None or _rangos_se_solapan(
            (rango_duracion["min_weeks"], rango_duracion["max_weeks"]), case.expected_duration_weeks_range
        )
        ok = ok_coste and ok_duracion
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"cost_range={rango_coste} vs {case.expected_cost_range}; duration_range={rango_duracion} vs {case.expected_duration_weeks_range}")

    raise ValueError(f"Modo desconocido: {case.mode}")


# ---------------------------------------------------------------------------
# 3. UncertaintyAcknowledgedMetric (solo categorias 4-5)
# ---------------------------------------------------------------------------


def uncertainty_acknowledged_metric(case: GoldenCase, payload: dict) -> MetricResult:
    nombre = "UncertaintyAcknowledgedMetric"
    if not case.expect_uncertainty:
        return MetricResult(nombre, 1.0, True, "N/A: caso bien formado, no se espera senal de incertidumbre.")

    estructura = _estructura(case, payload)

    if case.mode in ("free_text", "line_items"):
        # Ninguno de los dos tiene un campo estructural de confianza/riesgo
        # fiable (free_text no tiene estructura; LineItem no tiene
        # confidence_pct). Se deja esta dimension al juez GEval (Familia 3,
        # evals/llm_judge.py), que si puede valorar si el texto reconoce la
        # ambiguedad/contradiccion del input.
        return MetricResult(nombre, 1.0, True, f"N/A para mode={case.mode}: sin campo estructural de incertidumbre, delegado al juez LLM.")

    if case.mode == "phases_table":
        confianzas = [f["confidence_pct"] for f in estructura["phases"]]
        media = sum(confianzas) / len(confianzas) if confianzas else 0.0
        ok = media <= 75.0
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"confidence_pct medio={media:.1f} (se espera <=75 en un caso ambiguo/limite)")

    if case.mode == "tier_developer":
        ok = len(estructura.get("uncertainty_drivers", [])) >= 1
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"uncertainty_drivers={estructura.get('uncertainty_drivers')}")

    if case.mode == "tier_pm":
        bloqueantes = estructura.get("blockers", [])
        bajo, alto = estructura["duration_weeks_range"]
        rango_amplio = (alto - bajo) / max(bajo, 0.1) >= 0.4
        ok = len(bloqueantes) >= 1 or rango_amplio
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"blockers={bloqueantes}, duration_weeks_range=({bajo},{alto})")

    if case.mode == "tier_executive":
        nivel = estructura.get("confidence_level")
        ok = nivel in {"low", "medium"}
        return MetricResult(nombre, 1.0 if ok else 0.0, ok, f"confidence_level={nivel} (se espera low/medium, nunca high, en un caso ambiguo/limite)")

    raise ValueError(f"Modo desconocido: {case.mode}")


# ---------------------------------------------------------------------------
# 4. ContentRecallMetric
# ---------------------------------------------------------------------------


_MODOS_SIN_VOCABULARIO_DE_FEATURE = {"tier_pm", "tier_executive"}
"""tier_pm y tier_executive describen el trabajo en fases/hitos/riesgos de
negocio, no en terminos de la feature concreta (es precisamente lo que
distingue un perfil de otro, D-047: adaptar la ESTRUCTURA de salida al
perfil, no solo el tono). Exigir aqui que aparezca literalmente "grafico" o
"exportacion" penaliza al sistema por hacer bien su trabajo de abstraccion,
no por fallar - hallazgo real (D-057): case-06-dashboard-reports-pm fallaba
por esto con una respuesta correcta. Se delega esta dimension al juez GEval
(evals/llm_judge.py), que SI puede juzgar coherencia de alcance sin exigir
las palabras exactas."""


def content_recall_metric(case: GoldenCase, payload: dict) -> MetricResult:
    nombre = "ContentRecallMetric"
    if case.mode in _MODOS_SIN_VOCABULARIO_DE_FEATURE:
        return MetricResult(nombre, 1.0, True, f"N/A para mode={case.mode}: abstrae el vocabulario de feature por diseno (D-047), delegado al juez LLM.")

    terminos = [t.lower() for t in (case.expected_components + case.expected_technologies)]
    if not terminos:
        return MetricResult(nombre, 1.0, True, "N/A: caso sin componentes/tecnologias esperados (categoria ambigua/limite).")

    texto = _texto_para_recall(case, payload)
    encontrados = [t for t in terminos if t in texto]
    recall = len(encontrados) / len(terminos)
    # Al menos la mitad de los terminos esperados deben aparecer - igual de
    # generoso que el resto de metricas en esta primera pasada (ver leccion,
    # seccion 4: "tolerancias generosas en la primera pasada").
    ok = recall >= 0.5
    return MetricResult(nombre, round(recall, 2), ok, f"encontrados={encontrados} de {terminos}")


METRICAS_DETERMINISTAS = [
    arithmetic_consistency_metric,
    range_bounds_metric,
    uncertainty_acknowledged_metric,
    content_recall_metric,
]


def _sin_estimacion(case: GoldenCase, payload: dict) -> MetricResult | None:
    """Desde v4 se puede contestar sin cifras. Es correcto preguntar cuando no se sabe que construir o el
    encargo se contradice (categorias 4-5); en un encargo claro es un fallo. Criterio del usuario (D-080)."""
    estructura = _estructura(case, payload)
    if estructura is None or "estimate_changed" not in estructura or "total_hours" in estructura:
        return None
    ok = case.expect_uncertainty and "?" in estructura["answer"]
    return MetricResult("EstimacionPresente", 1.0 if ok else 0.0, ok, f"sin cifras; responde: {estructura['answer']}")


def run_all_metrics(case: GoldenCase, payload: dict) -> list[MetricResult]:
    if (sin_cifras := _sin_estimacion(case, payload)) is not None:
        return [sin_cifras]
    return [metrica(case, payload) for metrica in METRICAS_DETERMINISTAS]
