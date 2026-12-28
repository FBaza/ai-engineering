"""El programa de las rafagas, con un modelo simulado: sin coste."""

import asyncio
import csv
import sys
from pathlib import Path

import pytest

from app.config import get_settings
from app.services import llm_wrapper


def _ejecutar(monkeypatch: pytest.MonkeyPatch, salida: Path, *opciones: str) -> list[dict]:
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "0")
    from evals.stress import rafagas

    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", llm_wrapper.generar_respuesta_chat)  # se restaura al acabar
    monkeypatch.setattr(sys, "argv", ["rafagas", "--output", str(salida), *opciones])
    get_settings.cache_clear()
    try:
        asyncio.run(rafagas.main())
    finally:
        get_settings.cache_clear()
        with salida.open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
    return filas


def test_una_rafaga_no_pone_a_los_usuarios_en_cola(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    filas = _ejecutar(monkeypatch, tmp_path / "r.csv", "--simulado", "1", "--usuarios", "5")
    assert [f["http_status"] for f in filas] == ["200"] * 5 and {f["llamadas"] for f in filas} == {"2"}
    assert max(float(f["espera_s"]) for f in filas) < 4  # en cola serian 5 s o mas


def test_el_tope_cuenta_las_llamadas_en_curso(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="tope"):
        _ejecutar(monkeypatch, tmp_path / "r.csv", "--simulado", "0.5", "--usuarios", "5,5", "--max-cost", "0.02")
    with (tmp_path / "r.csv").open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 5 and any("tope de gasto" in f["error"] for f in filas)
