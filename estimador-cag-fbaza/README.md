# Estimador CAG

Servicio que recibe la descripcion tipada de un proyecto de software (formulario, no
texto libre) y devuelve una estimacion generada por un LLM. El prompt se renderiza a
partir de plantillas Jinja2 versionadas (`app/prompts/estimation/`), con arquitectura
**CAG** (Context Augmented Generation): los ejemplos de referencia viajan integros en
el prompt de cada llamada, sin base de datos ni recuperacion.

Incluye un formulario de producto en Streamlit (campos tipados, no chat), un wrapper
de abstraccion de proveedores (Anthropic/OpenAI, con fallback automatico via
`litellm`), cache de respuestas sobre Redis y logging estructurado (`structlog`).

Ejercicios de las Sesiones 2, 3 y 4 del Master en AI Engineering (LIDR).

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
│   │   └── estimations.py       # POST /api/v1/estimate, POST /api/v1/estimate/stream
│   ├── services/
│   │   ├── llm_service.py       # renderiza el prompt + orquesta cache/wrapper
│   │   ├── llm_wrapper.py       # abstraccion de proveedores (litellm) + fallback
│   │   ├── cache_service.py     # cache exact-match sobre Redis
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

Son tests de las plantillas de prompt (`app/prompts/estimation/v1/`): comprueban que
el render incluye la descripcion, que `output_format`/`detail_level` cambian el texto
del system prompt, que `reference_projects` es opcional y que `v2` usa delimitadores
distintos a `v1`. No llaman a ningun LLM ni a Redis: corren en milisegundos.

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
