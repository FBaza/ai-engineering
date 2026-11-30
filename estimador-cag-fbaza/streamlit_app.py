"""Interfaz conversacional (Streamlit) para el estimador de software - Sesion 3.

QUE HACE ESTE ARCHIVO
Es la cara visible del proyecto: una pagina de chat donde pegas la
transcripcion de una reunion y recibes la estimacion generada por el LLM,
viendola "escribirse" en tiempo real (streaming), en vez de esperar a que
este completa.

COMO SE EJECUTA
    streamlit run streamlit_app.py
(desde la carpeta del proyecto, con el entorno de uv activado: `uv run
streamlit run streamlit_app.py`)

NIVELES DEL EJERCICIO (ver el documento de niveles en
material-lidr/plataforma/sesion-03/02-ejercicio-wrapper-interfaz-conversacional-niveles.md):
- Nivel 1 (obligatorio): chat basico, con historial.
- Nivel 2 (obligatorio): la respuesta se muestra en streaming.
- Nivel 3 (reto propio): panel lateral con el system prompt, el contexto
  CAG inyectado, y metricas reales de la ultima llamada (modelo, tokens,
  coste aproximado, latencia, si vino de cache o de un proveedor de
  respaldo).

QUE NO HACE ESTE ARCHIVO (a proposito)
El wrapper de abstraccion de proveedores, el cache y el logging NO estan
aqui: viven en app/services/llm_wrapper.py, app/services/cache_service.py
y app/logging_config.py. Este archivo solo se encarga de la PANTALLA; toda
la logica de "como conseguir la estimacion" esta en app/services/, igual
que la usa el endpoint de FastAPI. Asi evitamos tener la misma logica
escrita dos veces.
"""

import streamlit as st

from app.config import get_settings
from app.context.examples import ESTIMATION_EXAMPLES, format_examples_for_prompt
from app.services.llm_service import LLMServiceError, build_system_prompt, generate_estimation_streaming

# --- Configuracion basica de la pagina ---------------------------------
# layout="wide" deja mas sitio horizontal, para que el panel lateral del
# Nivel 3 no quede demasiado apretado.
st.set_page_config(page_title="Estimador CAG — Chat", page_icon="🧮", layout="wide")

st.title("🧮 Estimador de software (CAG)")
st.caption(
    "Pega la transcripcion de una reunion con un cliente y recibe una estimacion "
    "de horas, coste y equipo recomendado, generada por IA."
)


# --- Estado de la sesion -------------------------------------------------
# IMPORTANTE sobre Streamlit: cada vez que el usuario interactua con la
# pagina (escribe un mensaje, por ejemplo), Streamlit vuelve a ejecutar
# ESTE ARCHIVO ENTERO de arriba a abajo. Si no guardaramos el historial en
# `st.session_state`, se perderia la conversacion en cada interaccion.
# `st.session_state` es la unica parte que SI sobrevive entre una
# ejecucion y la siguiente, dentro de la misma sesion del navegador.
if "messages" not in st.session_state:
    st.session_state.messages = []  # lista de {"role": "user"/"assistant", "content": texto}

if "ultima_llamada" not in st.session_state:
    # Aqui se guardan las metricas de la ULTIMA llamada al LLM, para
    # mostrarlas en el panel lateral (Nivel 3). Empieza vacio porque todavia
    # no se ha hecho ninguna llamada.
    st.session_state.ultima_llamada = None


# --- Panel lateral (Nivel 3): contexto y metricas -----------------------
with st.sidebar:
    st.header("🔍 Contexto y métricas")

    settings = get_settings()
    st.markdown(f"**Proveedor configurado:** `{settings.LLM_PROVIDER}`")

    with st.expander("System prompt activo (solo lectura)"):
        # El mismo prompt que usa el endpoint FastAPI /api/v1/estimate - se
        # muestra tal cual, sin que se pueda editar desde aqui, porque el
        # enunciado pide que sea "el mismo system prompt que usas en tu
        # endpoint CAG".
        st.text_area(
            label="",
            value=build_system_prompt(),
            height=200,
            disabled=True,
            label_visibility="collapsed",
        )

    with st.expander("Contexto estático inyectado (ejemplos CAG)"):
        st.caption(
            "Estos son los ejemplos de estimaciones previas que viajan dentro del "
            "system prompt en CADA llamada (arquitectura CAG: todo el contexto se "
            "inyecta siempre, no se busca nada en tiempo real)."
        )
        st.code(format_examples_for_prompt(ESTIMATION_EXAMPLES), language="markdown")

    st.subheader("📊 Última llamada")
    ultima = st.session_state.ultima_llamada
    if ultima is None:
        st.info("Todavía no se ha hecho ninguna llamada. Escribe un mensaje para empezar.")
    else:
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
            st.warning(etiqueta) if "respaldo" in etiqueta else st.success(etiqueta)


# --- Historial de la conversación (Nivel 1) ------------------------------
# Se vuelve a dibujar en cada ejecución del script, a partir de lo que ya
# hay guardado en session_state - así el historial se ve siempre completo,
# no solo el último mensaje.
for mensaje in st.session_state.messages:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])


# --- Entrada nueva del usuario (Nivel 1 + Nivel 2) -----------------------
transcripcion = st.chat_input("Pega aquí la transcripción de la reunión...")

if transcripcion:
    # 1) Mostrar y guardar el mensaje del usuario.
    st.session_state.messages.append({"role": "user", "content": transcripcion})
    with st.chat_message("user"):
        st.markdown(transcripcion)

    # 2) Pedir la estimación al LLM y mostrarla en streaming.
    with st.chat_message("assistant"):
        try:
            # generate_estimation_streaming devuelve DOS cosas: un
            # generador de texto y un diccionario de metadatos que
            # empieza vacío. `st.write_stream` consume el generador
            # entero (mostrando cada trozo de texto a medida que llega,
            # que es justo lo que pide el Nivel 2) y lo devuelve ya unido
            # en una sola cadena de texto al terminar.
            generador, metadatos = generate_estimation_streaming(transcripcion)
            respuesta_completa = st.write_stream(generador)
        except LLMServiceError as exc:
            # Si fallan TODOS los proveedores disponibles (o la clave de
            # API está mal configurada), se avisa aquí en vez de dejar que
            # la aplicación se rompa con un error feo de Python.
            respuesta_completa = f"⚠️ No se pudo generar la estimación: {exc}"
            st.error(respuesta_completa)
            metadatos = {}

    # 3) Guardar la respuesta en el historial y actualizar las métricas
    #    del panel lateral (solo si la llamada fue bien: `metadatos` llega
    #    vacío si hubo un error, porque el generador no llegó a terminar).
    st.session_state.messages.append({"role": "assistant", "content": respuesta_completa})
    if metadatos:
        st.session_state.ultima_llamada = metadatos
        # Fuerza a Streamlit a volver a ejecutar el script una vez más,
        # para que el panel lateral (que ya se dibujó más arriba, antes de
        # tener estas métricas nuevas) se actualice con los datos de esta
        # llamada sin tener que esperar a la siguiente interacción.
        st.rerun()
