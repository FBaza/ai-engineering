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
  respaldo); ademas, dos extras propios: elegir el proveedor (Anthropic u
  OpenAI) sin tocar el .env ni reiniciar la app, y un boton para empezar
  una conversacion nueva sin recargar la pagina.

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
from app.logging_config import configure_logging
from app.services.llm_service import LLMServiceError, build_system_prompt, generate_estimation_streaming

# Sin esto, structlog usa su configuracion por defecto y nunca aplica
# APP_ENV (JSON en produccion) ni LOG_LEVEL. Streamlit vuelve a ejecutar
# este archivo entero en cada interaccion, pero volver a llamar a esto no
# hace dano: solo fija la misma configuracion otra vez.
configure_logging()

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

if "proveedor_elegido" not in st.session_state:
    # Proveedor que se usara como PRINCIPAL en la proxima llamada (extra
    # del Nivel 3). Empieza con el que diga el .env (LLM_PROVIDER), pero el
    # usuario puede cambiarlo desde el panel lateral sin tocar el .env ni
    # reiniciar la aplicacion - util para comparar Anthropic y OpenAI.
    st.session_state.proveedor_elegido = get_settings().LLM_PROVIDER


# --- Panel lateral (Nivel 3): contexto y metricas -----------------------
with st.sidebar:
    st.header("🔍 Contexto y métricas")

    settings = get_settings()

    # EXTRA del Nivel 3: selector de proveedor. Solo se ofrecen las
    # opciones que tengan clave de API configurada - no tiene sentido medio
    # ofrecer un proveedor que va a fallar seguro.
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
        # Solo hay una clave configurada (hoy, solo Anthropic): no tiene
        # sentido mostrar un selector con una sola opción util.
        st.markdown(f"**Proveedor configurado:** `{settings.LLM_PROVIDER}`")
        st.caption(
            "El selector aparecerá aquí en cuanto haya una segunda clave de API "
            "configurada (ANTHROPIC_API_KEY y OPENAI_API_KEY a la vez)."
        )

    # EXTRA del Nivel 3: nueva conversación, sin recargar la página a mano.
    if st.button("🆕 Nueva conversación"):
        st.session_state.messages = []
        st.session_state.ultima_llamada = None
        st.rerun()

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
            # IMPORTANTE: if/else normal, no un operador ternario de una sola
            # linea. Un ternario aqui seria una expresion "suelta" (su
            # resultado no se guarda en ninguna variable), y la "magia" de
            # Streamlit muestra en pantalla CUALQUIER expresion suelta del
            # script - en este caso, el objeto interno que devuelve
            # st.success()/st.warning(), con pinta de bloque de depuracion.
            # Un if/else normal no tiene ese problema: no es una expresion.
            if "respaldo" in etiqueta:
                st.warning(etiqueta)
            else:
                st.success(etiqueta)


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
            generador, metadatos = generate_estimation_streaming(
                transcripcion, proveedor_preferido=st.session_state.proveedor_elegido
            )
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
