"""Runner pytest del golden dataset propio (Fase 0, D-055/D-056/D-057).

Tests de INTEGRACION reales (llaman al LLM de verdad vía el endpoint FastAPI
real), mismo patron que tests/test_tier.py y tests/test_structured_output.py.
Parametrizados sobre evals/golden_dataset.json: cada caso se ejecuta contra
el endpoint que le corresponde segun su `mode` (ver evals/dataset.py), y se
le pasan las 4 metricas deterministas de evals/metrics.py.

Dos marcadores nuevos (registrados en pyproject.toml, D-056):
- `eval`: cualquier test que recorra el golden dataset. Implica `integration`
  (hace llamadas reales al LLM) - mismo marcador que el gap 🔴 de CI pendiente
  (ver DECISIONS.md D-056, BACKLOG.md): cuando se aborde ese gap, los tests
  de integracion YA EXISTENTES (test_tier.py, test_sessions.py...) reusan
  esta misma convencion en vez de inventar otra.
- `llm_judge`: el juez GEval/Haiku (Familia 3, evals/llm_judge.py). Opcional
  y NO bloqueante para la suite normal: el test que lo usa NO lleva
  tambien `eval` (a proposito), asi que `pytest -m eval` no lo incluye.
  Correr el juez exige pedirlo aparte: `pytest -m llm_judge`.

Reporte JSON persistido (equivalente al `--output` del CLI del profesor,
D-056): ver tests/conftest.py, fixture `informe_evals` + hook
`pytest_sessionfinish`.
"""

from __future__ import annotations

import json
import os

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.prompts.loader import DEFAULT_PROMPT_VERSION
from evals.dataset import GoldenCase, load_dataset
from evals.llm_judge import evaluar_scope_coherence
from evals.metrics import MetricResult, run_all_metrics

pytestmark = pytest.mark.asyncio

CASOS = load_dataset()
VERSION = os.environ.get("GOLDEN_PROMPT_VERSION", DEFAULT_PROMPT_VERSION)

# Casos que fallan de forma reproducible por una limitacion REAL del sistema
# bajo prueba (no un defecto del framework de evals ni del propio caso - ver
# DECISIONS.md D-057 para el analisis completo de cada uno). Se marcan
# `xfail(strict=False)`, no se excluyen ni se "arregla" el caso para forzar
# el verde: ocultar el hallazgo seria precisamente el Anti-patron que la
# leccion de testing advierte evitar ("ajusto el test" en vez de medir una
# propiedad real). `strict=False` para que, si el sistema mejora y el caso
# empieza a pasar, se reporte como XPASS (una buena noticia) en vez de
# romper la suite.
CASOS_XFAIL: dict[str, str] = {
    "case-12-data-pipeline-line-items": (
        "Hallazgo real (D-057, verificado con una llamada real el 2026-12-24): el Actor (Haiku) infraestima "
        "sistematicamente este tipo de proyecto - devolvio 184h cuando el rango esperado es 400-1100h para un "
        "pipeline real-time Kafka+Spark+Delta Lake+Snowflake. No es un bug del framework de evals ni un caso mal "
        "calibrado: es la senal que la Fase 0 esta precisamente para capturar. Ver BACKLOG.md."
    ),
}


def _parametros_casos() -> list:
    parametros = []
    for caso in CASOS:
        marcas = []
        if caso.id in CASOS_XFAIL:
            marcas.append(pytest.mark.xfail(reason=CASOS_XFAIL[caso.id], strict=False))
        parametros.append(pytest.param(caso, id=caso.id, marks=marcas))
    return parametros


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def _resolver_caso(case: GoldenCase) -> dict:
    """Llama al endpoint que corresponde a `case.mode` y devuelve el payload
    JSON de la respuesta, tal cual lo recibiria un cliente real."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        if case.mode == "free_text":
            respuesta = await cliente.post(
                f"/api/v1/sessions/{session_id}/estimate",
                params={"prompt_version": VERSION},
                data={
                    "transcript": case.transcript,
                    "project_type": case.project_type,
                    "detail_level": "medium",
                    "output_format": "narrative",
                },
            )
        elif case.mode in ("phases_table", "line_items"):
            respuesta = await cliente.post(
                f"/api/v1/sessions/{session_id}/estimate",
                params={"prompt_version": VERSION},
                data={
                    "transcript": case.transcript,
                    "project_type": case.project_type,
                    "detail_level": "medium",
                    "output_format": case.mode,
                    "validar_formato": "true",
                },
            )
        elif case.mode.startswith("tier_"):
            tier = case.mode.removeprefix("tier_")
            respuesta = await cliente.post(
                f"/api/v1/sessions/{session_id}/estimate-tiered",
                params={"prompt_version": VERSION},
                data={"transcript": case.transcript, "project_type": case.project_type, "tier": tier},
            )
        else:
            raise ValueError(f"Modo desconocido: {case.mode}")

    respuesta.raise_for_status()
    return respuesta.json()


@pytest.fixture(scope="session")
def informe_evals(request) -> list[dict]:
    """Acumula una fila por caso (ver tests/conftest.py, pytest_sessionfinish
    la vuelca a evals/reports/golden_dataset_report.json al final)."""
    filas: list[dict] = request.session.config._evals_report_rows  # type: ignore[attr-defined]
    return filas


@pytest.mark.eval
@pytest.mark.integration
@pytest.mark.parametrize("case", _parametros_casos())
async def test_golden_case_metricas_deterministas(case: GoldenCase, informe_evals: list[dict]) -> None:
    payload = await _resolver_caso(case)
    try:
        resultados = run_all_metrics(case, payload)
    except KeyError as exc:  # sin estimacion no hay cifras: es un fallo del caso y tiene que constar en el informe
        resultados = [MetricResult("EstimacionPresente", 0.0, False, f"la respuesta no trae {exc}: {payload.get('structured_output')}")]

    fila = {
        "id": case.id,
        "category": case.category,
        "mode": case.mode,
        "prompt_version": VERSION,
        "passed": all(r.passed for r in resultados),
        "metrics": [r.__dict__ for r in resultados],
    }
    informe_evals.append(fila)

    fallidas = [r for r in resultados if not r.passed]
    assert not fallidas, "\n".join(f"{r.name}: FAIL - {r.details}" for r in fallidas)


@pytest.mark.llm_judge
@pytest.mark.integration
@pytest.mark.parametrize("case", CASOS, ids=[c.id for c in CASOS])
async def test_golden_case_juez_scope_coherence(case: GoldenCase) -> None:
    """Familia 3 (D-056): deliberadamente SIN @pytest.mark.eval, para que
    `pytest -m eval` no la incluya (ver docstring del modulo) - opcional y
    no bloqueante, se ejecuta aparte con `pytest -m llm_judge`."""
    payload = await _resolver_caso(case)
    texto_salida = json.dumps(payload.get("structured_output")) if payload.get("structured_output") else payload.get("text", "")
    evaluar_scope_coherence(case, texto_salida)
