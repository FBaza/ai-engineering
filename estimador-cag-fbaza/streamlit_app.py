"""Interfaz de producto (Streamlit) para el estimador de software - Sesion 4.

QUE HACE ESTE ARCHIVO
Es la cara visible del proyecto: un formulario con campos tipados
(descripcion, tipo de proyecto, nivel de detalle, formato de salida) que
produce una estimacion generada por el LLM. Sustituye al chat de la
Sesion 3 (textarea libre + historial de conversacion): el espacio de
tareas es acotado (siempre "estimar un proyecto de software"), y un
formulario tipado da mejor producto que un chat para ese caso - ver la
leccion "Del chat a la interfaz de producto" de esta sesion.

COMO SE EJECUTA
    streamlit run streamlit_app.py
(desde la carpeta del proyecto, con el entorno de uv activado: `uv run
streamlit run streamlit_app.py`)

NIVELES DEL EJERCICIO (ver el documento de niveles en
material-lidr/plataforma/sesion-04/02-ejercicio-del-chat-a-la-interfaz-de-producto-niveles.md):
- Nivel 1 (obligatorio): formulario tipado -> EstimationRequest -> estimacion.
- Nivel 2 (bonus del curso): filas opcionales de "proyecto de referencia"
  (reference_projects), controladas por un contador fuera del st.form.
- Nivel 3 (reto propio, heredado de la Sesion 3): panel lateral con el
  prompt renderizado y metricas reales de la ultima llamada (modelo,
  tokens, coste aproximado, latencia, si vino de cache o de un proveedor
  de respaldo); selector de proveedor (Anthropic u OpenAI) sin tocar el
  .env ni reiniciar la app.

QUE NO HACE ESTE ARCHIVO (a proposito)
El wrapper de abstraccion de proveedores, el cache, el logging y el
renderizado de prompts NO estan aqui: viven en app/services/llm_wrapper.py,
app/services/cache_service.py, app/logging_config.py y app/prompts/. Este
archivo solo se encarga de la PANTALLA; toda la logica de "como conseguir
la estimacion" esta en app/services/ y app/prompts/, igual que la usa el
endpoint de FastAPI. Asi evitamos tener la misma logica escrita dos veces.
"""

import asyncio
from pathlib import Path

import streamlit as st

from app.config import get_settings
from app.logging_config import configure_logging
from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import ConversationTurnRequest, DetailLevel, EstimationRequest, OutputFormat, ProjectType, ReferenceProject
from app.schemas.tier import Tier, TieredEstimationRequest
from app.services.attachments import construir_bloque_adjuntos
from app.services.llm_service import (
    DEFAULT_PROMPT_VERSION,
    LLMServiceError,
    generate_estimation_streaming,
    generate_session_estimation,
    generate_tiered_estimation,
)
from app.sessions import SessionBusyError, SessionExpiredError, crear_sesion, obtener_sesion

_PROMPTS_ESTIMATION_DIR = Path(__file__).parent / "app" / "prompts" / "estimation"

# Sin esto, structlog usa su configuracion por defecto y nunca aplica
# APP_ENV (JSON en produccion) ni LOG_LEVEL. Streamlit vuelve a ejecutar
# este archivo entero en cada interaccion, pero volver a llamar a esto no
# hace dano: solo fija la misma configuracion otra vez.
configure_logging()

# --- Configuracion basica de la pagina ---------------------------------
st.set_page_config(page_title="Estimador CAG — Formulario", page_icon="🧮", layout="wide")

st.title("🧮 Estimador de software (CAG)")
st.caption(
    "Describe el proyecto a estimar, elige el tipo, el nivel de detalle y el formato de "
    "salida, y recibe una estimacion de horas, coste y equipo recomendado generada por IA."
)

# --- Textos legibles para los enums (los valores internos son los que usa la API) -----
PROJECT_TYPE_LABELS = {
    ProjectType.MOBILE_APP: "App móvil",
    ProjectType.WEB_SAAS: "Web / SaaS",
    ProjectType.INTERNAL_TOOL: "Herramienta interna",
    ProjectType.DATA_PIPELINE: "Pipeline de datos",
}
DETAIL_LEVEL_LABELS = {
    DetailLevel.SUMMARY: "Resumen (solo totales)",
    DetailLevel.MEDIUM: "Medio (fases o partidas principales)",
    DetailLevel.DETAILED: "Detallado (con asunciones por fase)",
}
OUTPUT_FORMAT_LABELS = {
    OutputFormat.PHASES_TABLE: "Tabla de fases",
    OutputFormat.LINE_ITEMS: "Lista de partidas",
    OutputFormat.NARRATIVE: "Narrativo",
}


# --- Estado de la sesion -------------------------------------------------
# `st.session_state` es la unica parte que sobrevive entre una ejecucion
# del script y la siguiente (Streamlit vuelve a ejecutar todo el archivo
# en cada interaccion del usuario).
if "ultimo_resultado" not in st.session_state:
    st.session_state.ultimo_resultado = None  # dict de EstimationResponse de la ultima llamada DE ESTA PESTAÑA (redisplay propio)

if "ultima_llamada_global" not in st.session_state:
    # Para el panel lateral: la ultima llamada de CUALQUIERA de las dos
    # pestañas (a diferencia de `ultimo_resultado`, que "Peticion unica"
    # usa solo para su propio redisplay y no debe mezclarse con el de la
    # conversacion). Lleva ademas "_origen" para saber de que pestaña vino.
    st.session_state.ultima_llamada_global = None

if "ultimo_prompt" not in st.session_state:
    st.session_state.ultimo_prompt = None  # {"system": ..., "user": ..., "version": ...}

if "proveedor_elegido" not in st.session_state:
    # Proveedor que se usara como PRINCIPAL en la proxima llamada (extra
    # del Nivel 3). Empieza con el que diga el .env (LLM_PROVIDER), pero el
    # usuario puede cambiarlo desde el panel lateral sin tocar el .env ni
    # reiniciar la aplicacion - util para comparar Anthropic y OpenAI.
    st.session_state.proveedor_elegido = get_settings().LLM_PROVIDER

if "prompt_version_elegida" not in st.session_state:
    # Version de plantilla de prompt (Nivel 2, bonus): permite comparar
    # v1/v2 sin tocar codigo, igual que el selector de proveedor de arriba.
    st.session_state.prompt_version_elegida = DEFAULT_PROMPT_VERSION

if "n_reference_projects" not in st.session_state:
    # Cuantas filas de "proyecto de referencia" (Nivel 2, bonus) se muestran
    # en el formulario. Vive FUERA del st.form: un st.form no vuelve a
    # ejecutar el script hasta que se pulsa el boton de envio, asi que un
    # numero de filas dinamico (anadir/quitar) no puede controlarse desde
    # dentro del formulario mismo.
    st.session_state.n_reference_projects = 0

if "n_reference_projects_conv" not in st.session_state:
    # Mismo patron que arriba, pero para "Conversacion con memoria": contador
    # SEPARADO (no se reutiliza n_reference_projects) porque las claves de
    # widget de Streamlit son unicas para toda la app, no por pestaña - las
    # dos pestañas conviven en el mismo DOM. Hueco real hallado al auditar
    # las dos pestañas (2026-12-20): reference_projects existia en
    # TieredEstimationRequest/EstimationRequest pero no tenia UI aqui.
    st.session_state.n_reference_projects_conv = 0

if "sesion_activa_id" not in st.session_state:
    # Sesion 5: sesion conversacional creada al cargar la pagina (Paso 6 del
    # enunciado). Vive en el backend (app/sessions.py, diccionario en
    # memoria del proceso); aqui solo se guarda el identificador.
    st.session_state.sesion_activa_id = crear_sesion().session_id

if "historial_conversacion" not in st.session_state:
    # Copia LOCAL (solo para pintar la pantalla) de los turnos ya mostrados.
    # El historial real para el LLM (con ventana deslizante) vive en el
    # backend, en session.history - esto es solo la vista.
    st.session_state.historial_conversacion = []  # list[{"role": ..., "content": ...}]

if "conv_ultimo_project_type" not in st.session_state:
    # D-050: el formulario de conversacion usa `clear_on_submit=True` para
    # limpiar el cuadro de texto en cada turno, pero eso TAMBIEN reseteaba
    # los desplegables (Tipo de proyecto/Nivel de detalle/Formato de salida)
    # a su primera opcion - no tiene sentido que cambien solos turno a turno
    # de la MISMA conversacion. Se guarda aqui el ultimo valor elegido y se
    # usa como `index=` del desplegable, que si sobrevive al clear_on_submit.
    st.session_state.conv_ultimo_project_type = ProjectType.WEB_SAAS
    st.session_state.conv_ultimo_detail_level = DetailLevel.MEDIUM
    st.session_state.conv_ultimo_output_format = OutputFormat.PHASES_TABLE

if "sesion_expirada" not in st.session_state:
    # Politica 2 ("cuando olvidar", ver app/sessions.py): True cuando la
    # ultima llamada detecto que la sesion activa lleva mas de
    # SESSION_TTL_HOURS sin actividad (SessionExpiredError).
    st.session_state.sesion_expirada = False


# --- Panel lateral (Nivel 3): contexto y metricas de la pestaña "Petición única" ---
with st.sidebar:
    st.header("🔍 Contexto y métricas")
    st.caption(
        "Las métricas y el prompt renderizado de abajo reflejan la **última llamada, en cualquiera de las dos pestañas**."
    )

    settings = get_settings()

    # EXTRA del Nivel 3: selector de proveedor. Solo se ofrecen las
    # opciones que tengan clave de API configurada.
    proveedores_con_clave = [
        p for p, clave in [("anthropic", settings.ANTHROPIC_API_KEY), ("openai", settings.OPENAI_API_KEY)] if clave
    ]
    if len(proveedores_con_clave) > 1:
        st.session_state.proveedor_elegido = st.radio(
            "Proveedor para la próxima llamada",
            options=proveedores_con_clave,
            index=proveedores_con_clave.index(st.session_state.proveedor_elegido)
            if st.session_state.proveedor_elegido in proveedores_con_clave
            else 0,
            help="Cambia qué proveedor se usa primero, sin tocar el .env ni reiniciar la app.",
        )
    else:
        st.markdown(f"**Proveedor configurado:** `{settings.LLM_PROVIDER}`")
        st.caption(
            "El selector aparecerá aquí en cuanto haya una segunda clave de API "
            "configurada (ANTHROPIC_API_KEY y OPENAI_API_KEY a la vez)."
        )

    versiones_disponibles = sorted(p.name for p in _PROMPTS_ESTIMATION_DIR.iterdir() if p.is_dir())
    if len(versiones_disponibles) > 1:
        st.session_state.prompt_version_elegida = st.radio(
            "Versión de prompt",
            options=versiones_disponibles,
            index=versiones_disponibles.index(st.session_state.prompt_version_elegida)
            if st.session_state.prompt_version_elegida in versiones_disponibles
            else 0,
            help="Qué carpeta de app/prompts/estimation/ usar para renderizar el prompt.",
        )

    with st.expander("Prompt renderizado (última llamada, en cualquiera de las dos pestañas)"):
        if st.session_state.ultimo_prompt is None:
            st.caption("Todavía no se ha generado ninguna estimación.")
        else:
            st.caption(f"Versión de plantilla: `{st.session_state.ultimo_prompt['version']}`")
            st.text_area("system", value=st.session_state.ultimo_prompt["system"], height=200, disabled=True)
            st.text_area("user", value=st.session_state.ultimo_prompt["user"], height=120, disabled=True)

    st.subheader("📊 Última llamada")
    ultima = st.session_state.ultima_llamada_global
    if ultima is None:
        st.info("Todavía no se ha hecho ninguna llamada. Rellena el formulario para empezar.")
    else:
        st.caption(f"Origen: **{ultima.get('_origen', 'Petición única')}**")
        st.caption(f"ID de petición (hilo de correlación en logs): `{ultima.get('request_id', '—')}`")
        columna_1, columna_2 = st.columns(2)
        with columna_1:
            st.metric("Modelo", ultima.get("model", "—"))
            st.metric("Tokens entrada", ultima.get("tokens_in", "—"))
        with columna_2:
            st.metric("Latencia", f"{ultima.get('latency_ms', 0):.0f} ms" if ultima.get("latency_ms") else "—")
            st.metric("Tokens salida", ultima.get("tokens_out", "—"))

        coste = ultima.get("cost_usd")
        st.metric("Coste aproximado", f"${coste:.6f}" if coste is not None else "No disponible")

        etiquetas = []
        if ultima.get("cache_hit"):
            etiquetas.append("⚡ Desde caché (no se llamó al LLM)")
        if ultima.get("fallback_used"):
            etiquetas.append("↪️ Proveedor de respaldo (fallback)")
        for etiqueta in etiquetas:
            # if/else normal, no un operador ternario de una sola linea
            # (ver fix de la Sesion 3: un ternario "suelto" aqui activa las
            # magic commands de Streamlit y muestra el objeto interno).
            if "respaldo" in etiqueta:
                st.warning(etiqueta)
            else:
                st.success(etiqueta)


# --- Pestañas: petición única (Sesión 4) vs conversación con memoria (Sesión 5) ---
# Tier (L3) y Actor-Critic-Boss (L5) viven DENTRO de "Conversación con memoria" (D-049):
# no son un modo de sesión distinto, son dos ejes mas sobre la MISMA conversación
# (memoria + historial) — tener una pestaña aparte las aislaba del hilo de chat,
# ver conversación previa a D-049 para el porqué.
tab_unica, tab_conversacion = st.tabs(["📝 Petición única", "💬 Conversación con memoria"])

with tab_unica:
    # --- Control fuera del formulario (Nivel 2, bonus: proyectos de referencia) ---
    # st.number_input con `key` reacciona de inmediato (fuera de un st.form, cada
    # interaccion relanza el script), por eso decide aqui cuantas filas pintar
    # DENTRO del formulario, en vez de tener un boton "anadir fila" dentro de el
    # (que no reaccionaria hasta el envio). Dentro de un expander colapsado por
    # defecto: es un extra opcional, no debe ocupar sitio en el formulario minimo.
    with st.expander("➕ Añadir proyecto de referencia (opcional)"):
        st.number_input(
            "Cuántos quieres añadir",
            min_value=0,
            max_value=5,
            key="n_reference_projects",
            help="Proyectos similares ya ejecutados, con horas reales si las conoces. El LLM los usa como referencia real, además de los ejemplos del prompt.",
        )

    # --- Formulario tipado (Nivel 1) ------------------------------------------
    with st.form("estimation_form"):
        description = st.text_area(
            "Descripción del proyecto",
            placeholder="Describe el proyecto a estimar: qué necesita el cliente, alcance, restricciones conocidas...",
            height=150,
            max_chars=2000,
        )
        columna_a, columna_b, columna_c = st.columns(3)
        with columna_a:
            project_type = st.selectbox(
                "Tipo de proyecto", options=list(ProjectType), format_func=lambda v: PROJECT_TYPE_LABELS[v]
            )
        with columna_b:
            detail_level = st.selectbox(
                "Nivel de detalle", options=list(DetailLevel), format_func=lambda v: DETAIL_LEVEL_LABELS[v]
            )
        with columna_c:
            output_format = st.selectbox(
                "Formato de salida", options=list(OutputFormat), format_func=lambda v: OUTPUT_FORMAT_LABELS[v]
            )

        # Una fila de campos por proyecto de referencia pedido arriba. Una fila
        # sin nombre o con un resumen demasiado corto (ver ReferenceProject.summary,
        # min_length=10) se descarta en silencio al enviar, no da error: es mas
        # sencillo que validar a medias un formulario que ya se envio.
        reference_projects_input: list[ReferenceProject] = []
        if st.session_state.n_reference_projects:
            st.markdown("**Proyectos de referencia**")
            for indice in range(st.session_state.n_reference_projects):
                columna_nombre, columna_horas = st.columns([3, 1])
                with columna_nombre:
                    ref_nombre = st.text_input(f"Nombre del proyecto {indice + 1}", key=f"ref_nombre_{indice}")
                with columna_horas:
                    ref_horas = st.number_input(
                        f"Horas reales {indice + 1}", min_value=0.0, step=1.0, key=f"ref_horas_{indice}"
                    )
                ref_resumen = st.text_area(f"Qué se hizo {indice + 1}", key=f"ref_resumen_{indice}", height=70)
                if ref_nombre.strip() and len(ref_resumen.strip()) >= 10:
                    reference_projects_input.append(
                        ReferenceProject(name=ref_nombre, summary=ref_resumen, actual_hours=ref_horas or None)
                    )

        enviado = st.form_submit_button("Generar estimación")

    if enviado:
        if len(description.strip()) < 20:
            st.error("La descripción debe tener al menos 20 caracteres.")
        else:
            request = EstimationRequest(
                description=description,
                project_type=project_type,
                detail_level=detail_level,
                output_format=output_format,
                reference_projects=reference_projects_input or None,
            )
            # Renderizado aparte, solo para poder mostrarlo en el panel lateral
            # (generate_estimation_streaming lo vuelve a renderizar por dentro;
            # es una operacion en memoria, sin coste real frente a la llamada
            # al LLM que viene despues).
            version_elegida = st.session_state.prompt_version_elegida
            system_prompt, user_prompt = render_estimation_prompt(request, version=version_elegida)
            st.session_state.ultimo_prompt = {"system": system_prompt, "user": user_prompt, "version": version_elegida}

            st.subheader("Resultado")
            try:
                generador, metadatos = generate_estimation_streaming(
                    request, proveedor_preferido=st.session_state.proveedor_elegido, prompt_version=version_elegida
                )
                st.write_stream(generador)
            except LLMServiceError as exc:
                st.error(f"⚠️ No se pudo generar la estimación: {exc}")
                metadatos = {}

            if metadatos:
                st.session_state.ultimo_resultado = metadatos
                st.session_state.ultima_llamada_global = {**metadatos, "_origen": "📝 Petición única"}
                # Para que el panel lateral (dibujado antes de tener estas
                # metricas) se actualice ya, sin esperar a la siguiente
                # interaccion.
                st.rerun()
    elif st.session_state.ultimo_resultado is not None:
        st.subheader("Resultado")
        st.markdown(st.session_state.ultimo_resultado["text"])


MODO_RESPUESTA_LABELS = {
    "libre": "Texto libre",
    "validado": "Estructurado y validado (según el formato elegido)",
    "tier": "Por tier (perfil de usuario)",
}
TIER_LABELS = {
    Tier.DEVELOPER: "👩‍💻 Developer — desglose técnico por componente",
    Tier.PM: "🗂️ PM — fases, hitos y equipo",
    Tier.EXECUTIVE: "📊 Executive — cifras agregadas y recomendación",
}
ACB_ACCEPTED_BY_LABELS = {
    "critic_clean": "✅ Aceptado sin problemas por el Critic en la primera pasada.",
    "boss_accept": "✅ Aceptado por el Boss tras revisión.",
    "boss_synthesize": "🛠️ Corregido por el Boss (versión completa reescrita, sin reiterar con el Actor).",
    "max_iterations_reached": "⏱️ Presupuesto de iteraciones agotado: se acepta la mejor versión disponible.",
}


def _pintar_traza_acb(traza) -> None:
    st.caption(
        f"**Actor-Critic-Boss**: {traza.iterations_used} iteración(es). "
        f"{ACB_ACCEPTED_BY_LABELS.get(traza.accepted_by, traza.accepted_by)}"
    )
    with st.expander("Traza de la revisión (Critic/Boss por iteración)"):
        for paso in traza.trace:
            st.markdown(f"**Iteración {paso.iteration}** — decisión del Boss: `{paso.boss_action}`")
            if paso.critic_issues:
                for issue in paso.critic_issues:
                    st.markdown(f"- {issue}")
            else:
                st.caption("Sin problemas detectados por el Critic.")


# --- Renderizado legible de Tier/Estructurado (D-050, BACKLOG) -----------
# Hasta ahora se pintaba como st.json() crudo. Una funcion por schema
# (tabla para listas de componentes/fases/partidas, vinetas para
# riesgos/asunciones/bloqueantes, metricas para los totales/rangos); el
# JSON crudo queda como vista secundaria en un expander, no como vista
# principal.
def _pintar_developer_estimate(data: dict) -> None:
    if data.get("components"):
        st.table(data["components"])
    rango = data.get("total_hours_range")
    if rango:
        st.markdown(f"**Horas totales (rango):** {rango[0]:g}–{rango[1]:g} h")
    for campo, titulo in [
        ("technical_risks", "⚠️ Riesgos técnicos"),
        ("stack_assumptions", "🧱 Asunciones de stack"),
        ("uncertainty_drivers", "❓ Factores de incertidumbre"),
    ]:
        if data.get(campo):
            st.markdown(f"**{titulo}**")
            for item in data[campo]:
                st.markdown(f"- {item}")


def _pintar_pm_estimate(data: dict) -> None:
    if data.get("phases"):
        st.markdown("**Fases**")
        st.table(data["phases"])
    if data.get("milestones"):
        st.markdown("**Hitos**")
        st.table(data["milestones"])
    equipo = data.get("team_composition") or {}
    if equipo:
        st.markdown(f"**Equipo:** {', '.join(equipo.get('roles', []))} — {equipo.get('size', 0):g} FTE")
    rango = data.get("duration_weeks_range")
    if rango:
        st.markdown(f"**Duración (rango):** {rango[0]:g}–{rango[1]:g} semanas")
    if data.get("blockers"):
        st.markdown("**🚧 Bloqueantes**")
        for item in data["blockers"]:
            st.markdown(f"- {item}")


def _pintar_executive_estimate(data: dict) -> None:
    coste = data.get("headline_cost_range") or {}
    duracion = data.get("headline_duration_range") or {}
    columna_coste, columna_duracion, columna_confianza = st.columns(3)
    with columna_coste:
        st.metric("Coste estimado", f"{coste.get('min_eur', 0):,.0f}–{coste.get('max_eur', 0):,.0f} €")
    with columna_duracion:
        st.metric("Duración estimada", f"{duracion.get('min_weeks', 0):g}–{duracion.get('max_weeks', 0):g} sem.")
    with columna_confianza:
        st.metric("Confianza", data.get("confidence_level", "—").upper())
    if data.get("top_three_risks"):
        st.markdown("**⚠️ Top 3 riesgos**")
        for item in data["top_three_risks"]:
            st.markdown(f"- {item}")
    recomendacion = data.get("go_no_go_recommendation")
    if recomendacion:
        st.info(f"**Recomendación:** {recomendacion}")


def _pintar_phases_table_estimate(data: dict) -> None:
    if data.get("phases"):
        st.table(data["phases"])
    st.markdown(f"**Total:** {data.get('total_hours', 0):g} h — ${data.get('total_cost_usd', 0):,.2f}")


def _pintar_line_items_estimate(data: dict) -> None:
    if data.get("items"):
        st.table(data["items"])
    st.markdown(f"**Total:** {data.get('total_hours', 0):g} h — ${data.get('total_cost_usd', 0):,.2f}")


_RENDERERS_POR_TIER = {
    "developer": _pintar_developer_estimate,
    "pm": _pintar_pm_estimate,
    "executive": _pintar_executive_estimate,
}
_RENDERERS_POR_OUTPUT_FORMAT = {
    OutputFormat.PHASES_TABLE: _pintar_phases_table_estimate,
    OutputFormat.LINE_ITEMS: _pintar_line_items_estimate,
    OutputFormat.NARRATIVE: lambda data: st.markdown(data.get("text", "")),
}


def _pintar_structured_output(
    structured_output: dict, *, tier: str | None, output_format: OutputFormat | None
) -> None:
    render_fn = None
    if tier is not None:
        render_fn = _RENDERERS_POR_TIER.get(tier)
    elif output_format is not None:
        render_fn = _RENDERERS_POR_OUTPUT_FORMAT.get(output_format)

    if render_fn is not None:
        render_fn(structured_output)
    else:
        st.json(structured_output)

    with st.expander("Ver JSON"):
        st.json(structured_output)


with tab_conversacion:
    st.caption(
        "Sesión 5: la conversación mantiene memoria entre turnos (`project_metadata`) e historial con "
        "ventana deslizante, y acepta adjuntos (PDF/Word) como contexto adicional."
    )
    st.caption(
        "⚠️ Cada turno hace **2 llamadas al LLM como mínimo** (la estimación + la extracción de memoria "
        "con LLM, que corre siempre en paralelo a la heurística para poder compararlas). "
        "Estructurado/validado y Actor-Critic-Boss (si los activas) añaden más — ver el panel de la izquierda."
    )

    columna_chat, columna_memoria = st.columns([2, 1])

    def _pintar_metadata(metadata, titulo: str) -> None:
        st.markdown(f"**{titulo}**")
        if metadata.esta_vacio():
            st.caption("Sin hechos detectados todavía.")
            return
        if metadata.project_name:
            st.markdown(f"- **Proyecto:** {metadata.project_name}")
        if metadata.assumed_team_size:
            st.markdown(f"- **Equipo:** {metadata.assumed_team_size} personas")
        if metadata.mentioned_technologies:
            st.markdown(f"- **Tecnologías:** {', '.join(metadata.mentioned_technologies)}")
        if metadata.discarded_technologies:
            st.markdown(f"- **Descartadas:** {', '.join(metadata.discarded_technologies)}")
        if metadata.agreed_scope:
            st.markdown(f"- **Alcance:** {metadata.agreed_scope}")
        if metadata.additional_facts:
            st.markdown("- **Otros hechos:**")
            for hecho in metadata.additional_facts:
                st.markdown(f"  - {hecho}")

    with columna_memoria:
        # orden invertido a peticion del usuario (2026-12-20): "Formato de
        # este turno" primero, "Memoria del proyecto" despues. `sesion_actual`
        # se calcula ya aqui arriba porque ambas secciones lo usan.
        sesion_actual = obtener_sesion(st.session_state.sesion_activa_id)

        st.subheader("⚙️ Formato de este turno")
        modo_respuesta = st.radio(
            "Modo de respuesta",
            options=["libre", "validado", "tier"],
            format_func=lambda v: MODO_RESPUESTA_LABELS[v],
            key="modo_respuesta_elegido",
            help=(
                "Texto libre: como hasta ahora, sin validar. Estructurado y validado (D-049, revive D-041/D-042): "
                "fuerza y valida un schema según el formato de salida elegido, con reintento si el LLM se equivoca. "
                "Por tier: la estructura cambia según el perfil de usuario (developer/pm/executive), no por formato."
            ),
        )

        if modo_respuesta == "tier":
            tier_elegido = st.radio(
                "Tier (perfil de usuario)",
                options=list(Tier),
                format_func=lambda v: TIER_LABELS[v],
                index=list(Tier).index(sesion_actual.tier) if sesion_actual else 0,
                help="Vive en la sesión, no en cada petición (anti-patrón 1 de la lección: el tier no debe ser un parámetro libre del cliente).",
            )
            if sesion_actual is not None and tier_elegido != sesion_actual.tier:
                sesion_actual.tier = tier_elegido

        aplicar_acb = st.checkbox(
            "Aplicar revisión Actor-Critic-Boss",
            value=False,
            key="aplicar_acb_checkbox",
            help=(
                "Independiente del modo de respuesta de arriba (D-049): funciona con texto libre, estructurado o "
                f"por tier. Genera, revisa y corrige hasta {get_settings().ACTOR_CRITIC_MAX_ITERATIONS} veces antes "
                "de aceptar la mejor versión disponible. Triplica como mínimo las llamadas al LLM — actívalo solo "
                "cuando el coste de una estimación mal hecha lo justifique."
            ),
        )

        st.divider()
        st.subheader("🧠 Memoria del proyecto")

        fuentes = ["heuristica", "llm_extractor"]
        etiquetas_fuente = {"heuristica": "Heurística (regex, coste 0)", "llm_extractor": "LLM extractor (2ª llamada)"}
        fuente_elegida = st.radio(
            "Qué memoria dirige la conversación",
            options=fuentes,
            format_func=lambda v: etiquetas_fuente[v],
            index=fuentes.index(sesion_actual.metadata_source) if sesion_actual else 0,
            help="Las dos memorias se calculan siempre; esto solo decide cuál de las dos ve el LLM al generar la estimación.",
        )
        if sesion_actual is not None and fuente_elegida != sesion_actual.metadata_source:
            sesion_actual.metadata_source = fuente_elegida

        if sesion_actual is None:
            st.caption("Todavía no se ha detectado ningún hecho sobre el proyecto.")
        else:
            activa = sesion_actual.metadata_source
            _pintar_metadata(
                sesion_actual.project_metadata_heuristica,
                "🟢 Heurística (activa)" if activa == "heuristica" else "⚪ Heurística (sombra)",
            )
            st.divider()
            _pintar_metadata(
                sesion_actual.project_metadata_llm,
                "🟢 LLM extractor (activa)" if activa == "llm_extractor" else "⚪ LLM extractor (sombra)",
            )
            if not sesion_actual.memoria_llm_al_dia:
                st.warning("La memoria del LLM no se pudo actualizar en el último turno: puede faltarle lo que acabas de decir.")

        if st.button("🔄 Nueva conversación"):
            st.session_state.sesion_activa_id = crear_sesion().session_id
            st.session_state.historial_conversacion = []
            st.rerun()

    with columna_chat:
        if st.session_state.get("sesion_expirada"):
            # Politica 2 ("cuando olvidar"): la sesion lleva mas de
            # SESSION_TTL_HOURS sin actividad. No se reanuda en silencio -
            # se ofrecen las dos opciones de la leccion (reset explicito o
            # heredar memoria), igual que describe SessionExpiredError.
            st.warning(
                "⏳ Esta conversación lleva más de "
                f"{get_settings().SESSION_TTL_HOURS}h sin actividad y se ha archivado. "
                "Elige cómo continuar:"
            )
            columna_cero, columna_heredar = st.columns(2)
            with columna_cero:
                if st.button("🆕 Empezar de cero"):
                    st.session_state.sesion_activa_id = crear_sesion().session_id
                    st.session_state.historial_conversacion = []
                    st.session_state.sesion_expirada = False
                    st.rerun()
            with columna_heredar:
                if st.button("🧠 Nueva sesión heredando memoria"):
                    sesion_vieja = obtener_sesion(st.session_state.sesion_activa_id)
                    st.session_state.sesion_activa_id = crear_sesion(heredar_metadata_de=sesion_vieja).session_id
                    st.session_state.historial_conversacion = []
                    st.session_state.sesion_expirada = False
                    st.rerun()
            st.stop()

        with st.expander("➕ Añadir proyecto de referencia (opcional)"):
            st.number_input(
                "Cuántos quieres añadir",
                min_value=0,
                max_value=5,
                key="n_reference_projects_conv",
                help="Proyectos similares ya ejecutados, con horas reales si las conoces. El LLM los usa como referencia real para este turno, además de los ejemplos del prompt.",
            )

        with st.form("conversation_form", clear_on_submit=True):
            transcript_input = st.text_area(
                "Mensaje o transcripción de este turno",
                placeholder="Ej.: 'El proyecto se llama BookFlow, equipo de 3 personas, usamos React y PostgreSQL.'",
                height=120,
                max_chars=2000,
            )
            if modo_respuesta == "tier":
                conv_project_type = st.selectbox(
                    "Tipo de proyecto",
                    options=list(ProjectType),
                    format_func=lambda v: PROJECT_TYPE_LABELS[v],
                    index=list(ProjectType).index(st.session_state.conv_ultimo_project_type),
                    key="conv_project_type",
                )
                conv_detail_level = None
                conv_output_format = None
            else:
                columna_tipo, columna_detalle, columna_formato = st.columns(3)
                with columna_tipo:
                    conv_project_type = st.selectbox(
                        "Tipo de proyecto",
                        options=list(ProjectType),
                        format_func=lambda v: PROJECT_TYPE_LABELS[v],
                        index=list(ProjectType).index(st.session_state.conv_ultimo_project_type),
                        key="conv_project_type",
                    )
                with columna_detalle:
                    conv_detail_level = st.selectbox(
                        "Nivel de detalle",
                        options=list(DetailLevel),
                        format_func=lambda v: DETAIL_LEVEL_LABELS[v],
                        index=list(DetailLevel).index(st.session_state.conv_ultimo_detail_level),
                        key="conv_detail_level",
                    )
                with columna_formato:
                    conv_output_format = st.selectbox(
                        "Formato de salida",
                        options=list(OutputFormat),
                        format_func=lambda v: OUTPUT_FORMAT_LABELS[v],
                        index=list(OutputFormat).index(st.session_state.conv_ultimo_output_format),
                        key="conv_output_format",
                        help="Con 'Estructurado y validado' arriba, este formato decide también el schema que se valida."
                        if modo_respuesta == "validado"
                        else None,
                    )

            # Proyectos de referencia (Nivel 2, bonus de la Sesion 4, D-040) -
            # mismo patron que "Peticion unica", con claves de widget propias
            # (conv_ref_...) para no chocar con las de esa otra pestaña.
            conv_reference_projects_input: list[ReferenceProject] = []
            if st.session_state.n_reference_projects_conv:
                st.markdown("**Proyectos de referencia**")
                for indice in range(st.session_state.n_reference_projects_conv):
                    columna_nombre, columna_horas = st.columns([3, 1])
                    with columna_nombre:
                        conv_ref_nombre = st.text_input(
                            f"Nombre del proyecto {indice + 1}", key=f"conv_ref_nombre_{indice}"
                        )
                    with columna_horas:
                        conv_ref_horas = st.number_input(
                            f"Horas reales {indice + 1}", min_value=0.0, step=1.0, key=f"conv_ref_horas_{indice}"
                        )
                    conv_ref_resumen = st.text_area(
                        f"Qué se hizo {indice + 1}", key=f"conv_ref_resumen_{indice}", height=70
                    )
                    if conv_ref_nombre.strip() and len(conv_ref_resumen.strip()) >= 10:
                        conv_reference_projects_input.append(
                            ReferenceProject(
                                name=conv_ref_nombre, summary=conv_ref_resumen, actual_hours=conv_ref_horas or None
                            )
                        )

            adjuntos_subidos = st.file_uploader(
                "Adjuntos (opcional): PDF o Word",
                type=["pdf", "docx"],
                accept_multiple_files=True,
                help="El texto se extrae en local (Camino B, ver README) y se añade como contexto adicional.",
            )
            enviar_turno = st.form_submit_button("Enviar")

        # Contenedor de altura fija con scroll propio (desde Streamlit 1.31+),
        # DEBAJO del formulario (invertido a peticion del usuario, 2026-12-20:
        # "arriba parametros y mensaje, debajo la respuesta" resulta mas
        # intuitivo que el chat clasico con el formulario al final). Sin
        # altura fija, el historial crecia sin limite y arrastraba hacia
        # abajo el panel de parametros, obligando a scroll de pagina entera.
        # `historial_container` se reutiliza mas abajo para pintar el turno
        # del usuario ANTES de llamar al LLM, en el mismo sitio donde
        # aparecera tras el rerun.
        historial_container = st.container(height=450)
        with historial_container:
            for turno in st.session_state.historial_conversacion:
                with st.chat_message(turno["role"]):
                    if turno.get("structured_output") is not None:
                        _pintar_structured_output(
                            turno["structured_output"],
                            tier=turno.get("tier"),
                            output_format=turno.get("output_format"),
                        )
                    else:
                        st.markdown(turno["content"])
                    for aviso in turno.get("avisos", []):
                        st.warning(aviso)
                    if turno.get("acb_trace") is not None:
                        _pintar_traza_acb(turno["acb_trace"])

        if enviar_turno:
            # Recordar lo elegido para que el PROXIMO turno arranque con los
            # mismos valores (D-050) - independiente de si este turno acaba
            # bien, mal o con el mensaje vacio: el usuario ya los eligio.
            st.session_state.conv_ultimo_project_type = conv_project_type
            if conv_detail_level is not None:
                st.session_state.conv_ultimo_detail_level = conv_detail_level
            if conv_output_format is not None:
                st.session_state.conv_ultimo_output_format = conv_output_format

            if len(transcript_input.strip()) < 2:
                st.error("Escribe un mensaje para este turno.")
            else:
                # Mostrar el turno del usuario YA, antes de llamar al LLM: el
                # formulario se vacia al instante (clear_on_submit=True) pero
                # historial_conversacion no se actualiza hasta el final de
                # este bloque (mas abajo) - sin este render inmediato, durante
                # la espera (30-60s con Actor-Critic-Boss) no habia ninguna
                # confirmacion visual de que el mensaje se habia enviado,
                # dando la sensacion de que se perdia. Hallado por el usuario
                # verificando esta misma pantalla en vivo (2026-12-20). Mismo
                # `historial_container` que el bucle de arriba, para que
                # aparezca dentro de la caja con scroll, no debajo del
                # formulario.
                with historial_container, st.chat_message("user"):
                    st.markdown(transcript_input)

                sesion_actual = obtener_sesion(st.session_state.sesion_activa_id)
                if sesion_actual is None:
                    # Defensivo: el id guardado en session_state ya no existe
                    # en el diccionario en memoria del backend (p. ej. tras un
                    # reload de Streamlit en desarrollo, o un reinicio del
                    # proceso) - el panel de memoria mas abajo ya contempla
                    # este caso (`if sesion_actual is None`), pero aqui
                    # faltaba: antes crasheaba con un AttributeError al llamar
                    # a generate_session_estimation()/generate_tiered_estimation()
                    # con session=None (hallado en vivo probando esta pantalla,
                    # 2026-12-20). Se recrea una sesion nueva en vez de
                    # reventar - se pierde la memoria/historial previos de
                    # ESTA conversacion (se avisa), pero el turno que el
                    # usuario acaba de escribir no se pierde.
                    st.warning(
                        "⚠️ La sesión anterior ya no existe en el backend (reinicio o recarga del servidor). "
                        "Se ha creado una sesión nueva: la memoria y el historial previos de esta conversación se han perdido."
                    )
                    sesion_actual = crear_sesion()
                    st.session_state.sesion_activa_id = sesion_actual.session_id
                    st.session_state.historial_conversacion = []
                adjuntos_leidos = [(archivo.name, archivo.getvalue()) for archivo in (adjuntos_subidos or [])]
                try:
                    bloque_adjuntos = asyncio.run(construir_bloque_adjuntos(adjuntos_leidos))
                except ValueError as exc:
                    st.error(f"⚠️ No se pudo leer un adjunto: {exc}")
                    bloque_adjuntos = None

                if bloque_adjuntos is not None:
                    texto_spinner = "Generando, revisando y corrigiendo (Actor-Critic-Boss)..." if aplicar_acb else "Generando estimación..."
                    try:
                        with st.spinner(texto_spinner):
                            if modo_respuesta == "tier":
                                request_turno = TieredEstimationRequest(
                                    description=transcript_input,
                                    attachments_text=bloque_adjuntos.texto,
                                    project_type=conv_project_type,
                                    reference_projects=conv_reference_projects_input or None,
                                )
                                resultado_turno = generate_tiered_estimation(
                                    sesion_actual,
                                    request_turno,
                                    apply_actor_critic_boss=aplicar_acb,
                                    proveedor_preferido=st.session_state.proveedor_elegido,
                                )
                                contenido_mostrado = None  # se pinta como JSON (structured_output), no como texto
                            else:
                                request_turno = ConversationTurnRequest(
                                    description=transcript_input,
                                    attachments_text=bloque_adjuntos.texto,
                                    project_type=conv_project_type,
                                    detail_level=conv_detail_level,
                                    output_format=conv_output_format,
                                    reference_projects=conv_reference_projects_input or None,
                                )
                                resultado_turno = generate_session_estimation(
                                    sesion_actual,
                                    request_turno,
                                    prompt_version=st.session_state.prompt_version_elegida,
                                    validar_formato=(modo_respuesta == "validado"),
                                    apply_actor_critic_boss=aplicar_acb,
                                    proveedor_preferido=st.session_state.proveedor_elegido,
                                )
                                contenido_mostrado = resultado_turno["text"]

                        avisos = []
                        if bloque_adjuntos.recortado:
                            avisos.append("Los adjuntos eran demasiado largos: solo se ha leído el principio.")
                        if resultado_turno.get("truncated"):
                            avisos.append("La respuesta está cortada: llegó a la longitud máxima.")
                        st.session_state.historial_conversacion.append({"role": "user", "content": transcript_input})
                        st.session_state.historial_conversacion.append(
                            {
                                "role": "assistant",
                                "content": contenido_mostrado,
                                "avisos": avisos,
                                "structured_output": resultado_turno.get("structured_output"),
                                "acb_trace": resultado_turno.get("actor_critic_boss"),
                                "tier": resultado_turno.get("tier"),
                                "output_format": conv_output_format if modo_respuesta == "validado" else None,
                            }
                        )
                        origen = f"💬 Conversación — {MODO_RESPUESTA_LABELS[modo_respuesta]}"
                        if aplicar_acb:
                            origen += " + Actor-Critic-Boss"
                        st.session_state.ultima_llamada_global = {**resultado_turno, "_origen": origen}
                        # Mismo panel "Prompt renderizado" que ya usaba Peticion
                        # unica (antes quedaba vacio en esta pestaña, D-016 hoy:
                        # "es especifico de Peticion unica, la conversacion no
                        # guarda ese texto aparte" - hueco real senalado por el
                        # usuario verificando esta pantalla, 2026-12-20).
                        st.session_state.ultimo_prompt = {
                            "system": resultado_turno["system_prompt"],
                            "user": resultado_turno["user_prompt"],
                            "version": resultado_turno["prompt_version"],
                        }
                    except SessionExpiredError:
                        # No se añade el turno al historial: la sesion se
                        # archivo, la conversacion no continua en silencio
                        # (ver Politica 2, app/sessions.py). El aviso con
                        # las dos opciones se pinta en el siguiente rerun.
                        st.session_state.sesion_expirada = True
                    except (LLMServiceError, SessionBusyError) as exc:
                        st.session_state.historial_conversacion.append({"role": "user", "content": transcript_input})
                        st.session_state.historial_conversacion.append(
                            {"role": "assistant", "content": f"⚠️ No se pudo generar la estimación: {exc}"}
                        )
                    except ValueError as exc:
                        # Cubre ValidationError de Pydantic y json.JSONDecodeError (ambas
                        # subclases de ValueError): el ciclo fix·retry (D-049,
                        # app/services/structured_generation.py) agotó sus intentos y el
                        # LLM siguió sin devolver JSON valido contra el schema esperado.
                        # Hallado en vivo probando esta pantalla (ver DECISIONS.md D-049):
                        # el endpoint de la API ya capturaba esto (422), esta pantalla no.
                        st.session_state.historial_conversacion.append({"role": "user", "content": transcript_input})
                        st.session_state.historial_conversacion.append(
                            {
                                "role": "assistant",
                                "content": f"⚠️ El LLM no devolvió una respuesta válida tras reintentarlo: {exc}",
                            }
                        )
                    st.rerun()
