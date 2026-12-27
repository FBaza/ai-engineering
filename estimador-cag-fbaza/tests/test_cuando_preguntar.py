"""Preguntar en vez de dar una cifra solo es un acierto si el encargo no esta claro (D-080). Sin coste."""

import pytest

from evals.dataset import load_dataset
from evals.metrics import run_all_metrics

CASOS = {c.id: c for c in load_dataset()}
PREGUNTA = {"answer": "No se que hay que construir. Que paginas necesitas?", "estimate_changed": False}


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
