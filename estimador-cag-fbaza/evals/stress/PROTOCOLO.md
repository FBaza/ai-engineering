# Protocolo del stress test: versión 1 frente a versión 2

Escrito el 25/12/2026, antes de medir, para no ajustar las conclusiones a los números.

## Qué se compara

- **Versión 1**: el código de `app/` en el tag `stress-test-v1`, sin cambios.
- **Versión 2**: el código tras las mejoras, tag `stress-test-v2`.
- Mismos escenarios, métricas y modelo (`claude-haiku-4-5`).

### Datos de cada versión (plan reducido para no pagar dos veces lo ya medido)

| | Versión 1 (ya medida) | Versión 2 |
|---|---|---|
| Memoria heurística | `results.csv`: 3 escenarios × 3 repeticiones | 3 escenarios × 1 repetición |
| Memoria LLM | `results_piloto_v1.csv`: `contradiction` × 1 | `contradiction` × 3 |
| Adjuntos | `results.csv`: 5 tamaños × 3 | 5 tamaños × 1 |

- `results.csv` no incluye la llamada de memoria. Para compararlo se usa la columna `cost_usd` (llamada principal) en las dos versiones; el coste total solo se compara con el piloto.
- La versión 1 tiene una sola repetición con memoria LLM. Si la versión 2 no queda claramente fuera de ese valor, se repite la versión 1 antes de concluir nada.
- La versión 2 usa el prompt `v3` y reconoce tres tecnologías móviles más (Flutter, Kotlin, Swift). `flutter` aparece en `pivot`, así que ese acierto de la heurística no demuestra por sí solo una mejora general.

## Qué se mide

- **Coste y latencia totales del turno**: todas las llamadas al LLM, incluida la de memoria. La latencia es la suma de las llamadas; si la versión 2 las hace en paralelo, se dirá aparte.
- **Memoria**: cada una por separado, heurística y LLM. El contenido completo se guarda en el CSV para poder revisarlo.
- **Memoria cortada**: turnos en que el extractor termina con `finish_reason=length`.

## Qué cuenta como mejora

| Dimensión | Criterio para la versión 2 |
|---|---|
| Coste | El turno 20 cuesta como mucho 1,5 veces el turno 1, en los tres escenarios |
| Latencia | El P95 baja al menos un 25 % en `pivot` y `contradiction` |
| Memoria LLM | 0 turnos cortados y al menos un 95 % de comprobaciones correctas |
| Respuesta | 0 respuestas cortadas por llegar al máximo de tokens (añadido tras el piloto, antes del test completo) |
| Adjuntos | Los cinco tamaños responden sin error 500 |
| Calidad | El golden dataset no pierde ningún caso que hoy pasa |

Donde haya varias repeticiones, una diferencia solo se da por real si los rangos no se solapan. Con una sola, se presenta como indicio. Los criterios que no se cumplan se publican igual.
