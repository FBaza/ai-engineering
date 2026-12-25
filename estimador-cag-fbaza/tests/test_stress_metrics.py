"""Tests unitarios de las 3 metricas nuevas del stress test (Sesion 6, Bloque 4, D-059).

Deterministas, sin llamar a ningun LLM: por eso NO llevan @pytest.mark.integration
(mismo criterio que tests/test_sessions_heuristica.py). Una metrica que pasa, una
que falla, una con datos limite - por metrica, como pide el Paso 4 del enunciado.
"""

from __future__ import annotations

import pytest

from evals.stress.metrics import CostBudgetMetric, LatencyBudgetMetric, MemoryDriftMetric, contiene_hecho, evaluar_hechos
from evals.stress.scenarios import SCENARIOS


class TestLatencyBudgetMetric:
    def test_pasa_cuando_la_latencia_esta_dentro_del_presupuesto(self) -> None:
        metrica = LatencyBudgetMetric(budget_ms=4000)
        resultado = metrica.evaluate({"latency_ms": 1500.0})
        assert resultado.passed is True
        assert resultado.score == 1.0

    def test_falla_cuando_la_latencia_supera_el_presupuesto(self) -> None:
        metrica = LatencyBudgetMetric(budget_ms=4000)
        resultado = metrica.evaluate({"latency_ms": 9000.0})
        assert resultado.passed is False
        assert resultado.score == 0.0

    def test_caso_limite_exactamente_en_el_presupuesto_pasa(self) -> None:
        metrica = LatencyBudgetMetric(budget_ms=4000)
        resultado = metrica.evaluate({"latency_ms": 4000.0})
        assert resultado.passed is True

    def test_sin_dato_de_latencia_falla_sin_lanzar_excepcion(self) -> None:
        metrica = LatencyBudgetMetric(budget_ms=4000)
        resultado = metrica.evaluate({"latency_ms": None})
        assert resultado.passed is False
        assert "Sin latency_ms" in resultado.details

    def test_acepta_un_objeto_con_atributos_ademas_de_un_dict(self) -> None:
        class Observacion:
            latency_ms = 1000.0

        metrica = LatencyBudgetMetric(budget_ms=4000)
        resultado = metrica.evaluate(Observacion())
        assert resultado.passed is True


class TestCostBudgetMetric:
    def test_pasa_cuando_el_coste_esta_dentro_del_presupuesto(self) -> None:
        metrica = CostBudgetMetric(budget_usd=0.05)
        resultado = metrica.evaluate({"cost_usd": 0.01})
        assert resultado.passed is True

    def test_falla_cuando_el_coste_supera_el_presupuesto(self) -> None:
        metrica = CostBudgetMetric(budget_usd=0.01)
        resultado = metrica.evaluate({"cost_usd": 0.05})
        assert resultado.passed is False

    def test_caso_limite_exactamente_en_el_presupuesto_pasa(self) -> None:
        metrica = CostBudgetMetric(budget_usd=0.02)
        resultado = metrica.evaluate({"cost_usd": 0.02})
        assert resultado.passed is True

    def test_sin_dato_de_coste_falla_sin_lanzar_excepcion(self) -> None:
        metrica = CostBudgetMetric(budget_usd=0.02)
        resultado = metrica.evaluate({"cost_usd": None})
        assert resultado.passed is False
        assert "Sin cost_usd" in resultado.details


class TestMemoryDriftMetric:
    def test_pasa_cuando_el_hecho_aparece_en_metadata(self) -> None:
        metrica = MemoryDriftMetric(fact="aurora")
        resultado = metrica.evaluate({"summary": "", "anchors": "", "metadata": '{"project_name": "Aurora"}'})
        assert resultado.passed is True
        assert "metadata" in resultado.details

    def test_falla_cuando_el_hecho_no_aparece_en_ningun_lugar(self) -> None:
        metrica = MemoryDriftMetric(fact="aurora")
        resultado = metrica.evaluate({"summary": "", "anchors": "", "metadata": '{"project_name": "Nimbus"}'})
        assert resultado.passed is False

    def test_busqueda_case_insensitive(self) -> None:
        metrica = MemoryDriftMetric(fact="FLUTTER")
        resultado = metrica.evaluate({"summary": "", "anchors": "", "metadata": '{"mentioned_technologies": ["flutter"]}'})
        assert resultado.passed is True

    def test_caso_limite_where_restringido_solo_a_metadata_en_este_proyecto(self) -> None:
        """D-059: summary/anchors siempre vacios en esta arquitectura (D-046) -
        el hecho solo puede encontrarse en 'metadata', nunca en los otros dos."""
        metrica = MemoryDriftMetric(fact="aurora", where=["summary", "anchors", "metadata"])
        resultado = metrica.evaluate({"summary": "", "anchors": "", "metadata": '{"project_name": "Aurora"}'})
        assert resultado.passed is True
        assert resultado.details == "'aurora' encontrado en ['metadata']"


@pytest.mark.parametrize(
    ("hecho", "texto", "esperado"),
    [
        ("30000", "Presupuesto acordado: 30.000 EUR", True),
        ("30000", "presupuesto de 30,000 euros", True),
        ("30000", "unos 30k", True),
        ("30000", "30 mil euros", True),
        ("30000", "130.000 EUR", False),
        ("30000", "30.0001", False),
        ("react", "React, Node.js", True),
        ("react", "mantenimiento reactivo", False),
    ],
)
def test_contiene_hecho(hecho: str, texto: str, esperado: bool) -> None:
    assert contiene_hecho(hecho, texto) is esperado


def _checks(escenario_id: str) -> list:
    return next(e.fact_checks for e in SCENARIOS if e.id == escenario_id)


def test_evaluar_hechos_separa_las_dos_memorias() -> None:
    memorias = {
        "heuristica": {"mentioned_technologies": ["python"], "additional_facts": []},
        "llm_extractor": {"mentioned_technologies": ["React"], "additional_facts": []},
    }
    resultado = evaluar_hechos(_checks("pivot"), 6, memorias)
    assert resultado["heuristica"] == {"flutter:presente": False, "react:ausente": True}
    assert resultado["llm_extractor"] == {"flutter:presente": False, "react:ausente": False}


def test_react_en_un_hecho_historico_no_cuenta_como_tecnologia_vigente() -> None:
    memorias = {"llm_extractor": {"mentioned_technologies": ["Flutter"], "additional_facts": ["Migrado desde React"]}}
    assert evaluar_hechos(_checks("pivot"), 6, memorias)["llm_extractor"] == {"flutter:presente": True, "react:ausente": True}


@pytest.mark.parametrize(
    ("turno", "hechos", "esperado"),
    [
        (3, ["Presupuesto: 30.000 EUR"], {"30000:presente": True}),
        (8, ["Presupuesto: 80.000 EUR (corregido, antes 30.000)"], {"80000:presente": True, "30000:ausente": True}),
        (8, ["Presupuesto: 30.000 EUR"], {"80000:presente": False, "30000:ausente": False}),
    ],
)
def test_presupuesto_corregido(turno: int, hechos: list[str], esperado: dict) -> None:
    memorias = {"llm_extractor": {"additional_facts": hechos}}
    assert evaluar_hechos(_checks("contradiction"), turno, memorias)["llm_extractor"] == esperado
