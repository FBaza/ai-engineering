"""Tres metricas nuevas del stress test (Sesion 6, Bloque 4, D-059).

Modulo PARALELO a `evals/metrics.py` (no dentro de el): estas metricas
evaluan el shape de `TurnObservation` (Bloque 1, app/schemas/estimation.py)
y de un snapshot de memoria de sesion (Bloque 2), dependencias distintas de
`EstimationResult`/`GoldenCase` que usa el golden dataset de la Fase 0 -
mezclarlas habria acoplado dos conjuntos de tests con ciclos de vida
distintos (este modulo cambia con el stress test, no con el golden dataset).

Mismo patron `MetricResult` (name, score, passed, details) que
`evals/metrics.py`. Determinismo > sofisticacion (pedido explicito del
enunciado): nada de embeddings ni LLM-as-judge, match exacto
(case-insensitive) sobre texto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class MetricResult:
    name: str
    score: float
    passed: bool
    details: str


def _campo(observacion: Any, nombre: str) -> Any:
    """Lee `nombre` de `observacion`, sea un dict o un objeto con atributos
    (p. ej. TurnObservation) - evita duplicar la metrica por cada shape."""
    if isinstance(observacion, dict):
        return observacion.get(nombre)
    return getattr(observacion, nombre, None)


class LatencyBudgetMetric:
    """1.0 si `latency_ms` <= `budget_ms`; 0.0 si no, o si falta el dato."""

    def __init__(self, budget_ms: int) -> None:
        self.budget_ms = budget_ms

    def evaluate(self, observation: Any) -> MetricResult:
        latencia = _campo(observation, "latency_ms")
        if latencia is None:
            return MetricResult("latency_budget", 0.0, False, f"Sin latency_ms en la observacion (budget_ms={self.budget_ms})")
        cumple = latencia <= self.budget_ms
        return MetricResult(
            "latency_budget",
            1.0 if cumple else 0.0,
            cumple,
            f"latency_ms={latencia:.0f} {'<=' if cumple else '>'} budget_ms={self.budget_ms}",
        )


class CostBudgetMetric:
    """1.0 si `cost_usd` <= `budget_usd`; 0.0 si no, o si falta el dato."""

    def __init__(self, budget_usd: float) -> None:
        self.budget_usd = budget_usd

    def evaluate(self, observation: Any) -> MetricResult:
        coste = _campo(observation, "cost_usd")
        if coste is None:
            return MetricResult("cost_budget", 0.0, False, f"Sin cost_usd en la observacion (budget_usd={self.budget_usd})")
        cumple = coste <= self.budget_usd
        return MetricResult(
            "cost_budget",
            1.0 if cumple else 0.0,
            cumple,
            f"cost_usd={coste:.6f} {'<=' if cumple else '>'} budget_usd={self.budget_usd}",
        )


class MemoryDriftMetric:
    """1.0 si `fact` aparece (case-insensitive) en alguno de los `where` de un
    snapshot de memoria de sesion; 0.0 si no.

    `where` por defecto es `["summary", "anchors", "metadata"]` - el trio
    literal del enunciado. EN ESTE PROYECTO (D-059) solo "metadata" puede
    tener contenido real: no hay resumen acumulativo ni anclas (D-046). Las
    claves "summary"/"anchors" del snapshot vienen siempre vacias desde el
    runner, nunca lanzan error aqui - se mantienen en `where` por defecto
    para que esta metrica sea reusable tal cual si en el futuro se
    implementan, en vez de hardcodear "metadata" como unica opcion posible.
    """

    def __init__(self, fact: str, where: list[str] | None = None) -> None:
        self.fact = fact.lower()
        self.where = where or ["summary", "anchors", "metadata"]

    def evaluate(self, session_snapshot: dict) -> MetricResult:
        encontrado_en = [lugar for lugar in self.where if self.fact in str(session_snapshot.get(lugar, "")).lower()]
        encontrado = bool(encontrado_en)
        detalle = (
            f"'{self.fact}' encontrado en {encontrado_en}"
            if encontrado
            else f"'{self.fact}' NO encontrado en ninguno de {self.where}"
        )
        return MetricResult("memory_drift", 1.0 if encontrado else 0.0, encontrado, detalle)
