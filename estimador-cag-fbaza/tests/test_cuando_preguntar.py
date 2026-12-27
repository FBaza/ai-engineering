"""Cuando estimar y cuando preguntar (D-080). Sin coste."""

import pytest

from app.prompts.loader import render_estimation_prompt, render_tier_prompt
from app.schemas.estimation import EstimationRequest
from app.schemas.tier import Tier, TieredEstimationRequest
from evals.dataset import load_dataset
from evals.metrics import run_all_metrics

CASOS = {c.id: c for c in load_dataset()}
PREGUNTA = {"answer": "No se que hay que construir. Que paginas necesitas?", "estimate_changed": False}


@pytest.mark.parametrize("version", ["v3", "v4"])
@pytest.mark.parametrize("perfil", [None, *Tier])
def test_v4_puede_preguntar_en_todas_las_pantallas_y_v3_no_cambia(version: str, perfil: Tier | None) -> None:
    comun = {"description": "Una web como la de la competencia", "project_type": "web_saas"}
    if perfil:
        system, _ = render_tier_prompt(perfil.value, TieredEstimationRequest(**comun), version=version, versiones=None)
    else:
        system, _ = render_estimation_prompt(EstimationRequest(**comun, detail_level="medium", output_format="phases_table"), version=version)
    assert ("<when_to_ask>" in system) == (version == "v4")
    assert ("Nunca respondas pidiendo" in system) == (version == "v3")


@pytest.mark.parametrize(
    ("caso", "salida", "vale"),
    [
        ("case-18-client-no-clarity-phases", PREGUNTA, True),
        ("case-18-client-no-clarity-phases", PREGUNTA | {"answer": "No se puede estimar."}, False),
        ("case-02-booking-widget-phases", PREGUNTA, False),
    ],
    ids=["ambiguo y pregunta", "ambiguo y no pregunta", "claro y pregunta"],
)
def test_preguntar_solo_es_un_acierto_si_el_encargo_no_esta_claro(caso: str, salida: dict, vale: bool) -> None:
    assert all(m.passed for m in run_all_metrics(CASOS[caso], {"structured_output": salida})) is vale
