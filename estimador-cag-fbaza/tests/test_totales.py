"""Los totales de las frases los pone el codigo y coinciden con la tabla (D-078). Sin coste."""

import json

import pytest

from app.estimaciones import Tarea, Version
from app.schemas.estimation import OutputFormat
from app.schemas.tier import Tier
from app.totales import rellenar, valores
from evals.frases import totales_erroneos
from tests.test_vistas import ESTIMACION, Conversacion, _vista


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Conversacion:
    return Conversacion(monkeypatch)


def _version(numero: int, horas: float, equipo: int | None = None) -> Version:
    return Version(number=numero, message="m", tasks=[Tarea(id=1, name="A", hours=horas, cost_eur=horas * 55)], team_size=equipo, assumptions=[])


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Son [HORAS] y [COSTE], en [SEMANAS].", "Son 340 horas y 18.700 \u20ac, en 5-6 semanas."),
        ("Son [HORAS] horas, [COSTE] EUR y [semanas] semanas.", "Son 340 horas, 18.700 \u20ac y 5-6 semanas."),
        ("Baja [CAMBIO_HORAS] ([CAMBIO_COSTE]).", "Baja 12,5 horas (688 \u20ac)."),
        ("Con [PERSONAS] personas.", "Con 2 personas."),
        ("La tarea [3] sigue igual.", "La tarea [3] sigue igual."),
    ],
)
def test_los_marcadores_se_cambian_por_las_cifras_de_la_tabla(texto: str, esperado: str) -> None:
    assert rellenar(texto, valores([_version(1, 352.5), _version(2, 340)], cambia=True)) == esperado


def test_singular_y_sin_cambio() -> None:
    cifras = valores([_version(1, 1)], cambia=False)
    assert (cifras["HORAS"], cifras["SEMANAS"], cifras["CAMBIO_HORAS"]) == ("1 hora", "1 semana", "0 horas")


def test_una_conversacion_entera_no_deja_marcadores_en_ningun_sitio(chat: Conversacion) -> None:
    frase = "Son [HORAS], [COSTE] y [SEMANAS]."
    primera = chat.pedir(OutputFormat.LINE_ITEMS, {"estimate": ESTIMACION, "answer": frase})
    assert primera["answer"] == "Son 292 horas, 16.060 \u20ac y 5 semanas."
    vista = _vista(Tier.EXECUTIVE) | {"top_three_risks": ["Pasar de [COSTE]"], "go_no_go_recommendation": "Adelante con [HORAS]"}
    cambio = {
        "added": [{"name": "Pago", "hours": 40, "confidence_pct": 80, "reason": "Pides pago: sube [CAMBIO_HORAS]"}],
        "assumptions": ["Caben en [SEMANAS]"], "view": vista, "answer": "Sube [CAMBIO_HORAS], hasta [HORAS].",
    }
    direccion = chat.pedir(Tier.EXECUTIVE, cambio)
    assert direccion["answer"] == "Sube 40 horas, hasta 332 horas."
    assert (direccion["top_three_risks"], direccion["go_no_go_recommendation"]) == (["Pasar de 18.260 \u20ac"], "Adelante con 332 horas")
    normal = chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Ha subido 40 horas."})
    assert normal["assumptions"][0] == "Caben en 5-6 semanas"
    guardado = json.dumps([primera, direccion, normal, *chat.sesion.history.to_messages_list(), *(v.model_dump() for v in chat.sesion.versiones)])
    assert "[HORAS" not in guardado and "[COSTE" not in guardado and "[SEMANAS" not in guardado and "[CAMBIO" not in guardado
    assert "Adelante con 332 horas" in guardado


def test_las_semanas_de_la_frase_cuentan_con_el_equipo_de_ese_mismo_mensaje(chat: Conversacion) -> None:
    chat.pedir(OutputFormat.LINE_ITEMS, {"estimate": ESTIMACION, "answer": "x"}, equipo=1)
    segunda = chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Con 4 personas, [SEMANAS]."}, equipo=4)
    assert segunda["duration_weeks_range"] == [3, 3] and segunda["answer"] == "Con 4 personas, 3 semanas."
    assert "Con 4 personas, 3 semanas." in chat.sesion.history.to_messages_list()[-1]["content"]


def test_un_marcador_que_no_se_puede_rellenar_se_reintenta(chat: Conversacion) -> None:
    sin_proyecto = {"brief": "none", "estimate": None, "answer": "Puedo estimar proyectos."}
    assert "answer" in chat.pedir(OutputFormat.LINE_ITEMS, sin_proyecto | {"answer": "Son [HORAS]."}, sin_proyecto)
    primera = {"estimate": ESTIMACION, "view": _vista(Tier.EXECUTIVE)}
    chat.pedir(Tier.EXECUTIVE, primera | {"answer": "Sube [CAMBIO_HORAS]."}, primera | {"answer": "Son [HORAS]."})
    chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Son [HORAS_TOTALES]."}, {"answer": "Son [HORAS]."})


# --- La comprobacion de las pruebas de calidad


TABLA = {"total_hours": 340, "total_cost_eur": 18700, "phases": [{"name": "A", "hours": 280, "cost_eur": 15400}, {"name": "B", "hours": 60, "cost_eur": 3300}]}


@pytest.mark.parametrize(
    "frase",
    [
        "Son 340 horas (18.700 EUR).", "De 325 a 340 horas.", "Tu presupuesto de 25.000 euros alcanza y sobran 6.300 euros.", "La tarea A son 280 h.",
        "Si quitas B, bajas a 280 horas.", "Cuesta entre 18.700 y 20.570 \u20ac.", "Quedan 6 semanas.", "La tarea B lleva 60 horas.", "Tienes 25 mil euros.",
    ],
)
def test_una_cifra_que_consta_no_es_un_error(frase: str) -> None:
    assert totales_erroneos(TABLA | {"answer": frase}, [TABLA | {"total_hours": 325}], ["Una web", "Tengo 25.000 euros"]) == []


@pytest.mark.parametrize("frase", ["Son 440 horas.", "Cuesta unos 26.000 EUR.", "Total: 345 h.", "Cuesta 19 mil euros.", "Son 1.200 horas.", "Son 280 h. En total, 360 h."])
@pytest.mark.parametrize("campo", ["answer", "go_no_go_recommendation"])
def test_un_total_que_no_es_el_de_la_tabla_se_detecta(frase: str, campo: str) -> None:
    assert len(totales_erroneos(TABLA | {campo: frase}, [], ["Tengo 35.000 euros"])) == 1
