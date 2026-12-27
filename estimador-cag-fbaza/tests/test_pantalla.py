"""La pantalla de Streamlit, ejecutada de verdad con un LLM simulado: sin coste."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from app.schemas.estimation import OutputFormat
from app.schemas.tier import Tier
from app.services import llm_wrapper
from app.sessions import obtener_sesion

PANTALLA = str(Path(__file__).parent.parent / "streamlit_app.py")
COMUN = {"total_hours": 1, "total_cost_eur": 1, "duration_weeks_range": [3, 5], "assumptions": ["Un solo idioma"]}
RESPUESTAS = {
    OutputFormat.PHASES_TABLE: COMUN | {"phases": [{"name": "API", "hours": 900, "cost_eur": 49500, "confidence_pct": 80}]},
    OutputFormat.LINE_ITEMS: COMUN | {"items": [{"name": "Login", "hours": 12.5, "cost_eur": 687.5}]},
    OutputFormat.NARRATIVE: COMUN | {"text": "Cuesta entre $5 y $10", "items": [{"name": "Login", "hours": 12, "cost_eur": 660}]},
    Tier.DEVELOPER: {
        "components": [{"name": "API", "hours": 40, "notes": None}],
        "technical_risks": ["Latencia"],
        "stack_assumptions": ["PostgreSQL"],
        "uncertainty_drivers": [],
        "total_hours_range": [30, 50],
    },
    Tier.PM: {
        "phases": [{"name": "Diseño", "weeks": 2, "risk_level": "low"}],
        "milestones": [],
        "team_composition": {"roles": ["Backend"], "size": 1.5},
        "duration_weeks_range": [4, 6],
        "blockers": [],
    },
    Tier.EXECUTIVE: {
        "headline_cost_range": {"min_eur": 10000, "max_eur": 20000},
        "headline_duration_range": {"min_weeks": 4, "max_weeks": 6},
        "confidence_level": "medium",
        "top_three_risks": ["Plazo"],
        "go_no_go_recommendation": "Adelante",
    },
}


VISTAS_V4 = {
    Tier.DEVELOPER: {"components": [{"name": "API", "task_ids": [1], "notes": None}], "technical_risks": ["Latencia"], "stack_assumptions": ["PostgreSQL"], "uncertainty_drivers": []},
    Tier.PM: {"phases": [{"name": "Diseño", "task_ids": [1], "risk_level": "low"}], "milestones": [], "roles": ["Backend"], "blockers": []},
    Tier.EXECUTIVE: {"confidence_level": "medium", "top_three_risks": ["Plazo"], "go_no_go_recommendation": "Adelante"},
}


def _primer_turno(vista: OutputFormat | Tier) -> str:
    datos = RESPUESTAS[vista]
    # Sirve para todas las versiones: hasta v3 se lee la estimacion suelta; en v4, la de "estimate".
    if isinstance(vista, Tier):
        tareas = COMUN | {"items": [{"name": "API", "hours": 292, "cost_eur": 16060, "confidence_pct": 80}]}
        return json.dumps(datos | {"answer": "Cabe en el presupuesto.", "estimate": tareas, "view": VISTAS_V4[vista]})
    return json.dumps({"answer": "Cabe en el presupuesto.", "estimate": datos} | datos)


class LLMSimulado:
    def __init__(self) -> None:
        self.respuesta = _primer_turno(OutputFormat.PHASES_TABLE)
        self.memoria = json.dumps({"project_name": "Ledger", "facts_added": ["Presupuesto: 30.000 EUR"]})
        self.error: Exception | None = None
        self.sistemas: list[str] = []

    def __call__(self, mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
        if self.error:
            raise self.error
        es_memoria = "Mantienes la memoria" in mensajes[0]["content"]
        if not es_memoria:
            self.sistemas.append(mensajes[0]["content"])
        return {
            "estimation": self.memoria if es_memoria else self.respuesta,
            "model": "modelo-x",
            "provider": "anthropic",
            "tokens_in": 10,
            "tokens_out": 5,
            "cost_usd": 0.01,
            "latency_ms": 1000.0,
            "finish_reason": "stop",
            "fallback_used": False,
        }


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> LLMSimulado:
    simulado = LLMSimulado()
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", simulado)
    return simulado


def _abrir(version: str | None = None) -> AppTest:
    """Sin `version`, la que ve el usuario por defecto. El control de cambios solo existe en v4."""
    at = AppTest.from_file(PANTALLA, default_timeout=30)
    if version:
        at.session_state["version"] = version
    at.run()
    assert not at.exception
    return at


def _enviar(at: AppTest, texto: str) -> AppTest:
    at.chat_input[0].set_value(texto).run()
    assert not at.exception, at.exception
    return at


def _boton(at: AppTest, etiqueta: str):
    return next(b for b in at.button if etiqueta in b.label)


def _todo(at: AppTest) -> str:
    return "\n".join(str(e.value) for tipo in (at.markdown, at.caption, at.warning, at.error, at.info) for e in tipo)


def _descarga(at: AppTest) -> str:
    """AppTest no expone el contenido del boton: se genera con la misma funcion de la pantalla."""
    capturado: dict[str, str] = {}

    def espia(etiqueta, contenido, **_kwargs):
        capturado["texto"] = contenido
        return False

    original = st.download_button
    st.download_button = espia
    try:
        at.run()
    finally:
        st.download_button = original
    assert not at.exception
    return capturado["texto"]


def test_cifras_arriba_supuestos_aparte_y_ficha(llm: LLMSimulado) -> None:
    at = _enviar(_abrir(), "Un sistema de facturacion")
    assert [(m.label, m.value) for m in at.metric] == [("Horas", "900"), ("Coste", "49.500 €"), ("Semanas", "3–5")]
    texto = _todo(at)
    assert "sin confirmar" in texto and "Un solo idioma" in texto
    assert "Ledger" in texto and "30.000 EUR" in texto


def test_sin_modo_tecnico_no_aparece_nada_interno_y_con_el_si(llm: LLMSimulado) -> None:
    at = _enviar(_abrir(), "Un sistema de facturacion")
    texto = _todo(at)
    assert not [p for p in ("modelo-x", "Heur", "tokens", "D-0", "Tier", "CAG") if p in texto]
    assert not at.text_area and not at.tabs
    at.toggle(key="tecnico").set_value(True).run()
    assert not at.exception
    assert "modelo-x" in _todo(at)
    assert any("system" in t.label for t in at.text_area)


def test_cada_version_del_prompt_tiene_descripcion() -> None:
    from app.prompts.loader import versiones_disponibles

    codigo = Path(PANTALLA).read_text(encoding="utf-8")
    bloque = codigo.split("VERSIONES_PROMPT = {")[1].split("}")[0]
    assert not [v for v in versiones_disponibles() if f'"{v}":' not in bloque]


@pytest.mark.parametrize("version", ["v3", "v4"])
@pytest.mark.parametrize("vista", list(RESPUESTAS), ids=lambda v: v.value)
def test_todas_las_vistas_se_pintan(llm: LLMSimulado, vista: OutputFormat | Tier, version: str) -> None:
    llm.respuesta = _primer_turno(vista)
    at = _abrir(version)
    at.selectbox(key="vista").set_value(vista).run()
    _enviar(at, "Un sistema de facturacion")
    assert len(at.metric) >= 2
    assert not at.error
    descarga = _descarga(at)
    assert "Un sistema de facturacion" in descarga and "Presupuesto: 30.000 EUR" in descarga
    assert not [c for c in RESPUESTAS[vista] if f"**{c}" in descarga]  # sin nombres internos
    if vista is OutputFormat.NARRATIVE:
        assert "\\$5" in _todo(at)


@pytest.mark.parametrize("version", ["v3", "v4"])
def test_corregir_la_ficha_llega_a_la_siguiente_estimacion_sin_coste(llm: LLMSimulado, version: str) -> None:
    at = _enviar(_abrir(version), "Un sistema de facturacion")
    llamadas = len(llm.sistemas)
    _boton(at, "Corregir ficha").click().run()
    next(t for t in at.text_area if "uno por línea" in t.label).set_value("Presupuesto: 80.000 EUR")
    _boton(at, "Guardar").click().run()
    assert not at.exception
    assert "80.000 EUR" in _todo(at) and "30.000 EUR" not in _todo(at)
    assert len(llm.sistemas) == llamadas
    llm.memoria = "{}"
    if version == "v4":
        llm.respuesta = json.dumps({"answer": "Hecho"})
    _enviar(at, "Anade firma electronica")
    assert "80.000 EUR" in llm.sistemas[-1]


def test_un_fallo_se_explica_y_se_puede_reintentar_sin_reescribir(llm: LLMSimulado) -> None:
    llm.error = llm_wrapper.LLMServiceError("detalle interno")
    at = _enviar(_abrir(), "Un sistema de facturacion")
    assert "No se ha podido contactar" in at.error[0].value
    assert "detalle interno" not in _todo(at)
    assert "Un sistema de facturacion" in _todo(at)
    llm.error = None
    _boton(at, "Reintentar").click().run()
    assert not at.exception and not at.error
    assert len(at.metric) == 3


def test_un_error_del_programa_se_dice_y_no_pierde_el_mensaje(llm: LLMSimulado) -> None:
    llm.error = TypeError("detalle interno")
    at = _enviar(_abrir(), "Un sistema de facturacion")
    assert "error del programa" in at.error[0].value
    assert "Un sistema de facturacion" in _todo(at) and "detalle interno" not in _todo(at)


def test_M5_avisa_cuando_deja_de_recordar_los_primeros_mensajes(llm: LLMSimulado) -> None:
    at = _enviar(_abrir(), "Un sistema de facturacion")
    assert "ya no recuerda" not in _todo(at)
    obtener_sesion(at.session_state["sesion_id"]).history.turnos_descartados = 1
    at.run()
    assert "ya no recuerda" in _todo(at)


def test_respuesta_invalida_no_rompe_la_pantalla(llm: LLMSimulado) -> None:
    llm.respuesta = "esto no es json"
    at = _enviar(_abrir(), "Un sistema de facturacion")
    assert "formato incorrecto" in at.error[0].value


def test_conversacion_archivada_continua_con_la_misma_ficha(llm: LLMSimulado) -> None:
    at = _enviar(_abrir(), "Un sistema de facturacion")
    obtener_sesion(at.session_state["sesion_id"]).updated_at = datetime.utcnow() - timedelta(hours=48)
    at.run()
    assert "archivado" in _todo(at)
    _boton(at, "Continuar con la misma ficha").click().run()
    assert not at.exception
    assert "Ledger" in _todo(at)
    assert not at.metric


def test_si_el_servidor_se_reinicia_se_puede_descargar_y_seguir(llm: LLMSimulado) -> None:
    from app import sessions

    at = _enviar(_abrir("v4"), "Un sistema de facturacion")
    at.run()
    sessions._sesiones.clear()
    descarga = _descarga(at)
    assert "Un sistema de facturacion" in descarga and "Presupuesto: 30.000 EUR" in descarga
    _boton(at, "Seguir con la misma ficha").click().run()
    assert not at.exception
    assert "Ledger" in _todo(at) and len(at.metric) == 3
    llm.respuesta = json.dumps({"answer": "Hecho"})
    _enviar(at, "Anade firma electronica")
    assert "30.000 EUR" in llm.sistemas[-1]
    assert "[1] API: 900 h" in llm.sistemas[-1]  # la estimacion tambien sobrevive


def test_nueva_conversacion_vacia_todo(llm: LLMSimulado) -> None:
    at = _enviar(_abrir(), "Un sistema de facturacion")
    at.button(key="confirmar_nueva").click().run()
    assert not at.exception
    assert "Ledger" not in _todo(at)
    assert "Cuéntame qué quieres construir" in _todo(at)


def test_con_la_version_por_defecto_cada_mensaje_da_una_estimacion_completa(llm: LLMSimulado) -> None:
    """Limite conocido mientras v4 no pase el golden dataset."""
    at = _enviar(_abrir(), "Un sistema de facturacion")
    _enviar(at, "Por que son tantas horas?")
    assert len(at.metric) == 6 and not at.error


def test_una_pregunta_se_contesta_sin_repetir_ni_cambiar_la_estimacion(llm: LLMSimulado) -> None:
    at = _enviar(_abrir("v4"), "Un sistema de facturacion")
    llm.respuesta = json.dumps({"answer": "Porque la conciliacion bancaria es compleja."})
    _enviar(at, "Por que son tantas horas?")
    assert "conciliacion bancaria es compleja" in _todo(at)
    assert len(at.metric) == 3  # solo las del primer turno
    assert "La estimación no cambia" in _descarga(at)


def test_un_cambio_muestra_la_diferencia_y_los_extras_aparte(llm: LLMSimulado) -> None:
    at = _enviar(_abrir("v4"), "Un sistema de facturacion")
    llm.respuesta = json.dumps({
        "answer": "Anado el pago.",
        "added": [{"name": "Pago online", "hours": 40, "confidence_pct": 80, "reason": "Pides pago con tarjeta"}],
        "optional_extras": [{"name": "Formacion", "hours": 16}],
    })
    _enviar(at, "Anade pago con tarjeta")
    texto = _todo(at)
    assert at.metric[3].value == "940" and at.metric[3].delta == "+40"
    assert "+40 horas" in texto and "Opcional, no incluido" in texto


def test_cambiar_de_vista_conserva_la_estimacion_y_muestra_los_cambios(llm: LLMSimulado) -> None:
    at = _enviar(_abrir("v4"), "Un sistema de facturacion")  # 900 h
    at.selectbox(key="vista").set_value(Tier.EXECUTIVE).run()
    llm.respuesta = json.dumps({"answer": "En una linea.", "view": VISTAS_V4[Tier.EXECUTIVE]})
    _enviar(at, "Resumelo para direccion")
    assert [m.value for m in at.metric][3:5] == ["49.500–54.450 €", "13–15"]
    assert "900 horas de trabajo y 2 personas" in _todo(at)
    llm.respuesta = json.dumps({
        "answer": "Anadido.", "added": [{"name": "Pago", "hours": 100, "confidence_pct": 80, "reason": "Pides pago"}],
        "view": VISTAS_V4[Tier.EXECUTIVE],
    })
    _enviar(at, "Anade pago con tarjeta")
    assert "+100 horas" in _todo(at)
    llm.memoria = json.dumps({"assumed_team_size": 4, "development_team_quote": "somos 4"})
    llm.respuesta = json.dumps({"answer": "Con 4 personas.", "view": VISTAS_V4[Tier.EXECUTIVE]})
    _enviar(at, "Ahora somos 4")
    assert "Cambian el equipo, la duración" in _todo(at)
    descarga = _descarga(at)
    assert "49.500" in descarga and "En una linea." in descarga and "Anadido." in descarga


def test_un_mensaje_sin_proyecto_en_una_vista_solo_muestra_la_respuesta(llm: LLMSimulado) -> None:
    at = _abrir("v4")
    at.selectbox(key="vista").set_value(Tier.PM).run()
    llm.respuesta = json.dumps({"answer": "Puedo estimar proyectos.", "brief": "none", "estimate": None, "view": None})
    _enviar(at, "Que sabes hacer?")
    assert "Puedo estimar proyectos." in _todo(at) and not at.metric
