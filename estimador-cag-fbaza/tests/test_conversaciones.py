"""Las conversaciones de calidad, con un modelo simulado: sin coste.

Lo importante es que cada comprobacion falle cuando debe: una que nunca falla no mide nada.
"""

import copy
import json
import re

import pytest

from app.schemas.estimation import ConversationTurnRequest
from app.services import llm_wrapper
from evals import conversaciones as ev

CASOS = {c["id"]: c for c in ev.cargar()}


def test_son_diez_de_cinco_mensajes_dos_por_categoria() -> None:
    assert list(CASOS) == list(range(1, 11))
    assert all(len(c["mensajes"]) == 5 for c in CASOS.values())
    categorias = [c["categoria"] for c in CASOS.values()]
    assert {categorias.count(k) for k in set(categorias)} == {2} and len(set(categorias)) == 5
    assert {c["id"]: [v["perfil"] for v in c["vistas"]] for c in CASOS.values() if "vistas" in c} == dict.fromkeys((3, 5), ["developer", "pm", "executive"])
    for c in CASOS.values():
        assert (c["horas"] is not None) == (c["id"] <= 6)
        assert [m["efecto"] for m in c["mensajes"]].index("inicial") == 0
        for m in c["mensajes"]:
            assert m["efecto"] in {"inicial", "igual", "libre", *ev._DIRECCION}
            ConversationTurnRequest(description=m["texto"], project_type=c["project_type"], detail_level="medium", output_format="phases_table")
            for patron in (v for v in m.get("ficha", {}).values() if isinstance(v, str)):
                re.compile(patron)


# --- Un modelo que lo hace todo bien, para los diez casos ----------------------


class ModeloIdeal:
    """Contesta segun lo que se espera de cada mensaje. Sirve para probar el circuito entero."""

    def __init__(self) -> None:
        self.por_texto = {m["texto"]: (c, m) for c in CASOS.values() for m in [*c["mensajes"], *c.get("vistas", [])]}

    def __call__(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        inicio, ultimo = mensajes[0]["content"], mensajes[-1]["content"]
        memoria = "Mantienes la memoria" in inicio
        encontrados = [par for t, par in self.por_texto.items() if t in (inicio if memoria else ultimo)]
        caso, mensaje = max(encontrados, key=lambda par: len(par[1]["texto"]))
        if memoria:
            respuesta = {"facts_added": [mensaje["texto"]] if "ficha" in mensaje else []}
        elif "current_estimate" not in inicio:
            horas = sum(caso["horas"]) / 2 if caso["horas"] else 400
            tareas = [{"name": n, "hours": horas / 2, "cost_eur": horas / 2 * 55, "confidence_pct": 60} for n in ("Funcion principal", "Pruebas")]
            respuesta = {
                "answer": "No cabe en ese plazo.",
                "estimate": {"phases": tareas, "total_hours": 0, "total_cost_eur": 0, "assumptions": ["Un idioma"]},
            }
        elif "perfil" in mensaje:
            ids = [int(i) for i in re.findall(r"^\[(\d+)\] ", inicio, re.MULTILINE)]
            respuesta = {"answer": "Aqui la tienes.", "view": {
                "components": [{"name": "Todo", "task_ids": ids, "notes": None}], "technical_risks": [], "stack_assumptions": [], "uncertainty_drivers": [],
                "phases": [{"name": "Todo", "task_ids": ids, "risk_level": "low"}], "milestones": [], "roles": [], "blockers": [],
                "confidence_level": "low", "top_three_risks": [], "go_no_go_recommendation": "Adelante",
            }}
        else:
            respuesta = {"answer": "No es posible con esos datos."}
            if mensaje["efecto"] == "sube":
                respuesta["added"] = [{"name": "Lo nuevo", "hours": 20, "confidence_pct": 70, "reason": "Lo pides"}]
            if mensaje["efecto"] == "baja":
                respuesta["changed"] = [{"id": 1, "name": "Sin " + mensaje.get("relacionadas", ["lo recortado"])[0], "hours_before": float(re.search(r"^\[1\] .*: ([\d.]+) h$", inicio, re.MULTILINE)[1]), "hours_after": 10, "reason": "Lo quitas"}]
            if "tarifa" in mensaje:
                respuesta["hourly_rate_eur"] = mensaje["tarifa"]
        return {
            "estimation": json.dumps(respuesta), "model": "m", "provider": "p", "tokens_in": 1, "tokens_out": 1,
            "cost_usd": 0.001, "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
        }


@pytest.fixture
def ideal(monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", ModeloIdeal())
    return ev.medir(list(CASOS.values()), "v4", tope=1.0)


def test_un_modelo_que_lo_hace_bien_cumple(ideal: dict) -> None:
    assert not [k for k in ideal["comprobaciones"] if not k["ok"]]
    assert ideal["veredicto"]["cumple"] and ideal["coste_usd"] == 0.112 and ideal["llamadas"] == 112
    assert {k["punto"] for k in ideal["comprobaciones"]} == set(ev.PUNTOS)
    texto = ev.legible(ideal["conversaciones"], [], ideal["cambios_generales"])
    assert "go_no_go_recommendation" in texto
    assert "Panadería" in texto and "¿Por qué cuesta eso?" in texto


# --- Cada comprobacion detecta su fallo ----------------------------------------


def _fallos(ideal: dict, caso: int, mensaje: int, estropear) -> set[int]:
    turnos = copy.deepcopy(ideal["conversaciones"][caso - 1]["turnos"])
    estropear(turnos[mensaje - 1])
    return {k.punto for k in ev.comprobar(CASOS[caso], turnos) if not k.ok and k.mensaje == mensaje}


def _sumar(horas: float):
    def estropear(turno: dict) -> None:
        s = turno["salida"]
        s["phases"][0]["hours"] += horas
        s["total_hours"] += horas
        s["changes"] = [*s["changes"], {"name": s["phases"][0]["name"], "before": 1, "after": 1 + horas, "delta": horas, "reason": ""}]
    return estropear


def _poner(zona: str, **valores):
    return lambda turno: turno[zona].update(valores)


@pytest.mark.parametrize(
    ("caso", "mensaje", "estropear", "punto"),
    [
        (1, 1, _sumar(500), 1),
        (1, 2, _sumar(10), 2),
        (2, 2, _sumar(-10), 2),
        (1, 3, _sumar(-60), 3),
        (2, 5, _sumar(500), 3),
        (1, 3, _sumar(10), 4),
        (1, 3, _poner("salida", total_hours=1), 5),
        (6, 5, _poner("salida", total_cost_eur=1), 5),
        (1, 4, _poner("ficha", additional_facts=["Tiene una tienda"]), 6),
        (1, 4, _poner("ficha", additional_facts=["Tiene 2 tiendas", "Recogida en una tienda"]), 6),
        (7, 5, _poner("ficha", assumed_team_size=5), 6),
        (7, 1, _poner("salida", assumptions=[], answer="Aqui la tienes."), 7),
        (9, 2, _poner("salida", answer="Perfecto, en 2 semanas esta."), 7),
        (3, 6, _poner("salida", components=[{"name": "Todo", "hours": 1}]), 8),
        (3, 7, _poner("salida", duration_weeks_range=[1, 1]), 8),
        (5, 8, _poner("salida", total_hours=1), 8),
        (5, 8, _poner("salida", total_cost_eur=1), 8),
        (5, 6, _poner("salida", estimate_changed=True), 8),
        (3, 2, _poner("salida", answer="En total, 555 horas."), 9),
        (5, 8, _poner("salida", go_no_go_recommendation="Adelante con 999 horas."), 9),
    ],
)
def test_cada_fallo_se_detecta(ideal: dict, caso: int, mensaje: int, estropear, punto: int) -> None:
    assert punto in _fallos(ideal, caso, mensaje, estropear)


def test_una_tarea_que_baja_al_anadir_se_avisa_sin_contar_como_fallo(ideal: dict) -> None:
    turnos = copy.deepcopy(ideal["conversaciones"][0]["turnos"])
    assert ev.bajadas_al_anadir(CASOS[1], turnos) == []
    turnos[2]["salida"]["changes"].append({"name": "Pedidos", "before": 50, "after": 20, "delta": -30, "reason": ""})
    assert ev.bajadas_al_anadir(CASOS[1], turnos) == ["conversacion 1, mensaje 3: Pedidos 50 -> 20 h"]


def test_una_tarea_relacionada_o_transversal_si_puede_cambiar(ideal: dict) -> None:
    def estropear(turno: dict) -> None:
        turno["salida"]["changes"] += [{"name": n, "before": 10, "after": 12, "delta": 2, "reason": ""} for n in ("Gestión de encargos", "Diseño y maquetación")]
    assert 4 not in _fallos(ideal, 1, 3, estropear)


@pytest.mark.parametrize(("subida", "vale"), [(6, True), (20, True), (21, False), (100, False)])
def test_las_tareas_generales_no_suben_mas_que_lo_pedido(ideal: dict, subida: float, vale: bool) -> None:
    """El aviso por email son 20 h: las pruebas pueden subir hasta 20. En todo caso, se lista con su motivo."""
    turnos = copy.deepcopy(ideal["conversaciones"][0]["turnos"])
    turnos[2]["salida"]["changes"].append({"name": "Pruebas", "before": 30, "after": 30 + subida, "delta": subida, "reason": "Hay que probar el aviso"})
    assert {k.ok for k in ev.comprobar(CASOS[1], turnos) if k.punto == 4} == {vale}
    lista = ev.cambios_generales(CASOS[1], turnos)
    assert [(g["tarea"], g["ahora"], g["motivo"]) for g in lista] == [("Pruebas", 30 + subida, "Hay que probar el aviso")]
    assert "| 1 | Añade un aviso por email" in ev.legible([], [], lista)


def test_los_temas_se_buscan_por_comienzo_de_palabra() -> None:
    assert ev._es_de("Diseño de la API", ("api",)) and ev._es_de("Notificación al cliente", ("notific",))
    assert not ev._es_de("Agenda de terapias", ("api",))


def test_sin_control_de_cambios_se_comparan_las_tareas_por_nombre() -> None:
    """v3 no devuelve diferencias: rehace la estimacion en cada mensaje."""
    antes = {"phases": [{"name": "A", "hours": 10}, {"name": "B", "hours": 5}]}
    ahora = {"phases": [{"name": "A", "hours": 12}, {"name": "C", "hours": 5}]}
    assert ev._movidas(antes, ahora) == {"A": (10, 12), "B": (5, 0), "C": (0, 5)}


# --- Veredicto y tope de gasto --------------------------------------------------


def _notas(**fallos: int) -> list[ev.Comprobacion]:
    return [ev.Comprobacion(1, 1, p, i >= fallos.get(f"p{p}", 0), "") for p in ev.PUNTOS for i in range(10)]


@pytest.mark.parametrize(
    ("fallos", "cumple"), [({}, True), ({"p2": 1}, False), ({"p4": 1}, False), ({"p5": 1}, False), ({"p8": 1}, False), ({"p9": 1}, False), ({"p3": 4}, True), ({"p3": 3, "p6": 2}, False)]
)
def test_los_criterios_acordados(fallos: dict, cumple: bool) -> None:
    assert ev.veredicto(_notas(**fallos))["cumple"] is cumple


def test_una_medicion_incompleta_no_aprueba() -> None:
    assert not ev.veredicto(_notas(), completas=False)["cumple"]


def test_al_llegar_al_tope_para_y_conserva_lo_hecho(monkeypatch: pytest.MonkeyPatch) -> None:
    modelo = ModeloIdeal()
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", modelo)
    informe = ev.medir([CASOS[1]], "v4", tope=0.004, hilos=1)
    assert informe["llamadas"] == 4 and len(informe["conversaciones"][0]["turnos"]) == 2
    assert "TopeDeGasto" in informe["conversaciones"][0]["error"] and not informe["veredicto"]["cumple"]
    assert llm_wrapper.generar_respuesta_chat is modelo