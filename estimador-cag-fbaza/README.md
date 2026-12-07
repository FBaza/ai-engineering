# Estimador CAG

Servicio que recibe la transcripcion de una reunion con un cliente y devuelve una
estimacion de software generada por un LLM, usando arquitectura **CAG** (Context
Augmented Generation): el contexto de referencia (ejemplos de estimaciones previas)
viaja integro en el prompt de cada llamada, sin base de datos ni recuperacion.

Incluye una interfaz conversacional en Streamlit (chat + streaming), un wrapper de
abstraccion de proveedores (Anthropic/OpenAI, con fallback automatico via `litellm`),
cache de respuestas sobre Redis y logging estructurado (`structlog`).

Ejercicios de las Sesiones 2 y 3 del Master en AI Engineering (LIDR).

## Estructura

```
estimador-cag-fbaza/
├── streamlit_app.py            # interfaz de chat (Streamlit) - punto de entrada principal
├── docker-compose.yml          # levanta Redis (cache)
├── app/
│   ├── main.py                 # app FastAPI, incluye el router, GET /health
│   ├── config.py                # configuracion (Pydantic BaseSettings, .env)
│   ├── logging_config.py        # logging estructurado (structlog)
│   ├── routers/
│   │   └── estimations.py       # POST /api/v1/estimate, POST /api/v1/estimate/stream
│   ├── services/
│   │   ├── llm_service.py       # prompt CAG + orquesta cache/wrapper
│   │   ├── llm_wrapper.py       # abstraccion de proveedores (litellm) + fallback
│   │   ├── cache_service.py     # cache exact-match sobre Redis
│   │   └── pricing.py           # calculo de coste aproximado
│   ├── schemas/
│   │   └── estimation.py        # request/response (Pydantic)
│   └── context/
│       └── examples.py          # ejemplos de estimacion (contexto CAG)
├── transcripcion_ejemplo.md     # transcripcion de ejemplo usada como input de prueba
├── .env.example
└── pyproject.toml
```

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
3. **Arrancar la interfaz de chat**:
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

## Comprobar que el cache esta funcionando

Pega la misma transcripcion dos veces en el chat:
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
  -d '{"transcription": "En la reunion con el equipo de marketing, el cliente explico que necesita una landing page con formulario de contacto, integracion con su CRM actual (HubSpot), y una seccion de blog con editor WYSIWYG. El plazo ideal seria tenerlo listo en 4 semanas. El diseno ya existe en Figma."}'
```

Ver `transcripcion_ejemplo.md` para otro ejemplo de transcripcion de entrada.

## Notas de arquitectura

- `streamlit_app.py` es la cara visible (Sesion 3); `app/main.py` expone la misma
  logica por HTTP (Sesion 2). Los dos llaman a las mismas funciones de `app/services/`,
  sin duplicar logica.
- `routers/` solo valida y delega: no construye prompts ni llama al LLM directamente.
- `services/llm_service.py` contiene la logica de negocio: construye el system prompt
  CAG (con los ejemplos de `context/`) y decide si hace falta llamar al LLM o ya hay
  respuesta en cache.
- `services/llm_wrapper.py` abstrae el proveedor (Anthropic/OpenAI via `litellm`), con
  fallback automatico al proveedor secundario si el principal falla.
- `services/cache_service.py` es un cache "exact match" sobre Redis: solo hay acierto
  si la transcripcion, el modelo y el system prompt coinciden exactamente con una
  llamada anterior.
- `context/` es hoy estatico; es el punto de sustitucion limpio hacia RAG en modulos
  posteriores del programa.
- Las claves de API nunca van en el codigo: se cargan desde `.env` (en `.gitignore`).
