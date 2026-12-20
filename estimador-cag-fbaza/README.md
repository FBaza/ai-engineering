# Estimador CAG

Servicio que recibe la descripcion tipada de un proyecto de software (formulario, no
texto libre) y devuelve una estimacion generada por un LLM. El prompt se renderiza a
partir de plantillas Jinja2 versionadas (`app/prompts/estimation/`), con arquitectura
**CAG** (Context Augmented Generation): los ejemplos de referencia viajan integros en
el prompt de cada llamada, sin base de datos ni recuperacion.

Incluye un formulario de producto en Streamlit (campos tipados, no chat), un wrapper
de abstraccion de proveedores (Anthropic/OpenAI, con fallback automatico via
`litellm`), cache de respuestas sobre Redis y logging estructurado (`structlog`).

Desde la Sesión 5 incluye también conversaciones con memoria (sesiones multi-turno
con `project_metadata` persistente) y soporte de adjuntos (PDF/Word) como contexto
adicional.

Ejercicios de las Sesiones 2, 3, 4 y 5 del Master en AI Engineering (LIDR).

## Estructura

```
estimador-cag-fbaza/
├── streamlit_app.py            # formulario de producto (Streamlit) - punto de entrada principal
├── docker-compose.yml          # levanta Redis (cache)
├── app/
│   ├── main.py                 # app FastAPI, incluye el router, GET /health
│   ├── config.py                # configuracion (Pydantic BaseSettings, .env)
│   ├── logging_config.py        # logging estructurado (structlog)
│   ├── routers/
│   │   ├── estimations.py       # POST /api/v1/estimate, POST /api/v1/estimate/stream
│   │   └── sessions.py           # POST /api/v1/sessions, POST /api/v1/sessions/{id}/estimate (Sesion 5)
│   ├── sessions.py               # estado conversacional: ConversationHistory, ProjectMetadata, Session (Sesion 5)
│   ├── services/
│   │   ├── llm_service.py       # renderiza el prompt + orquesta cache/wrapper
│   │   ├── llm_wrapper.py       # abstraccion de proveedores (litellm) + fallback
│   │   ├── cache_service.py     # cache exact-match sobre Redis
│   │   ├── attachments.py        # extraccion de texto de adjuntos PDF/Word (Sesion 5, Camino B)
│   │   └── pricing.py           # calculo de coste aproximado
│   ├── schemas/
│   │   └── estimation.py        # request/response tipados (Pydantic): enums, EstimationRequest/Response
│   └── prompts/
│       ├── loader.py             # render_estimation_prompt(request, version) -> (system, user)
│       └── estimation/
│           ├── v1/                # system.j2 (delimitadores XML) + user.j2 + examples.j2
│           └── v2/                # variacion deliberada: mismos prompts, delimitadores Markdown
├── tests/
│   └── prompts/
│       └── test_estimation_v1.py # tests de las plantillas (sin llamar al LLM)
├── transcripcion_ejemplo.md     # ejemplo de body JSON para POST /api/v1/estimate
├── .env.example
└── pyproject.toml
```

> `app/context/examples.py` (Sesion 2-3) ha quedado sin uso desde la Sesion 4: los
> ejemplos few-shot viven ahora en `app/prompts/estimation/v1/examples.j2`. Pendiente
> de borrarlo (ver `BACKLOG.md` del proyecto de seguimiento del curso).

## Requisitos

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/getting-started/installation/)
- Docker Desktop (con backend WSL2) — solo necesario para el cache de Redis; sin el,
  la aplicacion funciona igual pero sin cachear respuestas
- Clave de API de Anthropic y/o OpenAI

## Puesta en marcha

### La primera vez

```bash
cd estimador-cag-fbaza
cp .env.example .env
# Editar .env: ANTHROPIC_API_KEY (y/o OPENAI_API_KEY), LLM_PROVIDER

uv sync
```

### Cada vez que vayas a trabajar

1. **Arrancar Docker Desktop** (si quieres cache real). Esto levanta la VM de WSL2 por
   debajo automaticamente; espera a que el icono indique que el motor esta en marcha.
2. **Levantar Redis**:
   ```bash
   docker compose up -d
   docker compose ps   # debe mostrar "estimador-cag-redis" como Up
   ```
3. **Arrancar el formulario**:
   ```bash
   uv run streamlit run streamlit_app.py
   ```
   Abre el navegador en `http://localhost:8501`.
4. *(Opcional)* Backend FastAPI por separado, si quieres probar los endpoints HTTP:
   ```bash
   uv run uvicorn app.main:app --reload
   ```
   Queda en `http://localhost:8000`, con Swagger en `http://localhost:8000/docs`.

### Al terminar

- Cerrar Streamlit (`Ctrl+C` en la terminal donde corre).
- `docker compose down` para parar Redis (anade `-v` si ademas quieres borrar el cache
  guardado en el volumen).
- Cerrar Docker Desktop si quieres liberar recursos (para tambien la VM de WSL2).

## Ejecutar los tests

```bash
uv run pytest
```

`tests/prompts/test_estimation_v1.py` son tests de las plantillas de prompt: comprueban
que el render incluye la descripcion, que `output_format`/`detail_level` cambian el
texto del system prompt, que `reference_projects` es opcional y que `v2` usa
delimitadores distintos a `v1`. No llaman a ningun LLM ni a Redis: corren en
milisegundos.

`tests/test_sessions.py` (Sesión 5) son tests de integración que **sí llaman al LLM
de verdad** (necesitan una clave de API real en `.env`) — ver la sección "Sesión 5"
más abajo.

## Comprobar que el cache esta funcionando

Rellena el formulario y pulsa "Generar estimación" dos veces con la misma descripcion
(y el mismo tipo/nivel/formato):
- La primera vez tarda unos segundos (cache miss: llama al LLM de verdad).
- La segunda vez la respuesta aparece al instante y el panel lateral marca
  "⚡ Desde cache (no se llamo al LLM)".

Si Redis no esta levantado, no pasa nada grave: la aplicacion sigue funcionando, solo
que sin cachear (cada llamada va al LLM). Para comprobar el estado de Redis:

```bash
docker ps            # deberia listar "estimador-cag-redis"
wsl -l -v             # "docker-desktop" deberia estar "Running", no "Stopped"
```

## Probar el servicio FastAPI (endpoints HTTP, opcional)

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Landing page con formulario de contacto, integracion con HubSpot y seccion de blog con editor WYSIWYG. Diseno ya existe en Figma.",
    "project_type": "web_saas",
    "detail_level": "medium",
    "output_format": "line_items"
  }'

# Para probar la v2 del prompt (variacion deliberada, delimitadores Markdown):
curl -X POST "http://localhost:8000/api/v1/estimate?prompt_version=v2" \
  -H "Content-Type: application/json" \
  -d '{"description": "...", "project_type": "web_saas", "detail_level": "medium", "output_format": "line_items"}'
```

Ver `transcripcion_ejemplo.md` para otro ejemplo de body de entrada.

## Notas de arquitectura

- `streamlit_app.py` es la cara visible (formulario, Sesion 4); `app/main.py` expone
  la misma logica por HTTP (Sesion 2). Los dos llaman a las mismas funciones de
  `app/services/` y `app/prompts/`, sin duplicar logica.
- `routers/` solo valida y delega: no construye prompts ni llama al LLM directamente.
- `app/prompts/loader.py` renderiza el prompt (system + user) a partir de plantillas
  Jinja2 versionadas (`app/prompts/estimation/v1/`, `v2/`...) con `StrictUndefined`:
  cambiar la redaccion es tocar un `.j2`, no desplegar codigo. Cambiar de version es
  un parametro (`version="v2"` o `?prompt_version=v2` en el endpoint).
- `services/llm_service.py` contiene la logica de negocio: llama al loader para
  obtener el prompt y decide si hace falta llamar al LLM o ya hay respuesta en cache.
- `services/llm_wrapper.py` abstrae el proveedor (Anthropic/OpenAI via `litellm`), con
  fallback automatico al proveedor secundario si el principal falla. Recibe el system
  y el user prompt ya renderizados, como dos mensajes separados (no concatenados).
- `services/cache_service.py` es un cache "exact match" sobre Redis: solo hay acierto
  si el user prompt renderizado, el modelo y el system prompt coinciden exactamente
  con una llamada anterior (cambiar de version de prompt invalida el cache de forma
  implicita, sin borrar nada a mano).
- Las claves de API nunca van en el codigo: se cargan desde `.env` (en `.gitignore`).

## Sesión 5: conversaciones con memoria y adjuntos

Pestaña nueva en Streamlit (**💬 Conversación con memoria**) y endpoints nuevos en
FastAPI (`POST /api/v1/sessions`, `POST /api/v1/sessions/{session_id}/estimate`) que
añaden estado conversacional sobre el `estimator` de la Sesión 4, sin tocar el flujo
de petición única (pestaña **📝 Petición única**, sigue igual).

### Qué se construyó

- **`ConversationHistory`** (`app/sessions.py`): historial bruto con ventana deslizante
  (`MAX_CONVERSATION_TURNS=6` por defecto, configurable en `.env`). Al superarse, se
  descartan los pares user/assistant más antiguos.
- **`ProjectMetadata`**: hechos destilados del proyecto en curso (nombre, equipo,
  tecnologías, alcance), en una estructura **separada** del historial — sobrevive al
  truncado de la ventana deslizante, se inyecta en el system prompt en cada turno
  (bloque `<project_metadata>` en `v1/system.j2` y su equivalente Markdown en `v2`).
- **Adjuntos (PDF/Word)**: ver "Decisión: Camino B" más abajo.
- **Sesiones en memoria del proceso** (sin BBDD ni Redis): deliberadamente simple,
  no sobrevive a un reinicio del servicio — decisión explícita de la propia lección,
  no una limitación de tiempo.

### Decisión: Camino B (extracción local) para adjuntos, no Camino A (multimodal)

El enunciado ofrece dos caminos para los adjuntos. Se eligió el **Camino B**
(extracción local de texto con `PyMuPDF` para PDF y `python-docx` para Word,
concatenado al prompt con delimitadores `<attachment>`), **no** el Camino A (subida
directa a la Files API del proveedor), por un motivo específico de este proyecto: el
wrapper (`llm_wrapper.py`) tiene fallback real entre Anthropic/OpenAI desde la
Sesión 3. Un `file_id` subido a la Files API de un proveedor no es válido para el
otro, así que el Camino A obligaría a re-subir el adjunto al proveedor de respaldo
dentro de la lógica de fallback ya existente — más código y más puntos de fallo que
el Camino B, justo la ventaja de simplicidad que se le atribuye a A. El Camino B
extrae el texto una sola vez y ese texto viaja igual a cualquier proveedor en
cualquier intento de fallback. Detalle completo en `DECISIONS.md` (D-043, proyecto de
seguimiento del curso).

**`PyMuPDF` en vez de `pypdf`**: por su extractor de tablas dedicado
(`page.find_tables()`), que reconstruye filas/columnas razonablemente bien (volcadas
aquí a Markdown) — `pypdf` extrae solo texto plano por posición y las tablas pierden
la estructura.

**Limitación aceptada y verificada**: los diagramas/gráficos del documento **no se
capturan** por este camino — solo texto y tablas. Si en el futuro hace falta soporte
real de contenido visual, valorar `Docling`/`MarkItDown` (usan modelos multimodales
internamente), aceptando la dependencia de un servicio externo nuevo.

### Decisión: heurística (regex + vocabulario), no LLM extractor, para actualizar `project_metadata`

El enunciado ofrece dos caminos para actualizar la memoria tras cada turno. Se eligió
la **heurística simple** (`actualizar_metadata()` en `app/sessions.py`): coste cero,
sin latencia añadida. Verificado con una llamada real: el sistema detectó
correctamente nombre de proyecto, tamaño de equipo y tecnologías mencionadas de una
conversación real.

**Limitación conocida**: la heurística escanea el turno completo (lo que escribe el
usuario **y** lo que responde el LLM), así que una tecnología que el modelo propone
como *asunción* (p. ej. "asumiré que usáis Django") se registra igual que una
confirmada explícitamente por el usuario — no distingue "mencionado" de "propuesto".
Si esto resulta un problema en uso real, el LLM extractor (segunda llamada al LLM,
más robusto pero con coste y latencia extra) es la alternativa documentada en la
lección y queda como mejora en `BACKLOG.md` del proyecto de seguimiento.

### Decisión: el flujo de sesión NO usa el cache de Redis

`generate_session_estimation()` (`app/services/llm_service.py`) no pasa por
`cache_service.py`. El cache indexa por hash de `system+user+modelo`; en una
conversación multi-turno, el mismo texto de usuario puede repetirse en sesiones con
historiales distintos, y devolver una respuesta cacheada ignoraría el contexto real
de la sesión activa. El cache sigue aplicando normalmente al flujo de petición única.

### Decisión: sin streaming en el flujo de sesión

El flujo de petición única sigue usando streaming (`st.write_stream`); el flujo de
sesión usa `generate_session_estimation()` sin streaming, por alcance — el enunciado
no lo pide para este endpoint y añadir streaming al historial multi-turno (con
reconstrucción de `request_id`/metadatos igual que en `generate_estimation_streaming`)
queda como mejora futura si hace falta.

### Fuera de alcance (explícito en el enunciado)

El patrón **tier** (prompts adaptativos por perfil) y **Actor-Critic-Boss** son
contenido del directo del 22/12, no de este ejercicio — no se implementan aquí.

### Probar el flujo de sesión

Vía Streamlit: pestaña "💬 Conversación con memoria" — escribe un mensaje, adjunta
opcionalmente un PDF/Word, revisa el panel "🧠 Memoria del proyecto" tras cada turno.

Vía HTTP:
```bash
curl -X POST http://localhost:8000/api/v1/sessions
# {"session_id": "..."}

curl -X POST http://localhost:8000/api/v1/sessions/<session_id>/estimate \
  -F "transcript=El proyecto se llama BookFlow. Equipo de 3 personas. Usamos React y PostgreSQL." \
  -F "project_type=web_saas" \
  -F "detail_level=summary" \
  -F "output_format=narrative"

# Con un adjunto:
curl -X POST http://localhost:8000/api/v1/sessions/<session_id>/estimate \
  -F "transcript=Backend para gestionar pedidos." \
  -F "project_type=web_saas" -F "detail_level=detailed" -F "output_format=narrative" \
  -F "attachments=@especificacion.pdf;type=application/pdf"
```

Tests (`tests/test_sessions.py`, llamadas reales al LLM, sin mocks): una sesión que
enlaza dos peticiones y verifica que `project_metadata` se actualiza; una petición
con un PDF adjunto que verifica que su contenido influye en la respuesta del LLM; y
un envío de más turnos que `MAX_CONVERSATION_TURNS` que verifica que el historial
nunca supera la ventana configurada.
