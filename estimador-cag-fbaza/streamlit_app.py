"""Pantalla del estimador: conversacion a la izquierda, ficha del proyecto a la derecha.

    uv run streamlit run streamlit_app.py

Este archivo solo pinta y recoge datos. La logica (prompts, memoria, LLM) vive en
app/ y es la misma que usa la API. Lo interno (tokens, coste, prompt, comparacion
de memorias) solo aparece con el "Modo tecnico" encendido.
"""

import asyncio
import traceback
from datetime import datetime
from typing import Any

import streamlit as st

from app.config import get_settings
from app.estimaciones import Version
from app.logging_config import configure_logging, get_logger
from app.prompts.loader import render, versiones_disponibles
from app.schemas.estimation import ConversationTurnRequest, DetailLevel, OutputFormat, ProjectType, ReferenceProject
from app.schemas.tier import Tier, TieredEstimationRequest
from app.services.attachments import BloqueAdjuntos, construir_bloque_adjuntos
from app.services.llm_service import (
    DEFAULT_PROMPT_VERSION,
    LLMServiceError,
    generate_session_estimation,
    generate_tiered_estimation,
)
from app.sessions import ProjectMetadata, Session, SessionBusyError, SessionExpiredError, crear_sesion, obtener_sesion

configure_logging()
logger = get_logger(componente="pantalla")
st.set_page_config(page_title="Estimador de software", page_icon="🧮", layout="wide")

TIPOS = {
    ProjectType.WEB_SAAS: "Web / SaaS",
    ProjectType.MOBILE_APP: "App móvil",
    ProjectType.INTERNAL_TOOL: "Herramienta interna",
    ProjectType.DATA_PIPELINE: "Proceso de datos",
}
DETALLES = {
    DetailLevel.SUMMARY: "Resumen",
    DetailLevel.MEDIUM: "Intermedio",
    DetailLevel.DETAILED: "Detallado",
}
# Un solo selector para los formatos y los perfiles: para quien lo usa, ambos
# responden a la misma pregunta, "como lo quiero ver".
VISTAS: dict[OutputFormat | Tier, str] = {
    OutputFormat.PHASES_TABLE: "Por fases",
    OutputFormat.LINE_ITEMS: "Por tareas",
    OutputFormat.NARRATIVE: "Explicado en texto",
    Tier.DEVELOPER: "Para el equipo técnico",
    Tier.PM: "Para el jefe de proyecto",
    Tier.EXECUTIVE: "Para dirección",
}
VERSIONES_PROMPT = {
    "v1": "Original: instrucciones organizadas con etiquetas XML.",
    "v2": "Mismo contenido que la v1, organizado con formato Markdown.",
    "v3": "Por defecto: la v1, más breve y sin tecnologías descartadas. Cada mensaje da una estimación nueva.",
    "v4": "Sin validar: contesta preguntas, cambia solo lo que pides y muestra las diferencias.",
}
NIVELES = {"low": "Bajo", "medium": "Medio", "high": "Alto"}
RESULTADOS_REVISION = {
    "critic_clean": "sin problemas",
    "boss_accept": "aceptada tras revisarla",
    "boss_synthesize": "corregida durante la revisión",
    "max_iterations_reached": "se alcanzó el máximo de revisiones; pueden quedar problemas",
}

estado = st.session_state
if "sesion_id" not in estado:
    estado.sesion_id = crear_sesion().session_id
    estado.turnos = []
    estado.fallido = None
    estado.ultima = None
    estado.editando = False


# --- Formato ------------------------------------------------------------


def numero(valor: float, decimales: int = 0) -> str:
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def horas(valor: float) -> str:
    return numero(valor, 0 if float(valor).is_integer() else 1)


def rango(bajo: float, alto: float) -> str:
    return horas(bajo) if bajo == alto else f"{horas(bajo)}–{horas(alto)}"


def texto_seguro(texto: str) -> str:
    """Streamlit interpreta lo que hay entre dos '$' como una formula."""
    return texto.replace("$", "\\$")


def lista(titulo: str, elementos: list[str]) -> None:
    if elementos:
        st.markdown(f"**{titulo}**\n" + "\n".join(f"- {texto_seguro(e)}" for e in elementos))


def cifras(valores: list[tuple[str, str]]) -> None:
    for columna, (nombre, valor) in zip(st.columns(len(valores)), valores):
        columna.metric(nombre, valor)


# --- Estimaciones -------------------------------------------------------


def pintar_supuestos(supuestos: list[str]) -> None:
    if supuestos:
        with st.container(border=True):
            lista("⚠️ Supuestos del modelo, sin confirmar", supuestos)
            st.caption("Si alguno no es correcto, dilo en el siguiente mensaje.")


def con_signo(valor: float) -> str:
    return ("+" if valor > 0 else "−" if valor < 0 else "") + horas(abs(valor))


def pintar_cambios(datos: dict, detalle: bool = True) -> None:
    antes = datos.get("previous_total_hours")
    if antes is None:
        return
    st.markdown(f"**Qué ha cambiado: {con_signo(datos['total_hours'] - antes)} horas** (de {horas(antes)} a {horas(datos['total_hours'])})")
    if datos["changes"]:
        if not detalle:
            return
        st.table([
            {"Tarea": c["name"], "Antes": horas(c["before"]), "Ahora": horas(c["after"]), "Cambio": con_signo(c["delta"]), "Motivo": c["reason"] or "—"}
            for c in datos["changes"]
        ])
    elif datos["total_cost_eur"] != datos["previous_total_cost_eur"]:
        st.caption("Las horas son las mismas; cambia la tarifa.")
    else:
        st.caption("Cambian el equipo, la duración, los supuestos o los extras, no las horas.")


def pintar_formato(datos: dict) -> None:
    if not datos.get("estimate_changed", True):
        return  # una pregunta: basta con la respuesta
    coste_antes = datos.get("previous_total_cost_eur")
    horas_antes = datos.get("previous_total_hours")
    columnas = st.columns(3)
    columnas[0].metric(
        "Horas", horas(datos["total_hours"]),
        con_signo(datos["total_hours"] - horas_antes) if horas_antes not in (None, datos["total_hours"]) else None, delta_color="off",
    )
    columnas[1].metric(
        "Coste", f"{numero(datos['total_cost_eur'])} €",
        f"{con_signo(datos['total_cost_eur'] - coste_antes)} €" if coste_antes not in (None, datos["total_cost_eur"]) else None, delta_color="off",
    )
    columnas[2].metric("Semanas", rango(*datos["duration_weeks_range"]))
    pintar_cambios(datos)
    filas = datos.get("phases") or datos.get("items")
    if filas:
        nombre = "Fase" if "phases" in datos else "Tarea"
        st.table([
            {nombre: f["name"], "Horas": horas(f["hours"]), "Coste": f"{numero(f['cost_eur'])} €"}
            | ({"Confianza": f"{f['confidence_pct']:.0f} %"} if "confidence_pct" in f else {})
            for f in filas
        ])
    if datos.get("text"):
        st.markdown(texto_seguro(datos["text"]))
    pintar_supuestos(datos["assumptions"])
    if datos.get("optional_extras"):
        with st.container(border=True):
            lista("Opcional, no incluido en el total", [f"{e['name']}: {horas(e['hours'])} horas" for e in datos["optional_extras"]])


def pintar_developer(datos: dict) -> None:
    cifras([("Horas", rango(*datos["total_hours_range"])), ("Componentes", str(len(datos["components"])))])
    pintar_cambios(datos)
    st.table([{"Componente": c["name"], "Horas": horas(c["hours"]), "Notas": c["notes"] or "—"} for c in datos["components"]])
    lista("Riesgos técnicos", datos["technical_risks"])
    lista("Qué puede cambiar la estimación", datos["uncertainty_drivers"])
    pintar_supuestos(datos["stack_assumptions"])


def pintar_base_duracion(datos: dict) -> None:
    if datos.get("duration_basis"):
        st.caption(f"Semanas calculadas con {datos['duration_basis']}.")


def pintar_pm(datos: dict) -> None:
    equipo = datos["team_composition"]
    cifras([("Semanas", rango(*datos['duration_weeks_range'])), ("Personas", horas(equipo["size"]))])
    pintar_base_duracion(datos)
    pintar_cambios(datos)
    st.caption("Perfiles: " + ", ".join(equipo["roles"]))
    st.table([{"Fase": f["name"], "Semanas": horas(f["weeks"]), "Riesgo": NIVELES[f["risk_level"]]} for f in datos["phases"]])
    if datos["milestones"]:
        st.table([{"Hito": h["name"], "Semana": horas(h["week"])} for h in datos["milestones"]])
    lista("Posibles bloqueos", datos["blockers"])


def pintar_executive(datos: dict) -> None:
    coste, duracion = datos["headline_cost_range"], datos["headline_duration_range"]
    cifras([
        ("Coste", f"{rango(coste['min_eur'], coste['max_eur'])} €"),
        ("Semanas", rango(duracion['min_weeks'], duracion['max_weeks'])),
        ("Confianza", NIVELES[datos["confidence_level"]]),
    ])
    pintar_base_duracion(datos)
    pintar_cambios(datos, detalle=False)
    st.info(texto_seguro(datos["go_no_go_recommendation"]))
    lista("Principales riesgos", datos["top_three_risks"])


def pintar_estimacion(vista: OutputFormat | Tier, datos: dict) -> None:
    pintores = {Tier.DEVELOPER: pintar_developer, Tier.PM: pintar_pm, Tier.EXECUTIVE: pintar_executive}
    if datos.get("answer"):
        st.markdown(texto_seguro(datos["answer"]))
    if datos.get("estimate_changed") is False and "version" not in datos:
        return  # el mensaje no describe ningun proyecto: no hay nada que mostrar
    pintores.get(vista, pintar_formato)(datos)


def pintar_revision(traza: Any) -> None:
    st.caption(f"Revisión adicional: {RESULTADOS_REVISION.get(traza.accepted_by, traza.accepted_by)}.")
    if estado.get("tecnico"):
        with st.expander(f"Detalle de la revisión ({traza.iterations_used} iteraciones)"):
            for paso in traza.trace:
                st.markdown(f"**Iteración {paso.iteration}** · decisión: `{paso.boss_action}`")
                lista("Problemas detectados", paso.critic_issues)


def pintar_turno(turno: dict) -> None:
    with st.chat_message(turno["rol"]):
        if turno["rol"] == "user":
            st.markdown(texto_seguro(turno["texto"]))
            if turno["archivos"]:
                st.caption("📎 " + ", ".join(turno["archivos"]))
            return
        pintar_estimacion(turno["vista"], turno["datos"])
        for aviso in turno["avisos"]:
            st.warning(aviso)
        if turno["revision"] is not None:
            pintar_revision(turno["revision"])
        if estado.get("tecnico"):
            with st.expander("Ver JSON"):
                st.json(turno["datos"])


# --- Envio --------------------------------------------------------------


def nueva_conversacion(heredar_de: Session | None = None) -> None:
    estado.sesion_id = crear_sesion(heredar_metadata_de=heredar_de).session_id
    estado.turnos = []
    estado.fallido = None
    estado.ultima = None
    estado.editando = False


def ficha_guardada() -> ProjectMetadata:
    """Copia que conserva el navegador: sobrevive a un reinicio del servidor."""
    return ProjectMetadata(**estado.get("copia_ficha", {}))


def recuperar_conversacion() -> None:
    sesion = crear_sesion()
    sesion.project_metadata_llm = ficha_guardada()
    sesion.versiones = [Version(**v) for v in estado.get("copia_versiones", [])]
    estado.sesion_id = sesion.session_id
    estado.fallido = None


def generar(sesion: Session, peticion: dict, bloque: BloqueAdjuntos) -> dict:
    comun = {
        "description": peticion["texto"],
        "attachments_text": bloque.texto,
        "project_type": peticion["tipo"],
        "reference_projects": peticion["referencias"] or None,
    }
    opciones = {
        "apply_actor_critic_boss": peticion["revisar"],
        "proveedor_preferido": peticion["proveedor"],
        "prompt_version": peticion["version"],
    }
    if isinstance(peticion["vista"], Tier):
        sesion.tier = peticion["vista"]
        return generate_tiered_estimation(sesion, TieredEstimationRequest(**comun), **opciones)
    return generate_session_estimation(
        sesion,
        ConversationTurnRequest(**comun, detail_level=peticion["detalle"], output_format=peticion["vista"]),
        validar_formato=True,
        **opciones,
    )


def enviar(peticion: dict) -> None:
    """Un fallo guarda la peticion en `fallido`, para poder reintentar sin volver a escribirla."""
    estado.fallido = None

    def fallo(error: str, detalle: str = "", reintentar: bool = True) -> None:
        estado.fallido = {"peticion": peticion, "error": error, "detalle": detalle, "reintentar": reintentar}

    sesion = obtener_sesion(estado.sesion_id)
    if sesion is None:
        return fallo("El servidor se reinició y la conversación se ha perdido.", reintentar=False)
    try:
        bloque = asyncio.run(construir_bloque_adjuntos(peticion["archivos"]))
    except ValueError as exc:
        return fallo(f"{exc}.", reintentar=False)
    try:
        resultado = generar(sesion, peticion, bloque)
    except SessionExpiredError:
        return fallo("La conversación se archivó por inactividad.", reintentar=False)
    except SessionBusyError:
        return fallo("Todavía se está preparando la respuesta anterior.")
    except LLMServiceError as exc:
        return fallo("No se ha podido contactar con el servicio de IA.", str(exc))
    except ValueError as exc:
        return fallo("La respuesta llegó en un formato incorrecto y se ha descartado.", str(exc))
    except Exception as exc:  # noqa: BLE001 - un error propio: se dice como tal y no se pierde el mensaje
        # Donde fallo, sin el mensaje de la excepcion: puede llevar datos del usuario.
        ultimo = traceback.extract_tb(exc.__traceback__)[-1]
        logger.error("error_interno", error_type=type(exc).__name__, donde=f"{ultimo.name}:{ultimo.lineno}")
        return fallo("Ha fallado el estimador, no el servicio de IA. Si se repite, es un error del programa.", repr(exc))

    avisos = []
    if bloque.recortado:
        avisos.append("El documento era demasiado largo: solo se ha leído el principio.")
    estado.turnos += [
        {"rol": "user", "texto": peticion["texto"], "archivos": [nombre for nombre, _ in peticion["archivos"]]},
        {
            "rol": "assistant",
            "vista": peticion["vista"],
            "datos": resultado["structured_output"],
            "avisos": avisos,
            "revision": resultado["actor_critic_boss"],
        },
    ]
    estado.ultima = resultado


# --- Ficha --------------------------------------------------------------


def pintar_ficha(memoria: ProjectMetadata) -> None:
    if memoria.esta_vacio():
        st.caption("Aquí irá apareciendo lo que cuentes del proyecto: nombre, equipo, tecnologías, presupuesto, requisitos…")
        return
    if memoria.project_name:
        st.markdown(f"**Proyecto:** {texto_seguro(memoria.project_name)}")
    if memoria.assumed_team_size:
        st.markdown(f"**Equipo:** {memoria.assumed_team_size} personas")
    if memoria.agreed_scope:
        st.markdown(f"**Alcance:** {texto_seguro(memoria.agreed_scope)}")
    if memoria.mentioned_technologies:
        st.markdown(f"**Tecnologías:** {texto_seguro(', '.join(memoria.mentioned_technologies))}")
    if memoria.discarded_technologies:
        st.markdown(f"**Descartadas:** {texto_seguro(', '.join(memoria.discarded_technologies))}")
    lista("Datos y requisitos", memoria.additional_facts)


def editar_ficha(sesion: Session) -> None:
    memoria = sesion.project_metadata_llm
    with st.form("ficha"):
        nombre = st.text_input("Proyecto", memoria.project_name or "")
        equipo = st.number_input("Personas en el equipo (0 = sin definir)", min_value=0, step=1, value=memoria.assumed_team_size or 0)
        alcance = st.text_area("Alcance", memoria.agreed_scope or "", height=80)
        tecnologias = st.text_input("Tecnologías, separadas por comas", ", ".join(memoria.mentioned_technologies))
        hechos = st.text_area("Datos y requisitos, uno por línea", "\n".join(memoria.additional_facts), height=220)
        guardar, cancelar = st.columns(2)
        if guardar.form_submit_button("Guardar", type="primary", width="stretch"):
            try:
                sesion.editar_memoria(nombre, int(equipo), alcance, tecnologias.split(","), hechos.splitlines())
            except SessionBusyError:
                st.error("Espera a que termine la respuesta en curso y vuelve a guardar.")
                return
            estado.editando = False
            st.rerun()
        if cancelar.form_submit_button("Cancelar", width="stretch"):
            estado.editando = False
            st.rerun()


# --- Exportar -----------------------------------------------------------

ETIQUETAS = {
    "total_hours": "Horas", "total_cost_eur": "Coste (€)", "duration_weeks_range": "Semanas", "assumptions": "Supuestos sin confirmar",
    "phases": "Fases", "items": "Tareas", "text": "Explicación", "name": "Nombre", "hours": "Horas", "cost_eur": "Coste (€)",
    "confidence_pct": "Confianza (%)", "components": "Componentes", "notes": "Notas", "technical_risks": "Riesgos técnicos",
    "stack_assumptions": "Supuestos sin confirmar", "uncertainty_drivers": "Qué puede cambiar la estimación",
    "total_hours_range": "Rango de horas", "weeks": "Semanas", "risk_level": "Riesgo", "milestones": "Hitos", "week": "Semana",
    "team_composition": "Equipo", "roles": "Perfiles", "size": "Personas", "blockers": "Posibles bloqueos",
    "headline_cost_range": "Rango de coste (€)", "headline_duration_range": "Semanas", "min_eur": "mínimo", "max_eur": "máximo",
    "duration_basis": "Semanas calculadas con", "min_weeks": "mínimo", "max_weeks": "máximo", "confidence_level": "Confianza", "top_three_risks": "Principales riesgos",
    "go_no_go_recommendation": "Recomendación", "answer": "Respuesta", "optional_extras": "Opcional, no incluido en el total",
    "version": "Versión", "changes": "Qué ha cambiado", "before": "Antes", "after": "Ahora", "delta": "Cambio", "reason": "Motivo",
    "previous_total_hours": "Horas de la versión anterior", "previous_total_cost_eur": "Coste de la versión anterior (€)",
}


def valor_markdown(valor: Any) -> str:
    if isinstance(valor, dict):
        return ", ".join(f"{ETIQUETAS.get(k, k)}: {valor_markdown(v)}" for k, v in valor.items())
    if isinstance(valor, (list, tuple)):
        return "–".join(map(valor_markdown, valor)) if all(isinstance(v, (int, float)) for v in valor) else ", ".join(map(str, valor))
    if isinstance(valor, (int, float)):
        return horas(valor)
    return "—" if valor is None else str(valor).replace("|", "/")


def datos_markdown(datos: dict, vista: OutputFormat | Tier) -> list[str]:
    es_perfil = isinstance(vista, Tier) and "version" in datos  # siempre se muestra, cambie o no la estimacion
    if datos.get("estimate_changed") is False and not es_perfil:
        return ["", datos["answer"], "", "*La estimación no cambia.*"]
    datos = {k: v for k, v in datos.items() if k != "estimate_changed"}
    lineas = []
    for clave, valor in datos.items():
        titulo_campo = ETIQUETAS.get(clave, clave)
        if isinstance(valor, list) and valor and isinstance(valor[0], dict):
            columnas = list(valor[0])
            lineas += ["", f"**{titulo_campo}**", "", "| " + " | ".join(ETIQUETAS.get(c, c) for c in columnas) + " |"]
            lineas += ["|" + "---|" * len(columnas)]
            lineas += ["| " + " | ".join(valor_markdown(fila[c]) for c in columnas) + " |" for fila in valor]
        elif isinstance(valor, list) and valor and isinstance(valor[0], str):
            lineas += ["", f"**{titulo_campo}**", "", *[f"- {v}" for v in valor]]
        elif valor not in ([], None):
            lineas += ["", f"**{titulo_campo}:** {valor_markdown(valor)}"]
    return lineas


def conversacion_markdown(memoria: ProjectMetadata) -> str:
    lineas = ["# Conversación con el estimador", "", f"Descargada el {datetime.now():%d/%m/%Y a las %H:%M}."]
    for turno in estado.turnos:
        if turno["rol"] == "user":
            lineas += ["", "---", "", "## Mensaje", "", turno["texto"]]
            if turno["archivos"]:
                lineas += ["", "Adjuntos: " + ", ".join(turno["archivos"])]
        else:
            lineas += ["", f"## Estimación · {VISTAS[turno['vista']]}", *datos_markdown(turno["datos"], turno["vista"])]
            lineas += [f"\n> {aviso}" for aviso in turno["avisos"]]
            revision = turno["revision"]
            lineas += ["", "Revisión adicional: " + (RESULTADOS_REVISION.get(revision.accepted_by, revision.accepted_by) if revision else "no activada") + "."]
    lineas += [
        "", "---", "", "## Ficha del proyecto al descargar", "",
        f"- Proyecto: {memoria.project_name or '—'}",
        f"- Equipo: {memoria.assumed_team_size or '—'}",
        f"- Alcance: {memoria.agreed_scope or '—'}",
        f"- Tecnologías: {', '.join(memoria.mentioned_technologies) or '—'}",
        f"- Descartadas: {', '.join(memoria.discarded_technologies) or '—'}",
        "- Datos y requisitos:", *[f"  - {hecho}" for hecho in memoria.additional_facts],
    ]
    return "\n".join(lineas) + "\n"


# --- Modo tecnico -------------------------------------------------------


def panel_tecnico(sesion: Session) -> None:
    settings = get_settings()
    st.divider()
    st.subheader("Modo técnico")
    ultima, prompt, memorias, ajustes = st.tabs(["Última llamada", "Prompt enviado", "Comparar memorias", "Ajustes"])
    resultado = estado.ultima
    with ultima:
        if resultado is None:
            st.caption("Todavía no hay ninguna llamada.")
        else:
            coste = resultado["cost_usd"]
            cifras([
                ("Tokens de entrada", numero(resultado["tokens_in"])),
                ("Tokens de salida", numero(resultado["tokens_out"])),
                ("Tiempo", f"{numero(resultado['latency_ms'] / 1000, 1)} s"),
                ("Coste", f"{numero(coste, 4)} USD" if coste is not None else "No disponible"),
            ])
            st.caption(
                f"Modelo {resultado['model']} ({resultado['provider']}) · petición {resultado['request_id']}. "
                "No incluye la llamada que actualiza la ficha."
            )
            if resultado["fallback_used"]:
                st.warning("Respondió el proveedor de respaldo.")
    with prompt:
        if resultado is None:
            st.caption("Todavía no hay ninguna llamada.")
        else:
            st.caption(f"Versión: {resultado['prompt_version']}")
            st.text_area("Instrucciones (system)", resultado["system_prompt"], height=250, disabled=True)
            st.text_area("Mensaje (user)", resultado["user_prompt"], height=150, disabled=True)
    with memorias:
        fuentes = {"llm_extractor": "Extraída por el modelo", "heuristica": "Extraída por reglas"}
        sesion.metadata_source = st.radio(
            "Memoria que se envía al modelo",
            list(fuentes),
            index=list(fuentes).index(sesion.metadata_source),
            format_func=fuentes.get,
            horizontal=True,
            help="Las dos se calculan siempre. La ficha editable muestra la extraída por el modelo.",
        )
        izquierda, derecha = st.columns(2)
        with izquierda:
            st.markdown(f"**{fuentes['llm_extractor']}**")
            st.json(sesion.project_metadata_llm.model_dump())
        with derecha:
            st.markdown(f"**{fuentes['heuristica']}**")
            st.json(sesion.project_metadata_heuristica.model_dump())
    with ajustes:
        con_clave = [p for p, clave in (("anthropic", settings.ANTHROPIC_API_KEY), ("openai", settings.OPENAI_API_KEY)) if clave]
        actual = estado.get("proveedor", settings.LLM_PROVIDER)
        estado.proveedor = st.radio("Proveedor", con_clave, index=con_clave.index(actual), horizontal=True)
        versiones = versiones_disponibles()
        estado.version = st.radio(
            "Instrucciones que recibe el modelo (versión del prompt)",
            versiones,
            index=versiones.index(estado.get("version", DEFAULT_PROMPT_VERSION)),
            format_func=lambda v: f"**{v}** · {VERSIONES_PROMPT.get(v, 'Sin descripción.')}",
        )
        st.caption("Se aplica a todas las vistas a partir del siguiente mensaje.")


# --- Pantalla -----------------------------------------------------------

titulo, interruptor = st.columns([5, 1], vertical_alignment="center")
titulo.title("Estimador de software")
interruptor.toggle("Modo técnico", key="tecnico")

sesion_actual = obtener_sesion(estado.sesion_id)
if sesion_actual is not None:
    estado.copia_ficha = sesion_actual.project_metadata_llm.model_dump()
    estado.copia_versiones = [v.model_dump() for v in sesion_actual.versiones]
columna_chat, columna_ficha = st.columns([2, 1], gap="large")

with columna_chat:
    historial = st.container(height=680)
    if sesion_actual is None:
        st.warning("El servidor se reinició. Puedes seguir con la misma ficha y estimación, pero no recordará los mensajes anteriores.")
        conservar, desde_cero = st.columns(2)
        conservar.button("Seguir con la misma ficha", on_click=recuperar_conversacion, type="primary", width="stretch")
        desde_cero.button("Empezar de cero", on_click=nueva_conversacion, width="stretch")
    elif sesion_actual.archivada:
        st.warning(f"Esta conversación lleva más de {get_settings().SESSION_TTL_HOURS} horas parada y se ha archivado.")
        conservar, desde_cero = st.columns(2)
        conservar.button("Continuar con la misma ficha", on_click=nueva_conversacion, args=(sesion_actual,), type="primary", width="stretch")
        desde_cero.button("Empezar de cero", on_click=nueva_conversacion, width="stretch")
    entrada = st.chat_input(
        "Describe el proyecto o pide un cambio",
        max_chars=2000,
        accept_file="multiple",
        file_type=["pdf", "docx"],
        disabled=sesion_actual is None or sesion_actual.archivada,
        key="entrada",
    )
    col_tipo, col_detalle, col_vista = st.columns(3)
    tipo = col_tipo.selectbox("Tipo de proyecto", list(TIPOS), format_func=TIPOS.get, key="tipo")
    vista = col_vista.selectbox("Cómo lo quieres ver", list(VISTAS), format_func=VISTAS.get, key="vista")
    detalle = col_detalle.selectbox(
        "Detalle",
        list(DETALLES),
        index=1,
        format_func=DETALLES.get,
        key="detalle",
        disabled=isinstance(vista, Tier),
        help="Las vistas para un perfil concreto ya deciden su propio nivel de detalle.",
    )
    with st.expander("Más opciones"):
        revisar = st.checkbox(
            "Revisar la estimación antes de mostrarla",
            key="revisar",
            help="Otro paso del modelo busca errores y los corrige. Tarda y cuesta unas tres veces más.",
        )
        st.caption("Proyectos parecidos que ya hiciste: ayudan a ajustar las horas.")
        referencias = []
        for i in range(int(st.number_input("Cuántos quieres añadir", 0, 5, key="n_referencias"))):
            nombre_ref = st.text_input(f"Proyecto {i + 1}", key=f"ref_nombre_{i}", max_chars=120)
            resumen_ref = st.text_area(f"Qué se hizo en el proyecto {i + 1}", key=f"ref_resumen_{i}", height=70, max_chars=500)
            horas_ref = st.number_input(f"Horas reales del proyecto {i + 1} (0 = no lo sé)", min_value=0, key=f"ref_horas_{i}")
            if nombre_ref.strip() and len(resumen_ref.strip()) >= 10:
                referencias.append(ReferenceProject(name=nombre_ref, summary=resumen_ref, actual_hours=horas_ref or None))
            else:
                st.caption("Faltan el nombre o una descripción de al menos 10 caracteres: no se tendrá en cuenta.")

with columna_ficha:
    st.subheader("Ficha del proyecto")
    if sesion_actual is not None:
        if estado.editando:
            editar_ficha(sesion_actual)
        else:
            if not sesion_actual.memoria_llm_al_dia:
                st.warning("No se pudo actualizar la ficha con tu último mensaje. Revisa si falta algo.")
            if sesion_actual.history.turnos_descartados:
                st.info("La conversación es larga: el estimador ya no recuerda los primeros mensajes. Comprueba que lo importante esté en esta ficha.")
            pintar_ficha(sesion_actual.project_metadata_llm)
            if st.button("✏️ Corregir ficha", disabled=sesion_actual.archivada):
                estado.editando = True
                st.rerun()
        st.caption("Es lo que el estimador recuerda en cada respuesta. Corregirla no tiene coste.")
    if estado.turnos:
        st.download_button(
            "⬇️ Descargar conversación",
            conversacion_markdown(sesion_actual.project_metadata_llm if sesion_actual else ficha_guardada()),
            file_name=f"estimador-{datetime.now():%Y-%m-%d-%H%M}.md",
            mime="text/markdown",
            on_click="ignore",
        )
    with st.popover("Nueva conversación"):
        st.write("Se borrarán de la pantalla la conversación y la ficha actuales.")
        st.button("Sí, empezar de cero", on_click=nueva_conversacion, key="confirmar_nueva")

peticion_nueva = None
if entrada is not None:
    texto = (entrada.text or "").strip()
    if len(texto) < 2 and entrada.files:
        texto = render("attachments", "only_attachment.j2", "v1")
    if len(texto) >= 2:
        peticion_nueva = {
            "texto": texto,
            "archivos": [(a.name, a.getvalue()) for a in entrada.files],
            "tipo": tipo,
            "detalle": detalle,
            "vista": vista,
            "revisar": revisar,
            "referencias": referencias,
            "proveedor": estado.get("proveedor"),
            "version": estado.get("version", DEFAULT_PROMPT_VERSION),
        }

with historial:
    if not estado.turnos and estado.fallido is None and peticion_nueva is None:
        st.markdown("#### Cuéntame qué quieres construir")
        st.markdown(
            "Te daré horas, coste y duración aproximados, y separaré lo que he tenido que suponer. "
            "Después puedes pedir cambios o adjuntar un PDF o Word."
        )
        st.markdown("*Por ejemplo: «Una web para reservar salas de reuniones, con 2 desarrolladores y 30.000 € de presupuesto».*")
        st.caption("Es una orientación generada por IA, no un presupuesto cerrado: revísala antes de comprometerte con un cliente.")
    for turno in estado.turnos:
        pintar_turno(turno)
    if estado.fallido is not None and peticion_nueva is None:
        with st.chat_message("user"):
            st.markdown(texto_seguro(estado.fallido["peticion"]["texto"]))
        st.error(estado.fallido["error"])
        if estado.get("tecnico") and estado.fallido["detalle"]:
            st.code(estado.fallido["detalle"])
        if estado.fallido["reintentar"] and st.button("Reintentar"):
            peticion_nueva = estado.fallido["peticion"]
    if peticion_nueva is not None:
        with st.chat_message("user"):
            st.markdown(texto_seguro(peticion_nueva["texto"]))
        with st.spinner("Preparando y revisando la estimación…" if peticion_nueva["revisar"] else "Preparando la estimación…"):
            enviar(peticion_nueva)
        st.rerun()

if estado.tecnico and sesion_actual is not None:
    panel_tecnico(sesion_actual)
