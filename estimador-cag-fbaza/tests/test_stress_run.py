"""El programa del stress test, entero y con un modelo simulado: sin coste."""

import asyncio
import csv
import json
import re
import sys
from pathlib import Path

import pytest

from app.services import llm_wrapper
from evals.stress import run


class LLMSimulado:
    """En la pantalla, crea la estimacion y luego anade 10 h por mensaje, salvo donde `horas_de_mas` diga otra cosa."""

    def __init__(self, horas_de_mas: dict[int, float] | None = None) -> None:
        self.horas_de_mas = {2: 0, 3: 0, 8: 0} | (horas_de_mas or {})
        self.turno = 0

    def __call__(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        memoria = mensajes[0]["role"] != "system"
        if memoria:
            texto = "{}"
        elif response_format is None:
            texto = "Unas 100 horas."
        else:
            self.turno += 1
            horas = self.horas_de_mas.get(self.turno, 10)
            if "<current_estimate>" not in mensajes[0]["content"]:
                fases = [{"name": n, "hours": 50, "cost_eur": 2750, "confidence_pct": 80} for n in ("A", "B")]
                texto = json.dumps({"answer": "Hecho", "estimate": {"phases": fases, "total_hours": 1, "total_cost_eur": 1, "assumptions": []}})
            elif horas < 0:
                texto = json.dumps({"answer": "Hecho", "changed": [{"id": 1, "hours_before": 50, "hours_after": 50 + horas, "reason": "r"}]})
            else:
                texto = json.dumps({"answer": "Hecho", "added": [{"name": f"T{self.turno}", "hours": horas, "reason": "r"}] if horas else []})
        return {
            "estimation": texto, "model": "m", "provider": "p", "tokens_in": 10, "tokens_out": 5, "cost_usd": 0.0001 if memoria else 0.001,
            "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
        }


def _ejecutar(monkeypatch: pytest.MonkeyPatch, salida: Path, llm: LLMSimulado, *opciones: str) -> list[dict]:
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", llm)
    monkeypatch.setattr(sys, "argv", ["run", "--output", str(salida), "--repeats", "1", "--attachment-sizes", "0", *opciones])
    asyncio.run(run.main())
    with salida.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_texto_libre_adjuntos_y_pantalla_en_una_ejecucion(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    filas = _ejecutar(monkeypatch, tmp_path / "r.csv", LLMSimulado(), "--scenarios", "growing", "--prompt-version", "v4", "--screen", "1")
    assert [sum(f["scenario_id"] == e for f in filas) for e in ("growing", "attachment_probe", "contradiction_pantalla")] == [20, 1, 20]
    assert {(f["http_status"], f["prompt_version"]) for f in filas} == {("200", "v4")}
    pantalla = [f for f in filas if f["scenario_id"] == "contradiction_pantalla"]
    assert {f["consistency_passed"] for f in pantalla} == {"True"}
    assert [float(f["estimate_total_hours"]) for f in pantalla[:4]] == [100, 100, 100, 110]
    assert not any(f["estimate_total_hours"] for f in filas if f not in pantalla)
    # Cada turno son dos llamadas, y la de memoria se distingue tambien en el formato de la pantalla.
    for f in (filas[0], pantalla[0]):
        assert f["llm_calls"] == "2" and float(f["total_cost_usd"]) == pytest.approx(0.0011) and f["memory_tokens_out"] == "5"


@pytest.mark.parametrize(("turno", "horas", "motivo"), [(3, 20, "no cambia el alcance"), (8, -20, "no cambia el alcance"), (5, -20, "bajan")])
def test_una_incoherencia_en_la_pantalla_se_anota(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, turno: int, horas: float, motivo: str) -> None:
    filas = _ejecutar(monkeypatch, tmp_path / "r.csv", LLMSimulado({turno: horas}), "--scenarios", "", "--prompt-version", "v4", "--screen", "1")
    malas = [f for f in filas if f["consistency_passed"] == "False"]
    assert [int(f["turn_index"]) for f in malas] == [turno] and motivo in malas[0]["consistency_details"]


def test_no_sobrescribe_una_medicion_anterior(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    anterior = tmp_path / "r.csv"
    anterior.write_text("datos ya pagados", encoding="utf-8")
    with pytest.raises(SystemExit):
        _ejecutar(monkeypatch, anterior, LLMSimulado())
    assert anterior.read_text(encoding="utf-8") == "datos ya pagados"


def test_sin_output_crea_un_csv_nuevo_con_la_fecha(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """La orden del enunciado, `python -m evals.stress.run --http URL`, no indica --output."""
    monkeypatch.setattr(run, "_CARPETA_RESULTADOS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run", "--http", "http://localhost:8000"])
    salida = Path(run._parse_args().output)
    assert salida.parent == tmp_path and re.fullmatch(r"results_\d{8}_\d{6}\.csv", salida.name)


def test_el_tope_de_gasto_para_y_conserva_las_filas(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    salida = tmp_path / "r.csv"
    with pytest.raises(run.TopeDeGastoAlcanzado):
        _ejecutar(monkeypatch, salida, LLMSimulado(), "--scenarios", "growing", "--max-cost", "0.005")
    with salida.open(encoding="utf-8") as f:
        assert 0 < len(list(csv.DictReader(f))) < 20
