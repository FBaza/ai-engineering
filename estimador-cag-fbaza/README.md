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
con `project_metadata` persistente), soporte de adjuntos (PDF/Word) como contexto
adicional, salida estructurada y validada, estimación adaptada por perfil (tier) y
el patrón Actor-Critic-Boss (opt-in) — ver la sección "Sesión 5" más abajo. Desde el
24/12 incluye además un framework de evals propio (`evals/`, Fase 0 de la Sesión 6)
con golden dataset, métricas deterministas y juez LLM opcional.

Ejercicios de las Sesiones 2 a 6 del Master en AI Engineering (LIDR).

**Entrega de la Sesión 6 (stress test del CAG)**: el informe es [`evals/stress/REPORT.md`](evals/stress/REPORT.md) y los
datos, [`evals/stress/results.csv`](evals/stress/results.csv). El trabajo adicional está en [`evals/stress/extras/`](evals/stress/extras/).

## Estructura

```
estimador-cag-fbaza/
├── streamlit_app.py            # formulario de producto (Streamlit) - punto de entrada principal
├── docker-compose.yml          # levanta Redis (cache)
├── app/
│   ├── main.py                       # app FastAPI, incluye el router, GET /health
│   ├── config.py                     # configuracion (Pydantic BaseSettings, .env)
│   ├── logging_config.py             # logging estructurado (structlog)
│   ├── routers/
│   │   ├── estimations.py            # POST /api/v1/estimate, POST /api/v1/estimate/stream
│   │   └── sessions.py               # POST /api/v1/sessions, .../estimate, .../estimate-tiered (Sesion 5)
│   ├── sessions.py                   # estado conversacional: ConversationHistory, ProjectMetadata, Session, Tier (Sesion 5)
│   ├── services/
│   │   ├── llm_service.py            # renderiza el prompt + orquesta cache/wrapper/memoria
│   │   ├── llm_wrapper.py            # abstraccion de proveedores (litellm) + fallback
│   │   ├── cache_service.py          # cache exact-match sobre Redis (solo peticion unica)
│   │   ├── attachments.py            # extraccion de texto de adjuntos PDF/Word (Sesion 5, Camino B)
│   │   ├── pricing.py                # calculo de coste aproximado
│   │   ├── actor_critic_boss.py      # patron Actor-Critic-Boss, opt-in (Sesion 5, L5, D-048/D-049)
│   │   ├── structured_generation.py  # ciclo fix-retry para validar_formato (D-049)
│   │   └── json_utils.py             # extraer_primer_json(): tolera envoltorio Markdown/texto extra
│   ├── schemas/
│   │   ├── estimation.py             # request/response tipados (Pydantic): enums, EstimationRequest/Response
│   │   ├── tier.py                   # Tier, Developer/Pm/ExecutiveEstimate, TIER_CONFIG (D-047)
│   │   ├── structured_output.py      # PhasesTable/LineItems/NarrativeEstimate (D-049)
│   │   └── actor_critic_boss.py      # ActorCriticBossTrace, BossDecision (D-048/D-049)
│   ├── context/
│   │   └── examples.py               # SIN USO desde la Sesion 4 (D-037/D-038) - pendiente de borrar
│   └── prompts/
│       ├── loader.py                 # unico punto que usa las plantillas
│       ├── estimation/v1 v2 v3 v4    # system.j2 + user.j2 + examples.j2
│       ├── tier/v1 v3 v4             # developer.j2/pm.j2/executive.j2
│       ├── structured_output/v1 v4   # formato JSON que se pide al modelo
│       ├── critic/ boss/             # revision en varios pasos (v1, v4)
│       ├── memory/ json_retry/ actor_retry/ attachments/ scope_judge/   # v1
│       └── shared/                   # bloques comunes (v1, v4)
├── evals/                            # Fase 0: framework de evals propio (D-055/D-056/D-057)
│   ├── dataset.py                    # golden_dataset.json: 22 casos, 5 categorias x 6 superficies de salida
│   ├── metrics.py                    # 4 metricas deterministas, polimorficas por modo de salida
│   ├── llm_judge.py                  # juez GEval/Haiku (DeepEval, AnthropicModel nativo)
│   ├── acb_bad_candidates.py         # candidatos defectuosos fabricados a mano, para probar el Critic
│   ├── versiones_prompt.json         # versiones cerradas (con huella), informes y sin aprobar
│   ├── stress/                       # stress test (Sesion 6): REPORT.md, results.csv y extras/
│   └── reports/                      # un informe por version, lo genera tests/conftest.py
├── tests/
│   ├── conftest.py                              # vuelca el reporte del golden dataset al terminar pytest
│   ├── prompts/test_estimation_v1.py             # tests de plantillas (sin llamar al LLM)
│   ├── test_normas.py                            # las normas de NORMAS.md (LLM simulado)
│   ├── test_pantalla.py                          # pantalla de Streamlit (LLM simulado)
│   ├── test_seguridad.py                         # acceso, ritmo, borrado (LLM simulado)
│   ├── test_mejoras_v2.py                        # regresiones de la version 2 (LLM simulado, sin coste)
│   ├── test_sessions_heuristica.py               # tests de actualizar_metadata_heuristica() (sin llamar al LLM)
│   ├── test_sessions.py                          # [integration] flujo conversacional (memoria, adjuntos, TTL)
│   ├── test_tier.py                              # [integration] patron tier
│   ├── test_actor_critic_boss.py                 # [integration] Actor-Critic-Boss sobre tier
│   ├── test_structured_output.py                 # [integration] validar_formato + ACB sobre texto libre
│   ├── test_golden_dataset.py                    # [eval, integration] Fase 0: golden dataset + juez LLM opcional
│   └── test_acb_critic_detects_real_problem.py   # [eval, integration] Fase 0: Critic sobre candidatos malos
├── transcripcion_ejemplo.md     # ejemplo de body JSON para POST /api/v1/estimate
├── .env.example
└── pyproject.toml
```

> `app/context/examples.py` (Sesion 2-3) ha quedado sin uso desde la Sesion 4: los
> ejemplos few-shot viven ahora en `app/prompts/estimation/v1/examples.j2`. Pendiente
> de borrarlo (ver `BACKLOG.md` del proyecto de seguimiento del curso).

## Versiones del prompt

Ninguna instrucción para el modelo se escribe en Python: todas están en `app/prompts/`.

| Versión | Qué es | Golden dataset |
|---|---|---|
| v1 | Delimitadores XML | 21 de 22 (24/12) |
| v2 | Los mismos textos con delimitadores Markdown | Sin pasar |
| v3 | v1 + límite de extensión y tecnologías descartadas | Sin pasar |
| v4 | v3 + control de cambios: contesta preguntas y modifica solo lo pedido. **Por defecto** | 19 de 22 (27/12), con la prueba corregida: **no alcanza el mínimo de 21** |

- Un caso de uso solo tiene carpeta para las versiones en las que cambió. Al pedir v3, cada uno
  usa su versión más alta que no pase de v3.
- **Una versión cerrada no se edita**: `tests/test_normas.py` comprueba su huella. Los cambios van
  en una carpeta nueva, declarada en `sin_validar` hasta que pase el golden dataset.
- Para medir una versión (cuesta dinero): `GOLDEN_PROMPT_VERSION=v4 uv run pytest -m eval` y, para diez
  conversaciones de cinco mensajes, `uv run python -m evals.conversaciones --version v4 --max-cost 0.60`.

**Por qué v4 es la de por defecto sin haber aprobado**: es la única con control de cambios y la que se
midió en el segundo stress test. Se queda corta en proyectos grandes. Con v1, v2 y v3, cada mensaje, aunque
sea una pregunta, da una estimación nueva y completa, sin mostrar las diferencias. La versión se cambia en
la pantalla con el **Modo técnico**. En «Explicado en texto» el total lo da el modelo, sin tareas con las
que comprobarlo.

**Duración (v4)**: la calcula el código, no el modelo. Semanas = horas ÷ (personas × 35 horas útiles),
redondeadas hacia arriba, con un margen de hasta el 10 %. Las personas salen de la ficha; si no constan,
se usan 2 y se indica como supuesto. En texto libre el modelo recibe la regla, pero el código no corrige lo que
escribe: `evals/duracion.py` comprueba si la cumple.

**Una sola estimación por conversación (v4)**: las vistas por perfil muestran la estimación vigente, no
otra nueva. El modelo solo reparte las tareas en componentes o fases, por su número, y el código suma
horas, coste y semanas; si el reparto no cuadra, se rechaza y se reintenta. Un cambio pedido en una
vista crea versión y se ve en las demás. Los rangos de horas y de coste van del total a un 10 % más.
Ver `app/vistas.py`. Hasta v3, cada vista es una estimación aparte con las cifras del modelo.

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
3. **Arrancar la pantalla**:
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

## Seguridad

- **Acceso**: con `API_ACCESS_KEY`, la API exige la cabecera `X-API-Key`. Es obligatoria con
  `APP_ENV=production`, que además oculta `/docs`. Es una clave compartida: no distingue usuarios.
- **Ritmo**: `RATE_LIMIT_PER_MINUTE` (30 por IP; error 429). Se cuenta en cada proceso.
- **Datos**: `DELETE /api/v1/sessions/{id}` borra historial y memoria. Las sesiones se
  eliminan solas tras `SESSION_RETENTION_HOURS` (168) sin uso. La caché de `/estimate` guarda
  respuestas sin cifrar hasta que caducan, y Redis solo escucha en este equipo.
- **La pantalla de Streamlit no pide clave**: es para uso local. No la expongas a internet.

En cada `push`, GitHub Actions ejecuta las pruebas sin LLM real y busca dependencias
vulnerables (`.github/workflows/estimador-cag.yml`). Usa una clave falsa, así que no gasta.

## Ejecutar los tests

```bash
uv run pytest                      # suite completa, incluidas llamadas reales a un LLM
uv run pytest -m "not integration" # solo los deterministas, sin tocar ningun LLM (milisegundos)
uv run pytest -m eval              # solo el golden dataset de la Fase 0 (evals/)
uv run pytest -m llm_judge         # golden dataset + juez GEval/Haiku (coste y latencia extra, opcional)
```

Marcador **`integration`** (`pyproject.toml`): lo lleva todo test que llama a un LLM
de verdad (coste y latencia reales; necesita `ANTHROPIC_API_KEY` u `OPENAI_API_KEY`
en `.env`). Sin él — `tests/prompts/test_estimation_v1.py` (plantillas de prompt:
el render incluye la descripcion, `output_format`/`detail_level` cambian el texto,
`reference_projects` es opcional, `v2` usa delimitadores distintos a `v1`) y
`tests/test_sessions_heuristica.py` (heurística de memoria) — corren en milisegundos,
sin tocar ningún proveedor ni Redis: pensado para poder montar CI más adelante
ejecutando solo esos por defecto.

`eval` implica `integration`: son los tests parametrizados sobre
`evals/golden_dataset.json` (Fase 0, D-055/D-056/D-057 — ver `DECISIONS.md` del
proyecto de seguimiento del curso). `llm_judge` es una tercera dimensión opcional y
no bloqueante (juicio cualitativo vía DeepEval/GEval sobre Haiku) que no corre con
`-m eval` a solas.

El resto de tests de integración (`test_sessions.py`, `test_tier.py`,
`test_actor_critic_boss.py`, `test_structured_output.py`) se detallan en la sección
"Sesión 5" más abajo.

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

- `streamlit_app.py` es la pantalla: conversación y ficha del proyecto; `app/main.py` expone
  la misma logica por HTTP (Sesion 2). Los dos llaman a las mismas funciones de
  `app/services/` y `app/prompts/`, sin duplicar logica.
- `routers/` solo valida y delega: no construye prompts ni llama al LLM directamente.
- `app/prompts/loader.py` renderiza el prompt (system + user) a partir de plantillas
  Jinja2 versionadas con `StrictUndefined`: cambiar la redaccion es crear una version
  nueva de un `.j2`, no tocar codigo. Cambiar de version es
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

Endpoints en FastAPI (`POST /api/v1/sessions`, `POST /api/v1/sessions/{session_id}/estimate`)
que añaden estado conversacional sobre el `estimator` de la Sesión 4. La pantalla usa
siempre este flujo; la petición única sigue disponible en la API (`/api/v1/estimate`).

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

### Límites de la conversación (versión 2, tras el stress test)

| Límite | Variable | Qué pasa al superarlo |
|---|---|---|
| 6 turnos y 2.500 tokens de historial | `MAX_CONVERSATION_TURNS`, `MAX_HISTORY_TOKENS` | Se descartan los turnos más antiguos; el último se conserva siempre |
| 60.000 caracteres de adjuntos | `MAX_ATTACHMENT_CHARS` | Se lee solo el principio y se avisa (`attachments_truncated`) |
| 10 MB por adjunto | `MAX_ATTACHMENT_MB` | Error 422 |
| Un turno a la vez por sesión | — | Error 409 |
| 90 s por llamada al LLM | `LLM_TIMEOUT_SECONDS` | Se prueba el otro proveedor |

Lo que dice el usuario prevalece sobre lo que propone el asistente en las dos
memorias, y puede corregir un dato ya fijado. Si la memoria LLM no se puede
actualizar en un turno, la interfaz lo avisa. Un adjunto grande solo permanece en
el historial un turno más; después quedan los hechos extraídos de sus primeros
6.000 caracteres.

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

### Decisión: las DOS memorias (heurística y LLM extractor) en paralelo, siempre

El enunciado ofrece dos caminos para actualizar `project_metadata` tras cada turno:
una heurística (regex + vocabulario, coste cero) o una segunda llamada al LLM (más
robusta, con coste y latencia extra). En vez de elegir una, `Session`
(`app/sessions.py`) mantiene **las dos a la vez** —
`project_metadata_heuristica` y `project_metadata_llm` — actualizadas **en cada
turno, sin excepción**, para poder compararlas (en la pantalla, con el **Modo técnico**).
La del LLM es la activa por defecto y la que se edita en la ficha. `metadata_source` decide cuál de las dos alimenta de verdad el
`<project_metadata>` que ve el LLM al generar la estimación (la otra sigue
calculándose, solo que no influye — es la memoria "sombra"); se puede cambiar en
cualquier turno sin perder lo acumulado por la otra vía, precisamente porque las dos
están siempre activas. Implicación de coste: **la conversación hace
siempre 2 llamadas al LLM por turno** (la estimación + la extracción), con o sin
intención de comparar.

**`actualizar_metadata_heuristica()`** (regex + `TECNOLOGIAS_CONOCIDAS`, vocabulario
cerrado): detecta nombre, equipo, alcance (`agreed_scope`, corregido — antes el campo
existía en el schema y en los templates pero ninguna regla lo rellenaba nunca) y
tecnologías **solo si están en la lista cerrada**. Nunca puede rellenar
`additional_facts`: una heurística, por definición, no detecta una categoría de hecho
que no se le ha programado de antemano.

**`actualizar_metadata_llm_extractor()`** (`app/services/llm_service.py`, segunda
llamada al LLM con `response_format={"type": "json_object"}`): entiende lenguaje, no
solo patrones — detecta tecnologías fuera de la lista cerrada y rellena
`additional_facts` con hechos que no encajan en ningún otro campo (presupuesto,
restricciones, decisiones de alcance...). Verificado con una llamada real: con el
mismo turno, la heurística no detectó "Svelte" (fuera de su lista) mientras el
extractor sí, y además devolvió en `additional_facts` cosas como "equipo compuesto
por 1 backend + 1 frontend" que ningún campo estructurado captura. **Fail-open**: si
esta llamada falla o el JSON no es válido, se registra un aviso y se devuelve la
memoria sin cambios — un fallo aquí nunca rompe el turno si la fuente activa es la
heurística.

**Hallazgo real de ingeniería, verificado con una llamada real, no de memoria**:
`response_format={"type": "json_object"}` está documentado como soportado por
`litellm`, y en la práctica, con Anthropic (`claude-haiku-4-5`), el modelo sigue
envolviendo el JSON en un bloque de código Markdown (```` ```json ... ``` ````), y a
veces añade texto después del JSON pese a pedírsele "EXCLUSIVAMENTE JSON". Se corrige
con `extraer_primer_json()` (`app/services/json_utils.py`): localiza el primer `{` y
decodifica solo ese objeto, ignorando cualquier envoltorio o texto detrás — no asumir
que `response_format` garantiza JSON puro con todos los proveedores.

### Decisión: el flujo de sesión NO usa el cache de Redis

`generate_session_estimation()` (`app/services/llm_service.py`) no pasa por
`cache_service.py`. El cache indexa por hash de `system+user+modelo`; en una
conversación multi-turno, el mismo texto de usuario puede repetirse en sesiones con
historiales distintos, y devolver una respuesta cacheada ignoraría el contexto real
de la sesión activa. El cache sigue aplicando normalmente al flujo de petición única.

### Decisión: sin streaming en el flujo de sesión

El flujo de petición única admite streaming (`/api/v1/estimate/stream`); el flujo de
sesión usa `generate_session_estimation()` sin streaming, por alcance — el enunciado
no lo pide para este endpoint y añadir streaming al historial multi-turno (con
reconstrucción de `request_id`/metadatos igual que en `generate_estimation_streaming`)
queda como mejora futura si hace falta.

### Tier y Actor-Critic-Boss (Sesión 5, L3/L5, D-047/D-048/D-049)

El enunciado dejaba estos dos patrones para el directo del 22/12, fuera de la
entrega base — **sí se implementaron**, en un bloque de trabajo aparte antes de esa
clase (D-046):

- **Tier** (`app/schemas/tier.py`, `app/prompts/tier/`): `Session.tier`
  (`developer`/`pm`/`executive`) decide qué schema Pydantic y qué template Jinja2
  usa `POST /sessions/{id}/estimate-tiered`. El tier vive en la sesión, no en cada
  petición (evita el anti-patrón "tier en el frontend", aunque sigue sin ser una
  fuente de confianza real por no haber autenticación en este proyecto — limitación
  conocida y documentada).
- **Actor-Critic-Boss** (`app/services/actor_critic_boss.py`): opt-in por petición
  (`apply_actor_critic_boss`, **nunca** por defecto — triplica las llamadas al LLM).
  Critic y Boss son genéricos (no un schema por tier), acotados a
  `ACTOR_CRITIC_MAX_ITERATIONS=2`, con traza transparente (iteraciones usadas, quién
  aceptó, issues por iteración) expuesta en la respuesta de la API y en Streamlit.
- En la pantalla, los tiers aparecen en «Cómo lo quieres ver» y Actor-Critic-Boss como
  «Revisar la estimación antes de mostrarla», junto con `validar_formato` (structured output revivido de
  D-041/D-042 — ver `app/services/structured_generation.py`).

Detalle completo de diseño (presupuesto de tokens, reintentos ante truncamiento,
generalización de `BossDecision`) en `DECISIONS.md` del proyecto de seguimiento del
curso (D-047 a D-049).

### Probar el flujo de sesión

Vía Streamlit: escribe un mensaje, adjunta si quieres un PDF o Word, y revisa o corrige
la «Ficha del proyecto» tras cada respuesta.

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

# Cambiar que memoria dirige la conversacion (la otra sigue actualizandose igual):
curl -X POST http://localhost:8000/api/v1/sessions/<session_id>/estimate \
  -F "transcript=Tambien usaremos Rust para el motor de calculo." \
  -F "project_type=web_saas" -F "detail_level=summary" -F "output_format=narrative" \
  -F "metadata_source=llm_extractor"
```

Tests (`tests/test_sessions.py`, llamadas reales al LLM, sin mocks): una sesión que
enlaza dos peticiones y verifica que `project_metadata_heuristica` se actualiza; una
petición con un PDF adjunto que verifica que su contenido influye en la respuesta del
LLM; un envío de más turnos que `MAX_CONVERSATION_TURNS` que verifica que el
historial nunca supera la ventana configurada; y un test que verifica el
comportamiento de las dos memorias en paralelo (el extractor detecta tecnologías y
hechos que la heurística no puede, y cambiar `metadata_source` a mitad de
conversación no pierde lo acumulado por la otra vía).
