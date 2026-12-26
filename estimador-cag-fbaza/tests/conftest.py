"""Hooks de pytest compartidos por toda la suite.

Por ahora, un unico proposito: acumular y persistir el reporte JSON del
golden dataset (Fase 0, D-055/D-056/D-057) — equivalente al `--output` del
CLI del profesor (evals/run.py), pero generado desde dentro de pytest en vez
de un runner aparte (ver tests/test_golden_dataset.py para el razonamiento
de por que pytest y no un CLI bespoke).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

os.environ["RATE_LIMIT_PER_MINUTE"] = "0"  # la suite hace muchas peticiones seguidas

_REPORTS_DIR = Path(__file__).parent.parent / "evals" / "reports"


def pytest_configure(config: pytest.Config) -> None:
    # Buzon compartido donde test_golden_dataset.py va dejando una fila por
    # caso resuelto (ver su fixture `informe_evals`). Vive en `config` (no en
    # una variable de modulo) porque es el objeto que persiste durante toda
    # la sesion de pytest y al que cualquier test puede llegar via
    # `request.session.config`.
    config._evals_report_rows = []  # type: ignore[attr-defined]


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    filas = getattr(session.config, "_evals_report_rows", [])
    if not filas:
        return  # no se corrio ningun test del golden dataset en esta sesion

    reporte = construir_informe(filas)
    ruta = _REPORTS_DIR / f"golden_dataset_{'_'.join(reporte['prompt_versions'])}.json"  # uno por version
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nReporte del golden dataset escrito en {ruta}")


def construir_informe(filas: list[dict]) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "prompt_versions": sorted({f["prompt_version"] for f in filas}),
        "cases_total": len(filas),
        "cases_passing": sum(1 for f in filas if f["passed"]),
        "rows": filas,
    }
