"""Una sola estimacion por conversacion, se mire desde la vista que se mire (D-077)."""

import json

import pytest

from app.estimaciones import Tarea, Version, aplicar, ActualizacionEstimacion, diferencias
from app.schemas.estimation import ConversationTurnRequest, OutputFormat
from app.schemas.tier import Tier, TieredEstimationRequest
from app.services import llm_service, llm_wrapper
from app.sessions import crear_sesion
from app.vistas import VISTAS, esquema_vista

TAREAS = [
    {"name": "Diseno", "hours": 70, "cost_eur": 3850, "confidence_pct": 90},
    {"name": "Agenda", "hours": 152, "cost_eur": 8360, "confidence_pct": 80},
    {"name": "Avisos", "hours": 70, "cost_eur": 3850, "confidence_pct": 70},
]
# Los totales del modelo van mal a proposito: los pone el codigo.
ESTIMACION = {"items": TAREAS, "total_hours": 999, "total_cost_eur": 1, "assumptions": ["Un idioma"]}


def _vista(tier: Tier, *grupos: list[int]) -> dict:
    if tier is Tier.DEVELOPER:
        return {
            "components": [{"name": f"C{i}", "task_ids": g, "notes": None} for i, g in enumerate(grupos, 1)],
            "technical_risks": [], "stack_assumptions": [], "uncertainty_drivers": [],
        }
    if tier is Tier.PM:
        return {
            "phases": [{"name": f"F{i}", "task_ids": g, "risk_level": "low"} for i, g in enumerate(grupos, 1)],
            "milestones": [{"name": f"Fin de F{i}", "after_phase": i} for i in range(1, len(grupos) + 1)],
            "roles": ["Backend"], "blockers": [],
        }
    return {"confidence_level": "medium", "top_three_risks": [], "go_no_go_recommendation": "Adelante"}


class Conversacion:
    """Una sesion v4 con un modelo simulado: cada mensaje indica lo que este contestaria."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.sesion = crear_sesion()
        self.pendientes: list[dict] = []
        self.equipo: int | None = None
        self.sistemas: list[str] = []
        monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", self._llm)

    def _llm(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        inicio = mensajes[0]["content"]
        if "Mantienes la memoria" in inicio:
            respuesta = {"assumed_team_size": self.equipo, "development_team_quote": "una web"}
        elif "Eres un revisor" in inicio:
            respuesta = {"issues": []}
        else:
            self.sistemas.append(inicio)
            respuesta = self.pendientes.pop(0)
        return {
            "estimation": json.dumps(respuesta), "model": "m", "provider": "p", "tokens_in": 1, "tokens_out": 1,
            "cost_usd": 0.0, "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
        }

    def pedir(self, vista: Tier | OutputFormat, *respuestas: dict, equipo: int | None = None, revisar: bool = False) -> dict:
        self.pendientes, self.equipo = list(respuestas), equipo
        comun = {"description": "Una web de citas", "project_type": "web_saas"}
        if isinstance(vista, Tier):
            self.sesion.tier = vista
            r = llm_service.generate_tiered_estimation(
                self.sesion, TieredEstimationRequest(**comun), prompt_version="v4", apply_actor_critic_boss=revisar
            )
        else:
            r = llm_service.generate_session_estimation(
                self.sesion, ConversationTurnRequest(**comun, detail_level="medium", output_format=vista), prompt_version="v4", validar_formato=True
            )
        assert not self.pendientes
        return r["structured_output"]


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Conversacion:
    return Conversacion(monkeypatch)


def test_la_misma_estimacion_en_todas_las_vistas_sin_crear_versiones(chat: Conversacion) -> None:
    normal = chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Cabe.", "estimate": ESTIMACION})
    tecnica = chat.pedir(Tier.DEVELOPER, {"answer": "Aqui la tienes.", "view": _vista(Tier.DEVELOPER, [2, 3], [1])})
    gestion = chat.pedir(Tier.PM, {"answer": "Aqui la tienes.", "view": _vista(Tier.PM, [1], [2, 3])})
    direccion = chat.pedir(Tier.EXECUTIVE, {"answer": "Aqui la tienes.", "view": _vista(Tier.EXECUTIVE)})
    assert normal["total_hours"] == 292 and normal["duration_weeks_range"] == [5, 5]
    assert [c["hours"] for c in tecnica["components"]] == [222, 70] and tecnica["total_hours_range"] == [292, 322]
    assert gestion["duration_weeks_range"] == [5, 5] and [f["weeks"] for f in gestion["phases"]] == [1.0, 3.2]
    assert direccion["headline_cost_range"] == {"min_eur": 16060, "max_eur": 17666}
    assert direccion["headline_duration_range"] == {"min_weeks": 5, "max_weeks": 5}
    assert {d["version"] for d in (normal, tecnica, gestion, direccion)} == {1} and len(chat.sesion.versiones) == 1
    assert not any(d["estimate_changed"] for d in (tecnica, gestion, direccion))


def test_un_cambio_pedido_en_direccion_se_ve_en_las_demas(chat: Conversacion) -> None:
    chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Cabe.", "estimate": ESTIMACION})
    cambio = {
        "answer": "Anado el pago.", "added": [{"name": "Pago", "hours": 40, "confidence_pct": 80, "reason": "Pides pago"}],
        "view": _vista(Tier.EXECUTIVE),
    }
    direccion = chat.pedir(Tier.EXECUTIVE, cambio)
    assert direccion["estimate_changed"] and (direccion["previous_total_hours"], direccion["total_hours"]) == (292, 332)
    assert [(c["name"], c["delta"]) for c in direccion["changes"]] == [("Pago", 40)]
    tecnica = chat.pedir(Tier.DEVELOPER, {"answer": "Si.", "view": _vista(Tier.DEVELOPER, [1, 2, 3], [4])})
    normal = chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Porque si."})
    assert tecnica["components"][1]["hours"] == 40 and tecnica["version"] == normal["version"] == 2


@pytest.mark.parametrize("tier", list(Tier))
def test_empezar_por_una_vista_guarda_la_estimacion(chat: Conversacion, tier: Tier) -> None:
    primera = chat.pedir(tier, {"answer": "Cabe.", "estimate": ESTIMACION, "view": _vista(tier, [1], [2, 3])})
    assert primera["version"] == 1 and primera["total_hours"] == 292
    normal = chat.pedir(OutputFormat.PHASES_TABLE, {"answer": "Porque si."})
    assert normal["total_hours"] == 292 and not normal["estimate_changed"]
    assert [f["confidence_pct"] for f in normal["phases"]] == [90, 80, 70]


@pytest.mark.parametrize("tier", [Tier.DEVELOPER, Tier.PM])
@pytest.mark.parametrize("grupos", [([1], [2]), ([1, 2], [2, 3]), ([1, 2, 3], [9])], ids=["falta", "repetida", "no existe"])
def test_un_reparto_que_no_cuadra_se_reintenta(chat: Conversacion, tier: Tier, grupos: tuple) -> None:
    chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Cabe.", "estimate": ESTIMACION})
    malo, bueno = ({"answer": "Si.", "view": _vista(tier, *g)} for g in (grupos, ([1], [2, 3])))
    datos = chat.pedir(tier, malo, bueno)
    assert datos["total_hours"] == 292 and len(chat.sesion.versiones) == 1


def test_quitar_una_tarea_y_seguir_mostrandola_se_rechaza() -> None:
    vigente = Version(number=1, message="m", tasks=[Tarea(id=i, name=str(i), hours=1, cost_eur=55) for i in (1, 2)], assumptions=[])
    esquema = esquema_vista("pm", vigente)
    quitada = {"answer": "Quitada.", "removed": [{"id": 2, "reason": "Lo pides"}]}
    with pytest.raises(ValueError, match="no existen"):
        esquema.model_validate(quitada | {"view": _vista(Tier.PM, [1, 2])})
    assert esquema.model_validate(quitada | {"view": _vista(Tier.PM, [1])})


def test_cambiar_el_equipo_desde_una_vista_mueve_las_semanas_y_no_las_horas(chat: Conversacion) -> None:
    primera = chat.pedir(Tier.PM, {"answer": "Cabe.", "estimate": ESTIMACION, "view": _vista(Tier.PM, [1], [2, 3])}, equipo=1)
    segunda = chat.pedir(Tier.PM, {"answer": "Con 4, menos.", "view": _vista(Tier.PM, [1], [2, 3])}, equipo=4)
    assert (primera["duration_weeks_range"], segunda["duration_weeks_range"]) == ([9, 10], [3, 3])
    assert primera["total_hours"] == segunda["total_hours"] == 292
    assert segunda["estimate_changed"] and segunda["team_composition"]["size"] == 4 and segunda["changes"] == []


@pytest.mark.parametrize("tier", list(Tier))
def test_un_mensaje_sin_proyecto_no_inventa_una_vista(chat: Conversacion, tier: Tier) -> None:
    assert chat.pedir(tier, {"answer": "Puedo estimar proyectos.", "brief": "none", "estimate": None, "view": None}) == {
        "answer": "Puedo estimar proyectos.", "estimate_changed": False,
    }
    assert chat.sesion.versiones == []


def test_la_revision_adicional_usa_el_mismo_control(chat: Conversacion) -> None:
    chat.pedir(OutputFormat.LINE_ITEMS, {"answer": "Cabe.", "estimate": ESTIMACION})
    malo, bueno = ({"answer": "Si.", "view": _vista(Tier.PM, *g)} for g in (([1],), ([1], [2, 3])))
    assert chat.pedir(Tier.PM, malo, bueno, revisar=True)["total_hours"] == 292


def test_el_modelo_recibe_las_tareas_numeradas_y_la_vista_anterior(chat: Conversacion) -> None:
    chat.pedir(Tier.PM, {"answer": "Cabe.", "estimate": ESTIMACION, "view": _vista(Tier.PM, [1], [2, 3])})
    chat.pedir(Tier.PM, {"answer": "Si.", "view": _vista(Tier.PM, [1], [2, 3])})
    assert "[2] Agenda: 152 h" in chat.sistemas[1] and "numeros 4, 5..." in chat.sistemas[1]
    assert '"task_ids":[2,3]' in chat.sesion.history.to_messages_list()[1]["content"]


def test_el_numero_de_una_tarea_quitada_no_se_reutiliza_nunca() -> None:
    v1 = Version(number=1, message="m", tasks=[Tarea(id=i, name=f"T{i}", hours=10, cost_eur=550) for i in (1, 2, 3)], assumptions=[])
    v2 = aplicar(v1, ActualizacionEstimacion(answer="x", removed=[{"id": 3, "reason": "r"}]), "quita")
    v3 = aplicar(v2, ActualizacionEstimacion(answer="x", added=[{"name": "Pago", "hours": 40, "reason": "r"}]), "anade")
    assert [t.id for t in v3.tasks] == [1, 2, 4]
    assert {c.name: c.delta for c in diferencias(v1, v3)} == {"Pago": 40, "T3": -10}


def test_la_explicacion_en_texto_no_sobrevive_a_un_cambio_de_tareas() -> None:
    v1 = Version(number=1, message="m", tasks=[Tarea(id=1, name="A", hours=10, cost_eur=550)], assumptions=[], text="Solo A")
    v2 = aplicar(v1, ActualizacionEstimacion(answer="x", added=[{"name": "B", "hours": 5, "reason": "r"}]), "anade B")
    v3 = aplicar(v1, ActualizacionEstimacion(answer="x", hourly_rate_eur=70), "a 70")
    assert v2.text is None and v3.text == "Solo A"


def test_S3_cada_vista_de_v4_tiene_su_propia_estructura() -> None:
    assert set(VISTAS) == {t.value for t in Tier}
    assert len({frozenset(v.model_fields) for v in VISTAS.values()}) == 3
