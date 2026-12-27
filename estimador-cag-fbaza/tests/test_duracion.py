"""La misma regla de duracion en todas las respuestas de v4 (D-075, D-076)."""

import json
import re

import pytest

from app.prompts.loader import render_estimation_prompt, render_tier_prompt
from app.schemas.estimation import EstimationRequest
from app.schemas.tier import Tier, TieredEstimationRequest
from app.services import llm_service, llm_wrapper
from app.sessions import crear_sesion
from evals.duracion import cumple_la_regla

PM = {
    "answer": "Cabe.",
    "phases": [{"name": "Diseno", "hours": 70, "risk_level": "low"}, {"name": "Desarrollo", "hours": 222, "risk_level": "high"}],
    "milestones": [{"name": "Diseno aprobado", "after_phase": 1}, {"name": "Entrega", "after_phase": 2}],
    "roles": ["Backend"],
    "blockers": [],
}
EXECUTIVE = {
    "answer": "Cabe.", "headline_cost_range": {"min_eur": 15000, "max_eur": 18000}, "total_hours": 292,
    "confidence_level": "medium", "top_three_risks": [], "go_no_go_recommendation": "Adelante",
}


def _pedir(monkeypatch: pytest.MonkeyPatch, tier: Tier, respuestas: list[dict], equipo: int | None) -> dict:
    pendientes = list(respuestas)

    def llm(mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        es_memoria = "Mantienes la memoria" in mensajes[0]["content"]
        return {
            "estimation": json.dumps({"assumed_team_size": equipo} if es_memoria else pendientes.pop(0)), "model": "m", "provider": "p",
            "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.0, "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
        }

    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", llm)
    peticion = TieredEstimationRequest(description="Una web de citas", project_type="web_saas")
    return llm_service.generate_tiered_estimation(crear_sesion(tier=tier), peticion, prompt_version="v4")["structured_output"]


@pytest.mark.parametrize(("equipo", "esperado"), [(None, (5, 5)), (2, (5, 5)), (1, (9, 10)), (4, (3, 3))])
def test_las_mismas_horas_dan_las_mismas_semanas_en_las_dos_vistas(monkeypatch: pytest.MonkeyPatch, equipo: int | None, esperado: tuple) -> None:
    pm = _pedir(monkeypatch, Tier.PM, [PM], equipo)
    direccion = _pedir(monkeypatch, Tier.EXECUTIVE, [EXECUTIVE], equipo)
    assert tuple(pm["duration_weeks_range"]) == esperado
    assert tuple(direccion["headline_duration_range"].values()) == esperado
    assert pm["team_composition"]["size"] == (equipo or 2)
    for datos in (pm, direccion):
        assert ("supuesto" in datos["duration_basis"]) == (equipo is None)


def test_fases_e_hitos_cuadran_con_la_duracion(monkeypatch: pytest.MonkeyPatch) -> None:
    pm = _pedir(monkeypatch, Tier.PM, [PM], 2)
    assert [f["weeks"] for f in pm["phases"]] == [1.0, 3.2]
    assert [h["week"] for h in pm["milestones"]] == [1.0, 4.2]


def test_un_hito_en_una_fase_que_no_existe_se_reintenta(monkeypatch: pytest.MonkeyPatch) -> None:
    malo = PM | {"milestones": [{"name": "Entrega", "after_phase": 9}]}
    assert len(_pedir(monkeypatch, Tier.PM, [malo, PM], 2)["milestones"]) == 2


def _instrucciones(version: str) -> dict[str, str]:
    libre = EstimationRequest(description="Una web de citas para una clinica", project_type="web_saas", detail_level="medium", output_format="narrative")
    perfil = TieredEstimationRequest(description="Una web de citas", project_type="web_saas")
    return {"libre": render_estimation_prompt(libre, version=version)[0]} | {
        t: render_tier_prompt(t, perfil, version=version)[0] for t in ("pm", "executive")
    }


def test_v4_da_la_regla_una_sola_vez_y_las_anteriores_no_cambian() -> None:
    assert {k: t.count("(personas x 35)") for k, t in _instrucciones("v4").items()} == {"libre": 1, "pm": 1, "executive": 1}
    assert not [k for k, t in _instrucciones("v3").items() if "(personas x" in t]


def test_los_ejemplos_de_v4_cumplen_la_regla() -> None:
    texto = _instrucciones("v4")["libre"]
    ejemplos = re.findall(r"<estimation>(.*?)</estimation>", texto, re.DOTALL)
    assert [cumple_la_regla(e, p) for e, p in zip(ejemplos, (1, 2, 2), strict=True)] == [True, True, True]


@pytest.mark.parametrize(
    ("texto", "personas", "esperado"),
    [
        ("**Total estimado: 292 horas**\n**Duración estimada: 5 semanas**", None, True),
        ("**Total estimado: 292 horas**\n**Duración estimada: 15-18 semanas**", None, False),
        ("Total: 1.120 horas (61.600 EUR)\nDuración: 16 a 18 semanas", 2, True),
        ("Diseño: 2 semanas\nTotal: 292 horas", None, None),
        ("Necesito saber más.", None, None),
    ],
)
def test_comprobar_la_regla_en_texto_libre(texto: str, personas: int | None, esperado: bool | None) -> None:
    assert cumple_la_regla(texto, personas) is esperado
