# Stress test del CAG — medir dónde rompe

Sesión 6 ("Fundamentos de data driven AI"), ejercicio "Stress test del CAG: medir dónde rompe". Baseline cuantitativo del sistema CAG actual de `estimador-cag-fbaza/` (Sesiones 2-5), antes de comparar contra RAG en el directo.

## Metodología (resumen)

Dos experimentos independientes en vez de un único cruce combinatorio (ver `DECISIONS.md` D-059 del proyecto de seguimiento para el razonamiento completo y las adaptaciones de arquitectura):

- **Experimento A — deriva de turnos**: 3 escenarios de 20 turnos (`growing`, `pivot`, `contradiction`), sin adjunto, × 3 repeticiones = 180 turnos.
- **Experimento B — deriva de adjuntos**: 5 tamaños (0, 5, 20, 50, 100 KB) × 3 repeticiones = 15 peticiones, un turno fijo cada una.

Runner **in-process** (`httpx.AsyncClient` + `ASGITransport` sobre `app.main:app`, `evals/stress/run.py`), no contra un servidor HTTP separado: permite leer `project_metadata_heuristica`/`project_metadata_llm` directamente de la sesión para `MemoryDriftMetric`, sin inventar el endpoint de debug `GET /sessions/{id}` que asume el enunciado (esta arquitectura no lo tiene). Presupuestos de ejemplo usados para `LatencyBudgetMetric`/`CostBudgetMetric`: 8000 ms y $0.02 por turno.

**Dos campos del evento `turn_observed` son siempre 0, a propósito**: `anchors_count` y `summary_chars` — esta arquitectura no implementa anclas ni resumen acumulativo (D-046, aparcado sin fecha). No es un hueco del arnés, es información real sobre el sistema medido.

## Tabla resumen

| Escenario | Turnos OK | Latencia P50 | Latencia P95 | Coste acumulado (medio, 20 turnos) | Cache hit (exact/semantic) | Retención correcta del fact-tracker |
|---|---|---|---|---|---|---|
| `growing` | 60/60 | 6.093 ms | 9.614 ms | $0,1566 | 0% / 0% | 100% (`project_name` sobrevive 20 turnos) |
| `pivot` | 60/60 | 7.450 ms | 15.046 ms | $0,1897 | 0% / 0% | 100% del hecho nuevo (`flutter`) — **pero el descartado (`react`) nunca desaparece**, ver hallazgo 2 |
| `contradiction` | 60/60 | 8.556 ms | 17.749 ms | $0,2162 | 0% / 0% | 0% — ni el valor original (30000€) ni el corregido (80000€) aparecen nunca en memoria |
| `attachment_probe` (0 KB) | 3/3 | — | — | $0,0157 (3 turnos) | 0% / 0% | n/a |
| `attachment_probe` (5/20/50/100 KB) | 0/12 | — | — | — | — | n/a — **los 4 tamaños rompen antes de llamar al LLM** (ver hallazgo 3) |

Cache hit rate 0%/0% en los tres escenarios no es un fallo del arnés: el flujo de sesión (`generate_session_estimation()`) no pasa por `cache_service.py` por diseño (documentado en `README.md` desde la Sesión 5) — cada turno de una conversación es, por construcción, un cache miss garantizado. No hay caché semántica implementada (D-046).

## Tres curvas

### Latencia vs tokens de entrada (las 183 filas con `http_status=200`)

| `tokens_in` | n | Latencia media |
|---|---|---|
| 0 – 2.000 | 12 | 8.125 ms |
| 2.000 – 3.500 | 20 | 5.944 ms |
| 3.500 – 5.000 | 39 | 6.026 ms |
| 5.000 – 7.000 | 77 | 7.720 ms |
| 7.000 – 9.000 | 24 | 11.832 ms |
| > 9.000 | 11 | 16.938 ms |

Curva limpia y monótona a partir de 3.500 tokens: la latencia casi se **triplica** (5.944 → 16.938 ms) entre el bucket de 2-3,5K tokens y el de >9K.

### Coste acumulado vs turno (promedio de 3 repeticiones por escenario)

| Turno | `growing` | `pivot` | `contradiction` |
|---|---|---|---|
| 1 | $0,0053 | $0,0050 | $0,0051 |
| 5 | $0,0281 | $0,0308 | $0,0306 |
| 10 | $0,0679 | $0,0765 | $0,0794 |
| 15 | $0,1105 | $0,1279 | $0,1402 |
| 20 | $0,1566 | $0,1897 | $0,2162 |

El coste del turno 20 (promediado sobre toda la conversación hasta ahí) frente al turno 1 multiplica por **1,9x** (`growing`), **2,7x** (`pivot`) y **3,3x** (`contradiction`) el coste por turno aislado (ver detalle en la sección de hallazgos).

### `MemoryDriftMetric` vs N (turno de comprobación)

| Escenario / hecho | Turno 1-5 | Turno 8-10 | Turno 12-16 | Turno 20 |
|---|---|---|---|---|
| `growing` / `aurora` (nombre, turno 1) | ✅ | ✅ | ✅ | ✅ |
| `pivot` / `flutter` (stack nuevo, turno 5) | ✅ (desde t5) | ✅ | ✅ | ✅ |
| `pivot` / `react` (stack descartado, turnos 1-4) | — | ❌ (sigue presente) | ❌ (sigue presente) | ❌ (sigue presente) |
| `contradiction` / `30000` (presupuesto original, turno 3) | ❌ | ❌ | ❌ | ❌ |
| `contradiction` / `80000` (presupuesto corregido, turno 8) | — | ❌ (nunca llega a aparecer) | ❌ | ❌ |

(✅ = hecho encontrado en `project_metadata` combinada; ❌ = no encontrado. `react`/`30000`/`80000` usan ❌ con sentidos opuestos: para `react` es un fallo porque *debería* haber desaparecido; para los presupuestos es un fallo porque *debería* haber aparecido.)

## Hallazgos (dos párrafos + detalle)

**¿A partir de qué turno empieza a romperse mi CAG, y qué domina la degradación?** No es un turno concreto: es una curva continua dominada por **coste y latencia**, no por pérdida de memoria del historial bruto (la ventana deslizante funciona exactamente como está diseñada: `messages_in_window` nunca supera 12 en ninguno de los 180 turnos medidos). La causa raíz medida es que **`ProjectMetadata.additional_facts` (el campo que solo puede rellenar el extractor LLM) crece sin ningún mecanismo de poda**: en las sesiones inspeccionadas pasa de 5-10 hechos ya en el turno 1 a 6-14 en el turno 20, sin bajar nunca — y como todo ese bloque se inyecta en el `system_prompt` de cada turno, es el principal motor de que `tokens_in` crezca (y con él la latencia, que casi se triplica, y el coste por turno, que multiplica entre 1,9x y 3,3x el del turno 1). A diferencia del historial de mensajes (correctamente acotado) y de los campos estructurados de `ProjectMetadata` (correctamente limitados a un valor cada uno), `additional_facts` es la única pieza de memoria sin límite — el punto de ruptura real de este CAG no es "se llena el contexto" de forma abrupta, sino esta fuga lenta y silenciosa.

**¿Qué constituiría un caso límite que justifica saltar a RAG?** Dos hallazgos — ninguno relacionado con el tamaño del historial, ambos con la fiabilidad de lo que `ProjectMetadata` captura — son más urgentes que la propia pregunta de rendimiento: (1) el escenario `pivot` confirma en producción, con datos reales, el riesgo de falso positivo ya documentado en `DECISIONS.md` (D-045/D-052): `react`, el stack explícitamente descartado en el turno 5, **sigue presente en memoria en el turno 20** en las 3 repeticiones — probablemente porque una respuesta posterior del LLM vuelve a mencionarlo (p. ej. al comparar con el stack anterior) y la heurística, al escanear también el turno del asistente, lo vuelve a añadir sin que haya un nuevo patrón de descarte que lo quite. (2) El escenario `contradiction` muestra que ni el valor de presupuesto original (30.000€) ni el corregido (80.000€) llegan **nunca** a aparecer en ninguna de las dos memorias, en ninguna de las 3 repeticiones — el extractor LLM, pese a que su propio prompt le pide capturar "presupuesto" en `additional_facts`, no lo hizo ni una sola vez con una cifra concreta en este test. Si un producto real necesitara recordar con fiabilidad hechos numéricos puntuales (presupuestos, plazos, cantidades) a lo largo de una conversación larga, **este CAG ya falla hoy, independientemente del tamaño del historial** — ese es el caso límite real que justificaría mirar a RAG (o, más barato, corregir primero estos dos huecos de extracción antes de asumir que hace falta recuperación).

### Hallazgos adicionales encontrados en adjuntos (Experimento B), no corregidos durante esta medición

- **`EstimationRequest.description` (`max_length=2000`, Sesión 4) rompe con cualquier adjunto no trivial**: los 4 PDFs sintéticos (5, 20, 50, 100 KB) extraen entre 13.458 y 288.148 caracteres de texto — muy por encima del límite — y las 12 peticiones correspondientes (4 tamaños × 3 repeticiones) fallan el 100% de las veces, sin excepción. Los adjuntos (Sesión 5) nunca se habían probado con contenido de tamaño realista.
- **Ese límite ni siquiera produce un 422 limpio**: la construcción de `EstimationRequest` en `app/routers/sessions.py::estimate_in_session()` vive fuera de cualquier `try/except`, así que el `ValidationError` de Pydantic se propaga como excepción sin manejar en vez de traducirse a una respuesta HTTP — un bug de robustez real, independiente del límite en sí.
- Ninguno de los dos se corrige en este ejercicio (el enunciado prohíbe "optimizar el CAG" durante la medición); quedan en `BACKLOG.md` del proyecto de seguimiento con prioridad alta para después del 10/01/2027.

## Datos crudos

`evals/stress/results.csv` — 195 filas (183 turnos completados con éxito, 12 fallos de validación del Experimento B), una fila por turno/petición, con las 13 columnas de `turn_observed` más `scenario_id`, `repeat_index`, `attachment_size_kb`, `http_status`, `crashed`, `error`, `latency_budget_passed`, `cost_budget_passed` y `memory_drift_json`.
