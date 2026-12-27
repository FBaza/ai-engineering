"""La estimacion solo cambia en lo que el modelo declara, y las cuentas las hace el codigo (D-069).

Funciona solo con los prompts v4: las conversaciones la piden de forma explicita.
"""

import json

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.estimaciones import (
    ActualizacionEstimacion,
    Tarea,
    Version,
    ajustar_equipo,
    aplicar,
    datos_para_prompt,
    diferencias,
    esquema_actualizacion,
    salida,
    semanas,
)
from app.main import app
from app.prompts.loader import render
from app.schemas.estimation import OutputFormat
from app.services import llm_wrapper
from app.sessions import crear_sesion, obtener_sesion


@pytest.fixture
def v1() -> Version:
    return Version(
        number=1,
        message="Una web de citas",
        tasks=[
            Tarea(id=1, name="Agenda", hours=72, cost_eur=3960, confidence_pct=85),
            Tarea(id=2, name="Avisos por SMS", hours=36, cost_eur=1980, confidence_pct=80),
            Tarea(id=3, name="Importar Excel", hours=20, cost_eur=1100, confidence_pct=88),
        ],
        assumptions=["Un idioma"],
    )


def _cambios(**campos) -> ActualizacionEstimacion:
    return ActualizacionEstimacion(answer="Hecho", **campos)


def test_lo_que_no_se_menciona_no_cambia(v1: Version) -> None:
    v2 = aplicar(v1, _cambios(changed=[{"id": 2, "name": "Avisos por email", "hours_before": 36, "hours_after": 30, "reason": "Email en vez de SMS"}]), "Email")
    assert v2.tasks[0] == v1.tasks[0] and v2.tasks[2] == v1.tasks[2]
    assert (v2.tasks[1].name, v2.tasks[1].hours, v2.tasks[1].cost_eur) == ("Avisos por email", 30, 1650)
    assert v1.tasks[1].hours == 36


def test_una_pregunta_no_crea_version(v1: Version) -> None:
    assert aplicar(v1, _cambios(), "Por que?") is None
    assert aplicar(v1, _cambios(changed=[{"id": 1, "hours_before": 72, "hours_after": 72, "reason": "igual"}], text="otra redaccion"), "Por que?") is None


def test_diferencias_entre_versiones_cualesquiera(v1: Version) -> None:
    v2 = aplicar(v1, _cambios(added=[{"name": "Pago", "hours": 40, "reason": "Pide pago"}]), "Pago")
    v3 = aplicar(v2, _cambios(removed=[{"id": 3, "reason": "Ya no hace falta"}]), "Sin Excel")
    assert [(c.name, c.delta, c.reason) for c in diferencias(v2, v3)] == [("Importar Excel", -20, "Ya no hace falta")]
    assert {c.name: c.delta for c in diferencias(v1, v3)} == {"Pago": 40, "Importar Excel": -20}
    assert sum(c.delta for c in diferencias(v1, v3)) == v3.total_hours - v1.total_hours
    texto = render("shared", "current_estimate.j2", "v4", versiones=datos_para_prompt([v1, v2, v3]))
    assert "De la version 1 a la 2: +40 h" in texto and "De la version 1 a la 3: +20 h" in texto


def test_un_id_quitado_no_se_reutiliza_en_la_misma_actualizacion(v1: Version) -> None:
    v2 = aplicar(v1, _cambios(removed=[{"id": 3, "reason": "x"}], added=[{"name": "Pago", "hours": 1, "reason": "y"}]), "z")
    assert [t.id for t in v2.tasks] == [1, 2, 4]


def test_la_tarifa_cambia_el_coste_y_no_las_horas(v1: Version) -> None:
    v2 = aplicar(v1, _cambios(hourly_rate_eur=70), "A 70 euros la hora")
    assert v2.total_hours == v1.total_hours
    assert v2.total_cost_eur == v1.total_hours * 70


def test_los_extras_no_suman(v1: Version) -> None:
    v2 = aplicar(v1, _cambios(optional_extras=[{"name": "Formacion", "hours": 32}]), "Que recomiendas?")
    assert v2.total_hours == v1.total_hours


def test_una_tarea_inexistente_se_rechaza_para_reintentar(v1: Version) -> None:
    with pytest.raises(ValidationError, match="No existen las tareas"):
        esquema_actualizacion(v1)(answer="x", removed=[{"id": 99, "reason": "x"}])


def test_dar_lo_que_se_suma_como_si_fuera_el_total_se_detecta(v1: Version) -> None:
    """Para anadir 20 h a una tarea de 72, el modelo llego a contestar 20 (D-079)."""
    esquema = esquema_actualizacion(v1)
    with pytest.raises(ValidationError, match="hours_before no coincide"):
        esquema(answer="x", changed=[{"id": 1, "hours_before": 0, "hours_after": 20, "reason": "chat"}])
    with pytest.raises(ValidationError):
        esquema(answer="x", changed=[{"id": 1, "hours": 20, "reason": "chat"}])
    assert aplicar(v1, esquema(answer="x", changed=[{"id": 1, "hours_before": 72, "hours_after": 92, "reason": "chat"}]), "m").total_hours == 148


# --- Duracion (D-075)


@pytest.mark.parametrize(
    ("horas", "personas", "esperado"),
    [(292, 2, (5, 5)), (900, 2, (13, 15)), (700, 2, (10, 11)), (292, 1, (9, 10)), (10, 3, (1, 1)), (0, 2, (0, 0))],
)
def test_S2_la_duracion_sale_de_las_horas_y_el_equipo(horas: float, personas: int, esperado: tuple[int, int]) -> None:
    assert semanas(horas, personas) == esperado


def test_S2_sin_equipo_se_calcula_con_dos_y_se_dice(v1: Version) -> None:
    datos = salida([v1], "x", True, OutputFormat.PHASES_TABLE)
    assert datos["duration_weeks_range"] == [2, 3]  # 128 h
    assert any("2 personas" in s for s in datos["assumptions"]) and v1.assumptions == ["Un idioma"]
    con_equipo, cambia = ajustar_equipo([v1], 2, "somos dos", es_nueva=False)
    assert len(con_equipo) == 1 and not cambia  # la duracion es la misma: no es otra version
    assert salida(con_equipo, "x", True, OutputFormat.PHASES_TABLE)["assumptions"] == ["Un idioma"]


# --- Conversacion completa con LLM simulado


class LLMSimulado:
    def __init__(self, respuestas: list[dict], equipos: list[int | None] | None = None) -> None:
        self.equipos = equipos or []  # lo que la memoria extrae en cada turno
        self.respuestas = [json.dumps(r) for r in respuestas]
        self.prompts: list[str] = []
        self.revisor: list[str] = []

    def __call__(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        inicio = mensajes[0]["content"]
        if "Mantienes la memoria" in inicio:
            texto = json.dumps({"facts_added": ["Presupuesto: 50.000 EUR"], "assumed_team_size": self.equipos.pop(0) if self.equipos else None, "development_team_quote": "somos"})
        elif "Eres un revisor" in inicio:
            self.revisor.append(inicio)
            texto = '{"issues": []}'
        else:
            self.prompts.append(inicio)
            texto = self.respuestas.pop(0)
        return {
            "estimation": texto, "model": "m", "provider": "p", "tokens_in": 1, "tokens_out": 1,
            "cost_usd": 0.0, "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
        }


PRIMERA = {
    "answer": "Cabe.",
    "estimate": {
        "phases": [{"name": "Agenda", "hours": 72, "cost_eur": 3960, "confidence_pct": 85}],
        "total_hours": 999, "total_cost_eur": 1, "duration_weeks_range": [3, 5], "assumptions": [],
    },
}


async def _conversar(monkeypatch: pytest.MonkeyPatch, llm: LLMSimulado, mensajes: list[str], **campos) -> tuple[str, list[dict]]:
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", llm)
    datos = {"project_type": "web_saas", "detail_level": "medium", "output_format": "phases_table", "validar_formato": "true"} | campos
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        sid = (await c.post("/api/v1/sessions")).json()["session_id"]
        respuestas = [await c.post(f"/api/v1/sessions/{sid}/estimate", params={"prompt_version": "v4"}, data={**datos, "transcript": m}) for m in mensajes]
    assert [r.status_code for r in respuestas] == [200] * len(mensajes), [r.text for r in respuestas]
    return sid, [r.json()["structured_output"] for r in respuestas]


@pytest.mark.asyncio
async def test_cambiar_y_luego_preguntar_por_el_cambio(monkeypatch: pytest.MonkeyPatch) -> None:
    llm = LLMSimulado([
        PRIMERA,
        {"answer": "Anado el pago.", "added": [{"name": "Pago", "hours": 40, "confidence_pct": 80, "reason": "Pides pago"}]},
        {"answer": "Por el pago online."},
    ])
    sid, salidas = await _conversar(monkeypatch, llm, ["Una web de citas", "Anade pago", "Por que suben 40 horas?"])
    assert [s["total_hours"] for s in salidas] == [72, 112, 112]
    assert [s["estimate_changed"] for s in salidas] == [True, True, False]
    assert salidas[1]["changes"] == [{"name": "Pago", "before": 0, "after": 40, "reason": "Pides pago", "delta": 40}]
    assert salidas[2]["answer"] == "Por el pago online." and salidas[2]["changes"] == []
    assert "Pago: 0 -> 40 h (+40). Motivo registrado: Pides pago" in llm.prompts[2]
    assert len(obtener_sesion(sid).versiones) == 2


@pytest.mark.asyncio
async def test_S2_el_equipo_del_propio_mensaje_ya_cuenta_y_cambiarlo_solo_mueve_la_duracion(monkeypatch: pytest.MonkeyPatch) -> None:
    grande = json.loads(json.dumps(PRIMERA))
    grande["estimate"]["phases"][0]["hours"] = 420
    llm = LLMSimulado([grande, {"answer": "Con 4 son 3 semanas."}, {"answer": "Porque si."}], equipos=[1, 4, None])
    _sid, salidas = await _conversar(monkeypatch, llm, ["Una web, somos 1", "Ahora somos 4", "Por que?"])
    assert [s["duration_weeks_range"] for s in salidas] == [[12, 14], [3, 4], [3, 4]]
    assert [s["total_hours"] for s in salidas] == [420, 420, 420]
    assert [s["estimate_changed"] for s in salidas] == [True, True, False]
    assert not any("personas" in s for s in salidas[0]["assumptions"])
    assert "personas x 35" in llm.prompts[0] and "3-4 semanas con 4 personas" in llm.prompts[2]


@pytest.mark.asyncio
async def test_mensaje_sin_proyecto_se_contesta_sin_inventar_estimacion(monkeypatch: pytest.MonkeyPatch) -> None:
    llm = LLMSimulado([{"answer": "Puedo estimar proyectos.", "brief": "none", "estimate": None}, PRIMERA])
    _sid, salidas = await _conversar(monkeypatch, llm, ["Que sabes hacer?", "Una web de citas"])
    assert salidas[0] == {"answer": "Puedo estimar proyectos.", "estimate_changed": False}
    assert salidas[1]["version"] == 1


@pytest.mark.asyncio
async def test_el_revisor_ve_ficha_estimacion_y_mensajes_anteriores(monkeypatch: pytest.MonkeyPatch) -> None:
    llm = LLMSimulado([PRIMERA, {"answer": "Cabe."}])
    await _conversar(monkeypatch, llm, ["Una web de citas para fisioterapia", "Tengo 50.000 euros"], apply_actor_critic_boss="true")
    contexto = llm.revisor[-1]
    assert "Presupuesto: 50.000 EUR" in contexto
    assert "[1] Agenda: 72 h" in contexto
    assert "Una web de citas para fisioterapia" in contexto


def test_la_estimacion_se_hereda_al_continuar_una_conversacion_archivada(v1: Version) -> None:
    vieja = crear_sesion()
    vieja.versiones = [v1]
    assert crear_sesion(heredar_metadata_de=vieja).versiones == [v1]
