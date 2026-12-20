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
from app.schemas.estimation import DetailLevel, EstimationRequest, OutputFormat, ProjectType, ReferenceProject
from app.services.attachments import construir_bloque_adjuntos
from app.services.llm_service import (
    DEFAULT_PROMPT_VERSION,
    LLMServiceError,
    generate_estimation_streaming,
    generate_session_estimation,
)
from app.sessions import SessionExpiredError, crear_sesion, obtener_sesion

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

if "n_reference_projects" not in st.session_state:
    # Cuantas filas de "proyecto de referencia" (Nivel 2, bonus) se muestran
    # en el formulario. Vive FUERA del st.form: un st.form no vuelve a
    # ejecutar el script hasta que se pulsa el boton de envio, asi que un
    # numero de filas dinamico (anadir/quitar) no puede controlarse desde
    # dentro del formulario mismo.
    st.session_state.n_reference_projects = 0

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

if "ultimo_resultado_conversacion" not in st.session_state:
    st.session_state.ultimo_resultado_conversacion = None

if "sesion_expirada" not in st.session_state:
    # Politica 2 ("cuando olvidar", ver app/sessions.py): True cuando la
    # ultima llamada detecto que la sesion activa lleva mas de
    # SESSION_TTL_HOURS sin actividad (SessionExpiredError).
    st.session_state.sesion_expirada = False


# --- Panel lateral (Nivel 3): contexto y metricas de la pestaña "Petición única" ---
with st.sidebar:
    st.header("🔍 Contexto y métricas")
    st.caption("Refleja la pestaña **Petición única**. La conversación con memoria tiene su propio panel.")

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


# --- Pestañas: petición única (Sesión 4) vs conversación con memoria (Sesión 5) ---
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
                # Para que el panel lateral (dibujado antes de tener estas
                # metricas) se actualice ya, sin esperar a la siguiente
                # interaccion.
                st.rerun()
    elif st.session_state.ultimo_resultado is not None:
        st.subheader("Resultado")
        st.markdown(st.session_state.ultimo_resultado["text"])


with tab_conversacion:
    st.caption(
        "Sesión 5: la conversación mantiene memoria entre turnos (`project_metadata`) e historial con "
        "ventana deslizante, y acepta adjuntos (PDF/Word) como contexto adicional."
    )
    st.caption(
        "⚠️ Esta pestaña hace **2 llamadas al LLM por turno** (la estimación + la extracción de memoria "
        "con LLM, que corre siempre en paralelo a la heurística para poder compararlas)."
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
        if metadata.agreed_scope:
            st.markdown(f"- **Alcance:** {metadata.agreed_scope}")
        if metadata.additional_facts:
            st.markdown("- **Otros hechos:**")
            for hecho in metadata.additional_facts:
                st.markdown(f"  - {hecho}")

    with columna_memoria:
        st.subheader("🧠 Memoria del proyecto")
        sesion_actual = obtener_sesion(st.session_state.sesion_activa_id)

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

        if st.button("🔄 Nueva conversación"):
            st.session_state.sesion_activa_id = crear_sesion().session_id
            st.session_state.historial_conversacion = []
            st.session_state.ultimo_resultado_conversacion = None
            st.rerun()

    with columna_chat:
        for turno in st.session_state.historial_conversacion:
            with st.chat_message(turno["role"]):
                st.markdown(turno["content"])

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
                    st.session_state.ultimo_resultado_conversacion = None
                    st.session_state.sesion_expirada = False
                    st.rerun()
            with columna_heredar:
                if st.button("🧠 Nueva sesión heredando memoria"):
                    sesion_vieja = obtener_sesion(st.session_state.sesion_activa_id)
                    st.session_state.sesion_activa_id = crear_sesion(heredar_metadata_de=sesion_vieja).session_id
                    st.session_state.historial_conversacion = []
                    st.session_state.ultimo_resultado_conversacion = None
                    st.session_state.sesion_expirada = False
                    st.rerun()
            st.stop()

        with st.form("conversation_form", clear_on_submit=True):
            transcript_input = st.text_area(
                "Mensaje o transcripción de este turno",
                placeholder="Ej.: 'El proyecto se llama BookFlow, equipo de 3 personas, usamos React y PostgreSQL.'",
                height=120,
            )
            columna_tipo, columna_detalle, columna_formato = st.columns(3)
            with columna_tipo:
                conv_project_type = st.selectbox(
                    "Tipo de proyecto",
                    options=list(ProjectType),
                    format_func=lambda v: PROJECT_TYPE_LABELS[v],
                    key="conv_project_type",
                )
            with columna_detalle:
                conv_detail_level = st.selectbox(
                    "Nivel de detalle",
                    options=list(DetailLevel),
                    format_func=lambda v: DETAIL_LEVEL_LABELS[v],
                    key="conv_detail_level",
                )
            with columna_formato:
                conv_output_format = st.selectbox(
                    "Formato de salida",
                    options=list(OutputFormat),
                    format_func=lambda v: OUTPUT_FORMAT_LABELS[v],
                    key="conv_output_format",
                )
            adjuntos_subidos = st.file_uploader(
                "Adjuntos (opcional): PDF o Word",
                type=["pdf", "docx"],
                accept_multiple_files=True,
                help="El texto se extrae en local (Camino B, ver README) y se añade como contexto adicional.",
            )
            enviar_turno = st.form_submit_button("Enviar")

        if enviar_turno:
            if len(transcript_input.strip()) < 5:
                st.error("Escribe al menos unas palabras para este turno.")
            else:
                sesion_actual = obtener_sesion(st.session_state.sesion_activa_id)
                adjuntos_leidos = [(archivo.name, archivo.getvalue()) for archivo in (adjuntos_subidos or [])]
                try:
                    bloque_adjuntos = asyncio.run(construir_bloque_adjuntos(adjuntos_leidos))
                except ValueError as exc:
                    st.error(f"⚠️ No se pudo leer un adjunto: {exc}")
                    bloque_adjuntos = None

                if bloque_adjuntos is not None:
                    descripcion_completa = (
                        f"{transcript_input}\n\n{bloque_adjuntos}" if bloque_adjuntos else transcript_input
                    )
                    request_conversacion = EstimationRequest(
                        description=descripcion_completa,
                        project_type=conv_project_type,
                        detail_level=conv_detail_level,
                        output_format=conv_output_format,
                    )
                    try:
                        resultado_conversacion = generate_session_estimation(sesion_actual, request_conversacion)
                        st.session_state.historial_conversacion.append({"role": "user", "content": transcript_input})
                        st.session_state.historial_conversacion.append(
                            {"role": "assistant", "content": resultado_conversacion["text"]}
                        )
                        st.session_state.ultimo_resultado_conversacion = resultado_conversacion
                    except SessionExpiredError:
                        # No se añade el turno al historial: la sesion se
                        # archivo, la conversacion no continua en silencio
                        # (ver Politica 2, app/sessions.py). El aviso con
                        # las dos opciones se pinta en el siguiente rerun.
                        st.session_state.sesion_expirada = True
                    except LLMServiceError as exc:
                        st.session_state.historial_conversacion.append({"role": "user", "content": transcript_input})
                        st.session_state.historial_conversacion.append(
                            {"role": "assistant", "content": f"⚠️ No se pudo generar la estimación: {exc}"}
                        )
                    st.rerun()
