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

from pathlib import Path

import streamlit as st

from app.config import get_settings
from app.logging_config import configure_logging
from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import DetailLevel, EstimationRequest, OutputFormat, ProjectType
from app.services.llm_service import DEFAULT_PROMPT_VERSION, LLMServiceError, generate_estimation_streaming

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
    st.session_state.ultimo_resultado = None  # dict de EstimationResponse de la ultima llamada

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


# --- Panel lateral (Nivel 3): contexto y metricas -----------------------
with st.sidebar:
    st.header("🔍 Contexto y métricas")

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

    with st.expander("Prompt renderizado (última llamada)"):
        if st.session_state.ultimo_prompt is None:
            st.caption("Todavía no se ha generado ninguna estimación.")
        else:
            st.caption(f"Versión de plantilla: `{st.session_state.ultimo_prompt['version']}`")
            st.text_area("system", value=st.session_state.ultimo_prompt["system"], height=200, disabled=True)
            st.text_area("user", value=st.session_state.ultimo_prompt["user"], height=120, disabled=True)

    st.subheader("📊 Última llamada")
    ultima = st.session_state.ultimo_resultado
    if ultima is None:
        st.info("Todavía no se ha hecho ninguna llamada. Rellena el formulario para empezar.")
    else:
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
            # Para que el panel lateral (dibujado antes de tener estas
            # metricas) se actualice ya, sin esperar a la siguiente
            # interaccion.
            st.rerun()
elif st.session_state.ultimo_resultado is not None:
    st.subheader("Resultado")
    st.markdown(st.session_state.ultimo_resultado["text"])
