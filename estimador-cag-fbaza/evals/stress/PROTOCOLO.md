# Protocolo del stress test: versión 1 frente a versión 2

Escrito el 25/12/2026 y actualizado el 27/12/2026, antes de medir, para no ajustar las conclusiones a los números. Los cambios del 27/12 están al final.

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
| Formato de la pantalla | No se midió | `contradiction` × 1 |

- `results.csv` no incluye la llamada de memoria. Para compararlo se usa la columna `cost_usd` (llamada principal) en las dos versiones; el coste total solo se compara con el piloto.
- La versión 1 tiene una sola repetición con memoria LLM. Si la versión 2 no queda claramente fuera de ese valor, se repite la versión 1 antes de concluir nada.
- La versión 2 usa el prompt `v4` **si antes supera la prueba de calidad**. Si no la supera, se decide qué versión se mide y se anota aquí antes de ejecutar.
- Los mensajes son los mismos en las dos versiones. En `scenarios.py` solo cambiaron las comprobaciones de memoria.
- La conversación en el formato de la pantalla no tiene equivalente en la versión 1: describe la versión 2, no la compara.

## Qué se mide

- **Coste y latencia totales del turno**: todas las llamadas al LLM, incluida la de memoria. La latencia es la suma de las llamadas; si la versión 2 las hace en paralelo, se dirá aparte.
- **Memoria**: cada una por separado, heurística y LLM. El contenido completo se guarda en el CSV para poder revisarlo.
- **Memoria cortada**: turnos en que el extractor termina con `finish_reason=length`.
- **Coherencia en la pantalla**: las horas de cada turno, comparadas con las del anterior y con la suma de sus tareas.

## Qué cuenta como mejora

| Dimensión | Criterio para la versión 2 |
|---|---|
| Coste | El turno 20 cuesta como mucho 1,5 veces el turno 1, en los tres escenarios |
| Latencia | El P95 baja al menos un 25 % en `pivot` y `contradiction` |
| Memoria LLM | 0 turnos cortados y al menos un 95 % de comprobaciones correctas |
| Respuesta | 0 respuestas cortadas por llegar al máximo de tokens (añadido tras el piloto, antes del test completo) |
| Adjuntos | Los cinco tamaños responden sin error 500 |
| Coherencia en la pantalla | Los turnos 2, 3 y 8 (equipo y presupuesto) no mueven las horas, los demás no las bajan y las tareas suman el total |
| Calidad | El golden dataset no pierde ningún caso que hoy pasa |

Donde haya varias repeticiones, una diferencia solo se da por real si los rangos no se solapan. Con una sola, se presenta como indicio. Los criterios que no se cumplan se publican igual.

## Cómo se ejecuta

En tres partes, con un tope de gasto cada una (1,55 USD en total; previsto, unos 1,25). El programa se niega a sobrescribir un CSV existente.

```
uv run python -m evals.stress.run --prompt-version v4 --repeats 1 --max-cost 0.65 --output evals/stress/results_v2_heuristica.csv
uv run python -m evals.stress.run --prompt-version v4 --repeats 3 --scenarios contradiction --memory llm_extractor --attachment-sizes "" --max-cost 0.55 --output evals/stress/results_v2_llm.csv
uv run python -m evals.stress.run --prompt-version v4 --scenarios "" --attachment-sizes "" --screen 1 --max-cost 0.35 --output evals/stress/results_v2_pantalla.csv
```

Se ejecuta en el mismo proceso, como la versión 1. El modo servidor (`--http`) funciona, comprobado el 27/12 con 6 mensajes, pero no mide la memoria ni aplica el tope.

## Límites conocidos antes de medir

- **Prueba previa ya vista**: `results_v2_llm_1.csv` (`contradiction` × 1, prompt v3, 25/12). Su turno 20 costó 1,52 veces el primero contando todas las llamadas, que es lo que mira el criterio, y 1,62 sin la de memoria, así que ya se sabe que el criterio de coste está al límite. No se cambia por eso.
- **La v4 añade la regla de la duración** a las instrucciones, lo que alarga un poco cada mensaje.
- **La conversación de la pantalla se hace una sola vez**: es un indicio.

## Cambios del 27/12/2026

Del prompt v3 al v4, condicionado a la prueba de calidad; conversación en el formato de la pantalla con su criterio de coherencia; comandos, topes y límites. Los demás criterios no se han tocado.
