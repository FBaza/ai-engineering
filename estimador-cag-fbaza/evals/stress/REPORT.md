# Stress test del CAG — medir dónde rompe

Sesión 6 ("Fundamentos de data driven AI"), ejercicio "Stress test del CAG: medir dónde rompe". Baseline cuantitativo del sistema CAG actual de `estimador-cag-fbaza/` (Sesiones 2-5), antes de comparar contra RAG en el directo.

> **Revisión del 25/12/2026.** La primera versión atribuía la degradación al crecimiento de `additional_facts`. Era incorrecto: la prueba usó la memoria heurística, que no tiene ese campo, así que nunca llegó al prompt. Los datos de `results.csv` no han cambiado; sí las conclusiones y la lectura de la memoria.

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
| `pivot` | 60/60 | 7.450 ms | 15.046 ms | $0,1897 | 0% / 0% | `flutter` se retiene; `react` no concluyente (ver "Límites de esta medición") |
| `contradiction` | 60/60 | 8.556 ms | 17.749 ms | $0,2162 | 0% / 0% | No concluyente (ver "Límites de esta medición") |
| `attachment_probe` (0 KB) | 3/3 | — | — | $0,0157 (3 turnos) | 0% / 0% | n/a |
| `attachment_probe` (5/20/50/100 KB) | 0/12 | — | — | — | — | n/a — **los 4 tamaños rompen antes de llamar al LLM** (ver "Hallazgos adicionales") |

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

La latencia casi se **triplica** (5.944 → 16.938 ms) entre el tramo de 2-3,5K tokens y el de más de 9K, pero los tokens de entrada no son la causa directa. La latencia sigue a los tokens de **salida** (correlación 0,987, frente a 0,754 con los de entrada):

| `tokens_out` | n | Latencia media |
|---|---|---|
| < 500 | 29 | 5.220 ms |
| 500 – 700 | 71 | 6.568 ms |
| 700 – 900 | 45 | 8.576 ms |
| 900 – 1.200 | 18 | 11.211 ms |
| ≥ 1.200 | 20 | 15.538 ms |

### Coste acumulado vs turno (promedio de 3 repeticiones por escenario)

| Turno | `growing` | `pivot` | `contradiction` |
|---|---|---|---|
| 1 | $0,0053 | $0,0050 | $0,0051 |
| 5 | $0,0281 | $0,0308 | $0,0306 |
| 10 | $0,0679 | $0,0765 | $0,0794 |
| 15 | $0,1105 | $0,1279 | $0,1402 |
| 20 | $0,1566 | $0,1897 | $0,2162 |

Turno a turno, sin acumular, el turno 20 cuesta **1,9** veces lo que el turno 1 en `growing`, **2,7** en `pivot` y **3,3** en `contradiction`.

### `MemoryDriftMetric` vs N (turno de comprobación)

| Escenario / hecho | Turno 1-5 | Turno 8-10 | Turno 12-16 | Turno 20 |
|---|---|---|---|---|
| `growing` / `aurora` (nombre, turno 1) | ✅ | ✅ | ✅ | ✅ |
| `pivot` / `flutter` (stack nuevo, turno 5) | ✅ (desde t5) | ✅ | ✅ | ✅ |
| `pivot` / `react` (stack descartado) | no concluyente | no concluyente | no concluyente | no concluyente |
| `contradiction` / presupuesto (30.000 → 80.000 €) | no concluyente | no concluyente | no concluyente | no concluyente |

✅ = el hecho aparece en al menos una de las dos memorias.

## Hallazgos

**¿A partir de qué turno empieza a romperse mi CAG, y qué domina la degradación?** No hay un turno de ruptura, sino una subida continua de coste y latencia: el turno 20 cuesta entre 1,9 y 3,3 veces lo que el turno 1. La causa es el **historial**, que está acotado en número de mensajes (12) pero no en tokens. Las respuestas del modelo se alargan (de 675 a 1.490 tokens en `contradiction`), cada una vuelve a entrar en el prompt durante los seis turnos siguientes y eso va acompañado de respuestas aún más largas. La suma de las seis respuestas anteriores explica casi por completo los tokens de entrada (correlación 0,999), con una base fija de unos 2.000 tokens. Donde las respuestas apenas crecen (`growing`), la entrada casi se estabiliza al llenarse la ventana; donde se duplican (`contradiction`), sigue subiendo hasta el final. Limitar mensajes no equivale a limitar contexto.

**¿Qué constituiría un caso límite que justifica saltar a RAG?** El historial no lo es: se resuelve dentro del CAG con un presupuesto de tokens y respuestas más cortas. El caso límite está en los **documentos**: un PDF de 100 KB produce 288.148 caracteres, y meterlos enteros en cada turno no es viable en coste ni en latencia, aunque se corrija el límite de 2.000 caracteres que hoy los rechaza. Ahí sí compensa recuperar solo los fragmentos relevantes.

### Límites de esta medición

- **El coste y la latencia no incluyen la llamada que extrae la memoria.** `turn_observed` solo mide la llamada principal, así que las cifras de este informe son un mínimo.
- **La métrica no reconocía la misma cifra escrita de otra forma** (buscaba `30000`; el extractor escribe `30.000 EUR`) y miraba las dos memorias juntas. Por eso `react` y el presupuesto figuran como no concluyentes.
- **Al repetir los 8 primeros turnos se vio un fallo real:** el extractor tiene un máximo de 500 tokens de salida. Al superarlo (turno 3-4), el JSON llega cortado, se descarta, y la memoria del LLM queda congelada sin que el usuario lo note. Es un caso de degradación silenciosa.

### Hallazgos adicionales encontrados en adjuntos (Experimento B), no corregidos durante esta medición

- **`EstimationRequest.description` (`max_length=2000`, Sesión 4) rompe con cualquier adjunto no trivial**: los 4 PDFs sintéticos (5, 20, 50, 100 KB) extraen entre 13.458 y 288.148 caracteres de texto — muy por encima del límite — y las 12 peticiones correspondientes (4 tamaños × 3 repeticiones) fallan el 100% de las veces, sin excepción. Los adjuntos (Sesión 5) nunca se habían probado con contenido de tamaño realista.
- **Ese límite ni siquiera produce un 422 limpio**: la construcción de `EstimationRequest` en `app/routers/sessions.py::estimate_in_session()` vive fuera de cualquier `try/except`, así que el `ValidationError` de Pydantic se propaga como excepción sin manejar en vez de traducirse a una respuesta HTTP — un bug de robustez real, independiente del límite en sí.
- Ninguno de los dos se corrige en este ejercicio (el enunciado prohíbe "optimizar el CAG" durante la medición); quedan en `BACKLOG.md` del proyecto de seguimiento con prioridad alta para después del 10/01/2027.

## Datos crudos

`evals/stress/results.csv` — 195 filas (183 turnos completados con éxito, 12 fallos de validación del Experimento B), una fila por turno/petición, con las 13 columnas de `turn_observed` más `scenario_id`, `repeat_index`, `attachment_size_kb`, `http_status`, `crashed`, `error`, `latency_budget_passed`, `cost_budget_passed` y `memory_drift_json`.
