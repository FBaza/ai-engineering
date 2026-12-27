# Stress test del CAG: medir dónde rompe

**Qué es esto.** Tenemos un programa que calcula cuántas horas y cuánto dinero cuesta hacer una aplicación. Se habla con él como en un chat. Para no perder el hilo, en cada mensaje vuelve a leer sus instrucciones, las notas que ha tomado y la parte reciente de la conversación. A esa forma de trabajar se la llama **CAG** (*Cache-Augmented Generation*): todo lo que necesita viaja dentro de cada pregunta.

**Qué queremos saber.** Si la conversación se alarga o le damos documentos grandes, ¿se vuelve lento?, ¿sale caro?, ¿olvida cosas? Forzarlo a propósito para medirlo es un *stress test*.

**Qué ha salido:**

- **Se vuelve lento y caro poco a poco.** En la conversación más difícil, el mensaje 20 cuesta 3,3 veces lo que el primero. Desde el mensaje 8 tarda más de 8 segundos.
- **Con documentos se rompe de golpe.** Falla con los cuatro tamaños probados.
- **Recuerda el nombre del proyecto** hasta el final, pero una parte de su memoria deja de funcionar sin avisar.

## Cómo se ha medido

Son dos pruebas separadas, para saber qué causa cada problema: 195 mediciones con el modelo `claude-haiku-4-5`, todas en [`results.csv`](results.csv).

| Prueba | Qué se hace | Mediciones |
|---|---|---|
| **Conversaciones largas** | 3 conversaciones de 20 mensajes, repetidas 3 veces, sin documentos | 180 |
| **Documentos** | El mismo mensaje con un PDF de 0, 5, 20, 50 y 100 KB, repetido 3 veces | 15 |

Cada conversación pone a prueba algo distinto:

- **`growing` (crece):** cada mensaje pide algo más. ¿Recordará el nombre del proyecto, que solo se dice al principio?
- **`pivot` (cambia de idea):** en el mensaje 5 se cambia una tecnología, React, por otra, Flutter. ¿Se enterará?
- **`contradiction` (se contradice):** el presupuesto es de 30.000 € en el mensaje 3 y de 80.000 € en el 8. ¿Con cuál se quedará?

Un **presupuesto** es el máximo que aceptamos: aquí, **8 segundos** y **0,02 $** por mensaje. Así, «va lento» deja de ser una opinión: o cumple o no cumple.

## Tabla resumen

- **P50** es el tiempo normal: la mitad de los mensajes tarda menos.
- **P95** es el tiempo de los mensajes lentos: solo 5 de cada 100 tardan más.
- **Recall** es la parte de los datos importantes que sigue recordando.

| Escenario | Adjunto | Respuestas correctas | P50 latencia | P95 latencia | Coste total | Coste por conversación | Caché exacta | Caché semántica | Recall medio |
|---|---|---|---|---|---|---|---|---|---|
| `growing` | 0 KB | 60/60 | 6,1 s | 9,6 s | 0,4697 $ | 0,1566 $ | 0 % | 0 % | 100 % |
| `pivot` | 0 KB | 60/60 | 7,5 s | 15,0 s | 0,5691 $ | 0,1897 $ | 0 % | 0 % | 100 % (1) |
| `contradiction` | 0 KB | 60/60 | 8,6 s | 17,7 s | 0,6486 $ | 0,2162 $ | 0 % | 0 % | No válido (2) |
| `attachment_probe` | 0 KB | 3/3 | 9,0 s | 9,1 s | 0,0162 $ | — | 0 % | 0 % | — |
| `attachment_probe` | 5 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 20 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 50 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 100 KB | **0/3** | — | — | — | — | — | — | — |

(1) Recuerda la tecnología nueva, Flutter. Esta medición no permite saber si olvida la antigua, React.

(2) La comprobación dio un 0 %, pero estaba mal hecha: buscaba `30000` y la memoria escribe `30.000 EUR`. Se explica en «Límites».

**¿Cumple los presupuestos?** El de dinero, casi siempre: 179 de 180 mensajes. El de tiempo, no: lo cumplen 44 de 60 mensajes en `growing`, 38 de 60 en `pivot` y 25 de 60 en `contradiction`.

**¿Por qué la caché está al 0 %?** Una caché reutiliza respuestas ya dadas. En un chat cada mensaje es distinto, así que aquí no se usa, a propósito.

## Tres curvas

### 1. Latencia frente a tokens

Un **token** es un trozo de palabra: así mide el modelo lo que lee y lo que escribe.

| Tokens que lee (`tokens_in`) | Mensajes | Tiempo medio |
|---|---|---|
| Menos de 2.000 | 12 | 8,1 s |
| 2.000 – 3.500 | 20 | 5,9 s |
| 3.500 – 5.000 | 39 | 6,0 s |
| 5.000 – 7.000 | 77 | 7,7 s |
| 7.000 – 9.000 | 24 | 11,8 s |
| Más de 9.000 | 11 | 16,9 s |

Cuanto más lee, más tarda, pero sobre todo tarda por lo que **escribe**: el tiempo va casi pegado a los tokens de salida (correlación de 0,987, donde 1 es el máximo) y menos a los de entrada (0,754). Por eso el primer tramo es lento: son los primeros mensajes, con respuestas largas.

### 2. Coste acumulado frente a turno

Media de las tres repeticiones. Un turno es un mensaje con su respuesta.

| Turno | `growing` | `pivot` | `contradiction` |
|---|---|---|---|
| 1 | 0,0053 $ | 0,0050 $ | 0,0051 $ |
| 5 | 0,0281 $ | 0,0308 $ | 0,0306 $ |
| 10 | 0,0679 $ | 0,0765 $ | 0,0794 $ |
| 15 | 0,1105 $ | 0,1279 $ | 0,1402 $ |
| 20 | 0,1566 $ | 0,1897 $ | 0,2162 $ |
| **Turno 20 frente al turno 1** | **× 1,9** | **× 2,7** | **× 3,3** |

### 3. Recall frente a N (`MemoryDriftMetric`)

N es el turno en el que se comprueba si aún recuerda el dato.

| Dato que debe recordar | N = 1 | N = 5 | N = 10 | N = 15 | N = 20 |
|---|---|---|---|---|---|
| Nombre del proyecto, «Aurora» (`growing`, turno 1) | 100 % | 100 % | 100 % | 100 % | 100 % |
| Tecnología nueva, «Flutter» (`pivot`, turno 5) | — | 100 % | 100 % | 100 % | 100 % |
| Presupuesto (`contradiction`, turnos 3 y 8) | — | No válido | No válido | No válido | No válido |

## Dónde empieza a romperse mi CAG y por qué

**No hay un mensaje en el que todo se rompa: se desgasta poco a poco, y lo que domina es el tiempo y el coste.** El tiempo medio supera los 8 segundos de forma continua desde el turno 8 en `contradiction` y desde el 13 en `pivot`; en `growing`, solo en el primero y en el último. El coste del turno 20 multiplica por 3,3 el del turno 1 en el peor caso. La causa es una bola de nieve: el programa relee sus seis últimas respuestas y, en las dos conversaciones más duras, cada vez escribe respuestas más largas (en `contradiction`, de 675 a 1.490 tokens de media). Teníamos un límite de **mensajes**, pero no de **tokens**. Es como limitar una mochila a seis libros sin mirar lo gordos que son.

**Lo que justificaría pasar a RAG son los documentos, no las conversaciones largas.** La bola de nieve se puede frenar sin cambiar de sistema, con un límite de tokens y respuestas más cortas. Con los documentos no basta: el PDF de 100 KB contiene 288.148 caracteres, y leerlo entero en cada mensaje sería lento y caro. Hoy ni siquiera llega a leerlo, porque el programa solo acepta 2.000 caracteres y falla en las 12 pruebas con PDF. Quitar ese tope no lo resolvería. **RAG** (*Retrieval-Augmented Generation*) busca y lee solo los trozos útiles: es como usar el índice de un libro en vez de leerlo entero para cada pregunta.

## Dos formas de fallar

- **Fallar con ruido (*fail hard*).** Con los documentos sale un error. Es molesto, pero se ve y se puede arreglar.
- **Fallar en silencio (*silent degradation*).** Una de las dos memorias del programa, la que escribe el propio modelo, tiene un máximo de 500 tokens. Al repetir la conversación `contradiction` ([datos](results_piloto_v1.csv)) se vio que, desde el turno 3, sus notas no cabían, llegaban cortadas y se tiraban. La memoria se quedaba congelada y nadie lo notaba.

La segunda es más peligrosa: el programa sigue contestando con seguridad, pero con datos viejos.

## Límites de esta medición

- **El tiempo y el coste reales son mayores.** Solo se mide la respuesta principal, no la llamada que toma las notas de la memoria.
- **La comprobación del presupuesto no era válida**, por la diferencia entre `30000` y `30.000 EUR`. Los datos no se han tocado; la métrica se corrigió después.
- **No se pudo medir si recuerda el contenido de los documentos**, porque fallaron todos. Se midió después, con el programa mejorado ([resultado](extras/01-segundo-stress-test.md#usa-de-verdad-lo-que-lee)).
- **`anchors_count` y `summary_chars` valen siempre 0.** Este programa no tiene anclas ni resumen de la conversación.

## Dónde está cada cosa

| Lo que pide el ejercicio | Dónde |
|---|---|
| Un evento `turn_observed` por mensaje, con 13 campos | [`app/schemas/estimation.py`](../../app/schemas/estimation.py) (`TurnObservation`) y [`app/services/llm_service.py`](../../app/services/llm_service.py) |
| Las tres conversaciones y los datos que hay que recordar | [`scenarios.py`](scenarios.py) |
| Los PDF de prueba, que se generan y no se suben | [`fixtures/build_pdfs.py`](fixtures/build_pdfs.py) |
| Las tres métricas y sus pruebas | [`metrics.py`](metrics.py) y [`tests/test_stress_metrics.py`](../../tests/test_stress_metrics.py) |
| El programa que lo ejecuta todo | [`run.py`](run.py) |

Dos decisiones que el ejercicio pide justificar:

- **Las métricas van en un archivo propio** porque miran cada mensaje y no la estimación. Usan el mismo formato que las demás (`MetricResult`).
- **El test se ejecuta dentro del programa** (*in-process*) para poder leer la memoria. Con `--http` funciona contra un servidor aparte, pero no la mide.

---

## Trabajo adicional (no lo pedía el ejercicio)

El ejercicio pide **medir sin mejorar**, y así se hizo: todo lo anterior describe el programa antes de tocarlo (etiqueta `stress-test-v1`). Después nos preguntamos: *si arreglamos lo que ha fallado, ¿se nota?* Esto es lo que añadimos para responder:

| Extra | Qué aporta | Resultado |
|---|---|---|
| [Segundo stress test](extras/01-segundo-stress-test.md) | Repite las mismas conversaciones con el programa mejorado y con los criterios escritos antes de medir | Cumple 5 de 7 criterios |
| [Comparación entre los dos](extras/02-comparacion.md) | Pone el antes y el después en la misma tabla | En `contradiction`, los mensajes lentos pasan de 17,7 a 4,8 s y la conversación cuesta un 48 % menos |
| [Memoria que se corrige](extras/03-mejoras-del-estimador.md#1-una-memoria-que-no-se-congela) | Ya no se congela, y cambia el dato viejo por el nuevo | De 5 de 31 comprobaciones correctas a todas |
| [Control de cambios](extras/03-mejoras-del-estimador.md#3-cambios-que-se-pueden-seguir) | Si solo se pregunta algo, las horas no se mueven; si se añade algo, se ve qué ha cambiado | Coherente en los 20 mensajes de la prueba |
| [Diez conversaciones de calidad](extras/03-mejoras-del-estimador.md#7-más-pruebas-de-calidad) | Comprueban charlas completas, no solo mensajes sueltos | Descubrieron fallos que la prueba de mensajes sueltos no veía |

**También hay algo que no mejoró:** la nueva versión acierta menos en la prueba de calidad (16 de 22 casos, frente a 21). Lo explicamos en la [comparación](extras/02-comparacion.md#lo-que-no-ha-mejorado-la-calidad).
