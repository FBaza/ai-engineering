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
- La versión 2 usa el prompt `v4`, **aunque no ha superado la prueba de calidad**. Ver «Por qué v4 sin aprobar».
- Los mensajes son los mismos en las dos versiones. En `scenarios.py` solo cambiaron las comprobaciones de memoria.
- La conversación en el formato de la pantalla no tiene equivalente en la versión 1: describe la versión 2, no la compara.

## Qué se mide

- **Coste y latencia totales del turno**: todas las llamadas al LLM, incluida la de memoria. La latencia es la suma de las llamadas; si la versión 2 las hace en paralelo, se dirá aparte.
- **Memoria**: cada una por separado, heurística y LLM. El contenido completo se guarda en el CSV para poder revisarlo.
- **Memoria cortada**: turnos en que el extractor termina con `finish_reason=length`.
- **Coherencia en la pantalla**: las horas de cada turno, comparadas con las del anterior y con la suma de sus tareas.

## Qué cuenta como mejora

> Nota añadida después de medir: la explicación de cada criterio, con el motivo y el resultado, está en [«Los 7 criterios»](extras/01-segundo-stress-test.md#los-7-criterios). La tabla de abajo es la original.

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

En tres partes, con un tope de gasto cada una (1,39 USD en total; previsto, unos 1,25). El programa se niega a sobrescribir un CSV existente.

```
uv run python -m evals.stress.run --prompt-version v4 --repeats 1 --max-cost 0.59 --output evals/stress/results_v2_heuristica.csv
uv run python -m evals.stress.run --prompt-version v4 --repeats 3 --scenarios contradiction --memory llm_extractor --attachment-sizes "" --max-cost 0.48 --output evals/stress/results_v2_llm.csv
uv run python -m evals.stress.run --prompt-version v4 --scenarios "" --attachment-sizes "" --screen 1 --max-cost 0.32 --output evals/stress/results_v2_pantalla.csv
```

Se ejecuta en el mismo proceso, como la versión 1. El modo servidor (`--http`) funciona, comprobado el 27/12 con 6 mensajes, pero no mide la memoria ni aplica el tope.

## Prueba con documentos

Añadida el 27/12/2026, **después** de ver los resultados del segundo test y antes de ejecutarla. Los PDF del test son texto de relleno: miden tiempo y coste, pero no si el programa usa lo que lee.

- **Qué se hace**: PDF de 5, 20 y 100 KB con un requisito al principio, en medio y al final. Tres mensajes: se envía el PDF y se pregunta con qué programas hay que conectarse; se dice el equipo; se pregunta la versión de cada programa.
- **Configuración**: prompt `v4`, texto libre y memoria del modelo. Tres rondas, con tope de 0,42 USD (previsto, unos 0,38; aprobado, 0,45).
- **Criterio 1**: en el mismo mensaje, la respuesta cita al menos el 90 % de los programas que el código ha leído.
- **Criterio 2**: dos mensajes después, da al menos el 90 % de las versiones que el código leyó. **Se espera que no se cumpla**: el PDF ya no está en el historial y la memoria solo mira sus primeros 6.000 caracteres.
- **Lo no leído** se cuenta aparte: es el límite de 60.000 caracteres. Se revisa a mano si el programa avisa o se inventa el dato.
- La versión 1 no se repite: falla con todos los PDF.

```
uv run python -m evals.stress.documentos --max-cost 0.42 --output evals/stress/results_v2_documentos.csv
```

## Límites conocidos antes de medir

- **Prueba previa ya vista**: `results_v2_llm_1.csv` (`contradiction` × 1, prompt v3, 25/12). Su turno 20 costó 1,52 veces el primero contando todas las llamadas, que es lo que mira el criterio, y 1,62 sin la de memoria, así que ya se sabe que el criterio de coste está al límite. No se cambia por eso.
- **La v4 añade la regla de la duración** a las instrucciones, lo que alarga un poco cada mensaje.
- **La conversación de la pantalla se hace una sola vez**: es un indicio.

## Por qué v4 sin aprobar

El 27/12/2026, antes de ejecutar este test, se midió la calidad de v4. El mínimo eran 21 de 22 casos, lo que obtuvo v1, y no perder ninguno de los que v1 pasaba.

| Medición | Commit | 22 casos | 10 conversaciones |
|---|---|---|---|
| 1 | `7c73d1e` | 15 | No cumple |
| 2 | `3d330b4`, la que se somete a este test | 19 con el criterio nuevo (18 en la comprobación automática) | No cumple |
| 3 | `f590e36`, descartada | 11 con el criterio nuevo | No se repitieron |
| 4 | `cdc0578`, descartada | 17 con el criterio nuevo | No se repitieron |

- **Criterio nuevo**: en un encargo vago, contradictorio o imposible, preguntar en vez de dar una cifra es un acierto. El inicial era un error: suspendía respuestas correctas. Lo corrigió el autor del proyecto después de ver las dos primeras mediciones y antes de la tercera. La comprobación automática busca un signo de interrogación; el caso 18 pide los datos sin usarlo y se ha revisado a mano.
- **Mediciones 3 y 4**: se intentó que el estimador siguiera una regla explícita sobre cuándo preguntar. La primera redacción hacía que preguntara casi siempre. La segunda se paró una vez antes de terminar y se midió completa después, con el umbral fijado de antemano: se adoptaba con 18 o más, la nota automática de la medición 2 con el mismo criterio. Sacó 17 y se descartó. Un caso de diferencia en una sola ejecución no demuestra que sea peor. El código es el de la medición 2, en el que decide el modelo.
- **Ejecución interrumpida**: este test se lanzó una vez y se paró tras 4 mensajes, para hacer antes la medición 4. Esos datos no se usan.
- **Regla inicial**: si v4 no aprobaba, se usaba v3. Se cambió después de ver los resultados, porque v3 rehace la estimación en cada mensaje y nunca se ha medido, y el objetivo de la versión 2 es que la estimación no cambie sola.
- **Consecuencia**: el criterio de calidad de la tabla **no se cumple**, y así debe constar en el informe. Este test mide coste, latencia y memoria, no si las estimaciones son acertadas.

## Cambios del 27/12/2026

Del prompt v3 al v4, primero condicionado a la prueba de calidad y después sin esa condición; conversación en el formato de la pantalla con su criterio de coherencia; comandos, topes y límites. Los demás criterios de este test no se han tocado.
