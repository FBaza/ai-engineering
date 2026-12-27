"""La misma regla de duracion en todas las respuestas de v4 (D-075, D-076). Las vistas, en test_vistas.py."""

import re

import pytest

from app.prompts.loader import render_estimation_prompt, render_tier_prompt
from app.schemas.estimation import EstimationRequest
from app.schemas.tier import TieredEstimationRequest
from evals.duracion import cumple_la_regla

def _instrucciones(version: str) -> dict[str, str]:
    libre = EstimationRequest(description="Una web de citas para una clinica", project_type="web_saas", detail_level="medium", output_format="narrative")
    perfil = TieredEstimationRequest(description="Una web de citas", project_type="web_saas")
    return {"libre": render_estimation_prompt(libre, version=version)[0]} | {
        t: render_tier_prompt(t, perfil, version=version)[0] for t in ("developer", "pm", "executive")
    }


def test_v4_da_la_regla_una_sola_vez_y_las_anteriores_no_cambian() -> None:
    assert {k: t.count("(personas x 35)") for k, t in _instrucciones("v4").items()} == {"libre": 1, "developer": 1, "pm": 1, "executive": 1}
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
