"""Carga y valida el golden dataset propio (evals/golden_dataset.json).

QUE PROBLEMA RESUELVE
El enunciado del ejercicio de la Sesion 6 ("Stress test del CAG") asume la
infraestructura de evals del profesor (evals/golden_dataset.json de 16
casos, patron MetricResult) - nunca existio en este proyecto (ver
DECISIONS.md D-055). `GoldenCase` es el equivalente propio, adaptado a que
ESTE proyecto no tiene un unico schema de salida (a diferencia del
`EstimationResult` del profesor): cada caso declara explicitamente que
"modo" de superficie ejercita (texto libre, un output_format estructurado,
o un tier), y el runner de tests (tests/test_golden_dataset.py) decide a
que endpoint y con que parametros llamar a partir de ese campo.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Categoria = Literal[
    "small_bounded",  # Categoria 1: proyecto pequeno bien acotado
    "medium_components",  # Categoria 2: proyecto medio con varios componentes
    "large_external_deps",  # Categoria 3: proyecto grande con dependencias externas
    "ambiguous",  # Categoria 4: caso ambiguo
    "edge_contradiction",  # Categoria 5: caso limite con contradicciones
]

# Que endpoint + parametros ejercita cada caso. Ver tests/test_golden_dataset.py
# para el mapeo exacto modo -> llamada HTTP real.
Modo = Literal[
    "free_text",  # /estimate, validar_formato=False (texto libre, sin tier)
    "phases_table",  # /estimate, validar_formato=True, output_format=phases_table
    "line_items",  # /estimate, validar_formato=True, output_format=line_items
    "tier_developer",  # /estimate-tiered, tier=developer
    "tier_pm",  # /estimate-tiered, tier=pm
    "tier_executive",  # /estimate-tiered, tier=executive
]


class GoldenCase(BaseModel):
    """Un caso del golden dataset, con su metadata de criterios de exito.

    Mismo espiritu que el golden_dataset.json del profesor (16 casos,
    5 categorias, metadata de rango esperado + componentes + riesgos), pero
    con un campo nuevo (`mode`) que no tiene equivalente alli: el profesor
    solo tiene un schema de salida, asi que todos sus casos se evaluan igual.
    Aqui cada caso declara que superficie del sistema (texto libre /
    structured_output / tier) ejercita.
    """

    id: str
    category: Categoria
    mode: Modo
    transcript: str = Field(..., min_length=20)
    project_type: str

    # Metadata de criterios de exito (vacia/None en categorias 4-5, donde no
    # hay una cifra "correcta" - ver expect_uncertainty mas abajo).
    expected_hours_range: tuple[float, float] | None = None
    expected_cost_range: tuple[float, float] | None = None
    expected_duration_weeks_range: tuple[float, float] | None = None
    expected_components: list[str] = Field(default_factory=list)
    expected_technologies: list[str] = Field(default_factory=list)
    # Exactamente dos riesgos clave (mismo formato que el profesor), usados
    # como contexto del juez GEval (evals/llm_judge.py), no en las metricas
    # deterministas: el texto exacto de un riesgo nunca es un buen criterio
    # determinista (ver la leccion, Anti-patron 1 - "no testes salidas
    # especificas del modelo").
    expected_risks: list[str] = Field(default_factory=list, max_length=2, min_length=0)

    # Categorias 4-5: no hay cifra correcta que esperar. En su lugar, se
    # espera que el propio sistema reconozca la incertidumbre (ver
    # evals/metrics.py::UncertaintyAcknowledgedMetric).
    expect_uncertainty: bool = False

    notes: str = ""


def load_dataset(path: Path | None = None) -> list[GoldenCase]:
    ruta = path or (Path(__file__).parent / "golden_dataset.json")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return [GoldenCase.model_validate(caso) for caso in datos]


def casos_por_categoria(casos: list[GoldenCase]) -> dict[str, int]:
    conteo: dict[str, int] = {}
    for caso in casos:
        conteo[caso.category] = conteo.get(caso.category, 0) + 1
    return conteo
