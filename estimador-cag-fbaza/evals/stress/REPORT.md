# Stress test del CAG: medir dónde rompe

**Qué es esto.** Tenemos un programa que calcula cuántas horas y cuánto dinero cuesta hacer una aplicación. Se habla con él como en un chat. Para no perder el hilo, en cada mensaje vuelve a leer sus instrucciones, las notas que ha tomado y la parte reciente de la conversación. A esa forma de trabajar se la llama **CAG** (*Cache-Augmented Generation*): todo lo que necesita viaja dentro de cada pregunta.

**Qué queremos saber.** Si la conversación se alarga o le damos documentos grandes, ¿se vuelve lento?, ¿sale caro?, ¿olvida cosas? Forzarlo a propósito para medirlo es un *stress test*.

**Qué ha salido:**

- **Se vuelve lento y caro poco a poco.** En la conversación más difícil, el mensaje 20 cuesta 3,3 veces lo que el primero. Desde el mensaje 8 tarda más de 8 segundos.
- **Con documentos se rompe de golpe.** Falla con los cuatro tamaños probados.
- **Recuerda el nombre del proyecto** hasta el final, pero una parte de su memoria deja de funcionar sin avisar.

**Y además (no lo pedía el ejercicio):** arreglamos lo que falló y repetimos el test. En la conversación más difícil, los mensajes lentos pasan de 17,7 a 4,8 segundos y el coste baja un 48 %. Ya acepta documentos y atiende a varios usuarios a la vez. [Ver el trabajo adicional](#trabajo-adicional-no-lo-pedía-el-ejercicio).

El documento tiene dos partes: la [primera](#parte-1-el-informe) es el informe que pide el ejercicio; la [segunda](#parte-2-explicaciones-y-detalles) lo explica con más detalle.

# Parte 1. El informe

## Cómo se ha medido

Son dos pruebas separadas, para saber qué causa cada problema: 195 mediciones con el modelo `claude-haiku-4-5`, todas en [`results.csv`](results.csv).

| Prueba | Qué se hace | Mediciones |
|---|---|---|
| **Conversaciones largas** | 3 conversaciones de 20 mensajes, repetidas 3 veces, sin documentos | 180 |
| **Documentos** | El mismo mensaje con un PDF de 0, 5, 20, 50 y 100 KB, repetido 3 veces | 15 |

El ejercicio propone cruzar las tres conversaciones con los cinco tamaños de documento. Las separamos a propósito: si se alarga la charla y se añade un documento a la vez, no se sabe cuál de los dos causa el problema.

Cada conversación pone a prueba algo distinto:

- **`growing` (crece):** cada mensaje pide algo más. ¿Recordará el nombre del proyecto, que solo se dice al principio?
- **`pivot` (cambia de idea):** en el mensaje 5 se cambia una tecnología, React, por otra, Flutter. ¿Se enterará?
- **`contradiction` (se contradice):** el presupuesto es de 30.000 € en el mensaje 3 y de 80.000 € en el 8. ¿Con cuál se quedará?

Antes de medir pusimos dos **límites** por mensaje: tardar **8 segundos** como mucho y costar **0,02 $** como mucho. Así no hay que discutir si «va lento»: cada mensaje cumple el límite o no lo cumple. En inglés, a estos límites se los llama *budgets* (*latency budget* para el tiempo y *cost budget* para el dinero). El ejercicio pide poner límites, pero no dice cuáles: estos valores son un ejemplo elegido por nosotros. En un proyecto real los fijaría el cliente.

## Tabla resumen

- **P50** es el tiempo normal: la mitad de los mensajes tarda menos.
- **P95** es el tiempo de los mensajes lentos: solo 5 de cada 100 tardan más.
- **Recall** es la parte de los datos importantes que sigue recordando.

| Escenario | Adjunto | Mensajes contestados | P50 latencia | P95 latencia | Coste total | Coste por conversación | Caché exacta | Caché semántica | Recall medio |
|---|---|---|---|---|---|---|---|---|---|
| `growing` | 0 KB | 60/60 | 6,1 s | 9,6 s | 0,4697 $ | 0,1566 $ | 0 % | 0 % | 100 % |
| `pivot` | 0 KB | 60/60 | 7,5 s | 15,0 s | 0,5691 $ | 0,1897 $ | 0 % | 0 % | 100 % (1) |
| `contradiction` | 0 KB | 60/60 | 8,6 s | 17,7 s | 0,6486 $ | 0,2162 $ | 0 % | 0 % | No válido (2) |
| `attachment_probe` | 0 KB | 3/3 | 9,0 s | 9,1 s | 0,0162 $ | — | 0 % | 0 % | — |
| `attachment_probe` | 5 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 20 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 50 KB | **0/3** | — | — | — | — | — | — | — |
| `attachment_probe` | 100 KB | **0/3** | — | — | — | — | — | — | — |

(1) Es el dato de la tecnología nueva, Flutter. La antigua, React, también sigue apareciendo en la memoria hasta el final: no se ve que la olvide. Esta comprobación no es del todo fiable, porque «react» ya salía en el mensaje 1, antes de que el usuario lo nombrara.

(2) La comprobación dio un 0 %, pero estaba mal hecha: buscaba `30000` y la memoria escribe `30.000 EUR`. Se explica en «Límites».

**¿Cumple los límites?** El de dinero, casi siempre: 179 de 180 mensajes. El de tiempo, no: lo cumplen 44 de 60 mensajes en `growing`, 38 de 60 en `pivot` y 25 de 60 en `contradiction`.

**¿Por qué la caché está al 0 %?** Porque en el chat no se usa, a propósito. Se explica en [«La caché»](#la-caché).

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

**Los mensajes largos tardan más por lo que el modelo escribe, no por lo que lee.** Se explica en [«El tiempo: leer y escribir»](#el-tiempo-leer-y-escribir), junto con el motivo de que la primera fila tarde más que la segunda.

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

**¿Por qué los mensajes cuestan cada vez más?** Porque se paga por lo que el modelo lee (1 $ por millón de tokens) y por lo que escribe (5 $ por millón), y las dos cosas crecen. En el mensaje 20 de `contradiction`, leer cuesta 0,0093 $ y escribir, 0,0075 $: más de la mitad del coste es volver a leer lo anterior y las instrucciones.

### 3. Recall frente a N (`MemoryDriftMetric`)

N es el turno en el que se comprueba si aún recuerda el dato.

| Dato que debe recordar | N = 1 | N = 5 | N = 10 | N = 15 | N = 20 |
|---|---|---|---|---|---|
| Nombre del proyecto, «Aurora» (`growing`, turno 1) | 100 % | 100 % | 100 % | 100 % | 100 % |
| Tecnología nueva, «Flutter» (`pivot`, turno 5) | — | 100 % | 100 % | 100 % | 100 % |
| Presupuesto (`contradiction`, turnos 3 y 8) | — | No válido | No válido | No válido | No válido |

**Este 100 % hay que leerlo con cuidado:** solo dos de los cinco datos comprobados dan un resultado fiable. Se explica en [«Cómo leer los resultados de memoria»](#cómo-leer-los-resultados-de-memoria).

## Dónde empieza a romperse mi CAG y por qué

**No hay un mensaje en el que todo se rompa: se desgasta poco a poco, y lo que domina es el tiempo y el coste.** El tiempo medio supera los 8 segundos de forma continua desde el turno 8 en `contradiction` y desde el 13 en `pivot`; en `growing`, solo en el primero y en el último. El coste del turno 20 multiplica por 3,3 el del turno 1 en el peor caso. La causa es una bola de nieve: en las dos conversaciones más duras, el programa escribe respuestas cada vez más largas (en `contradiction`, de 675 a 1.490 tokens de media) y en cada mensaje vuelve a leer las seis últimas. **Escribir más es lo que lo hace lento; escribir más y releer más es lo que lo hace caro.** Teníamos un límite de **mensajes**, pero no de **tokens**. Es como limitar una mochila a seis libros sin mirar lo gordos que son.

**Lo que justificaría pasar a RAG son los documentos, no las conversaciones largas.** La bola de nieve se puede frenar sin cambiar de sistema, con un límite de tokens y respuestas más cortas. Con los documentos no basta: el PDF de 100 KB contiene 288.148 caracteres, unos 90.000 tokens. Solo leerlo costaría unos 0,09 $ en cada mensaje, más de cuatro veces nuestro límite de 0,02 $. Si además sería más lento, no lo hemos podido medir. Hoy ni siquiera llega a leerlo, porque el programa solo acepta 2.000 caracteres y falla en las 12 pruebas con PDF. Quitar ese tope no lo resolvería. **RAG** (*Retrieval-Augmented Generation*) busca y lee solo los trozos útiles: es como usar el índice de un libro en vez de leerlo entero para cada pregunta.

---

# Parte 2. Explicaciones y detalles

## La caché

**¿Por qué la caché está al 0 %?** Una caché es como una libreta donde se guardan las respuestas ya dadas. Si se repite una pregunta, se copia la respuesta de la libreta: sale al momento y no hay que volver a pagarla. Hay dos tipos:

- **Exacta:** solo sirve si la pregunta es idéntica, letra por letra.
- **Semántica:** sirve también si significa lo mismo con otras palabras.

Un 0 % quiere decir que ninguna respuesta salió de la libreta: el modelo las escribió todas desde cero. En el chat es a propósito, porque la misma frase puede necesitar respuestas distintas según lo hablado antes. Si alguien pregunta «¿y cuánto costaría con pagos?», la respuesta para una tienda no vale para una clínica.

El programa sí usa la caché exacta cuando se pide una sola estimación, sin conversación, pero eso no se mide aquí. La semántica no está programada.

## El tiempo: leer y escribir

De cada mensaje sabemos cuánto leyó, cuánto escribió y cuánto tardó **en total**; no tenemos por separado el tiempo de leer y el de escribir. La **correlación** mide si dos de esos datos suben y bajan juntos, y 1 significa que van siempre a la par:

- **Lo que escribe** (`tokens_out`) y el tiempo total: **0,987**.
- **Lo que lee** (`tokens_in`) y el tiempo total: **0,754**. Parece alta, pero engaña: en las conversaciones largas hay más que leer y, a la vez, las respuestas son más largas. Si se comparan respuestas igual de largas, los mensajes que más leen no tardan más, al menos hasta unos 10.000 tokens.

En resumen: tarda más por lo que **escribe**, y cuesta más por las dos cosas, porque también se paga lo que **lee**.

**¿Por qué la primera fila tarda más que la segunda?** Si el tiempo dependiera de la lectura, la primera fila debería ser la más rápida, porque es la que menos lee. Y no lo es: tarda 8,1 segundos, y la segunda, 5,9. En esa fila están los mensajes con los que **empieza** cada conversación:

- **Lee poco**, porque todavía no hay nada hablado antes.
- **Escribe bastante** (692 tokens de media, frente a 526 en la segunda fila), porque tiene que hacer la estimación entera desde cero.

Como lo que más tiempo lleva es escribir, tarda más. En los mensajes siguientes suele escribir algo menos, y por eso baja el tiempo. Después las respuestas se van alargando y vuelve a subir.

## Cómo leer los resultados de memoria

**Este 100 % hay que leerlo con cuidado.** Se comprobaron cinco datos, pero solo dos dan un resultado fiable: Aurora y Flutter. Son nombres, fáciles de recordar y de encontrar. No demuestra que la memoria funcione bien en general. Lo más difícil, cambiar un dato viejo por otro nuevo, no quedó bien medido: con el presupuesto, la comprobación buscaba mal el número, y «React», la tecnología antigua, seguía apareciendo hasta el final.

## Dos formas de fallar

- **Fallar con ruido (*fail hard*).** Con los documentos sale un error. Es molesto, pero se ve y se puede arreglar.
- **Fallar en silencio (*silent degradation*).** Una de las dos memorias del programa, la que escribe el propio modelo, tiene un máximo de 500 tokens. Al repetir la conversación `contradiction` ([datos](results_piloto_v1.csv)) se vio que, desde el turno 3, sus notas no cabían, llegaban cortadas y se tiraban. La memoria se quedaba congelada y nadie lo notaba.

La segunda es más peligrosa: el programa sigue contestando con seguridad, pero con datos viejos.

## Límites de esta medición

- **El tiempo y el coste reales son mayores.** Solo se mide la respuesta principal, no la llamada que toma las notas de la memoria.
- **La comprobación del presupuesto no era válida**, por la diferencia entre `30000` y `30.000 EUR`. Los datos no se han tocado; la métrica se corrigió después.
- **No se pudo medir si recuerda el contenido de los documentos**, porque fallaron todos. Se midió después, con el programa mejorado ([resultado](extras/01-segundo-stress-test.md#usa-de-verdad-lo-que-lee)).
- **Las conversaciones se midieron de una en una.** Una **ráfaga** (*burst*) es otra cosa: varios usuarios que escriben a la vez. Las probamos después, con el modelo real y una sola vez por tamaño. Este programa atiende de uno en uno: con 10 usuarios a la vez, el último esperó 117 segundos ([resultado](extras/02-comparacion.md#varios-usuarios-a-la-vez-ráfagas)).
- **Las cifras salen del modo *in-process*.** El modo servidor (`--http`) se probó entero, con las 195 mediciones y sin errores, pero con el programa mejorado y un modelo simulado: demuestra que funciona, no cuánto tarda ni cuánto cuesta.
- **`anchors_count` y `summary_chars` valen siempre 0.** Este programa no tiene anclas ni resumen de la conversación.

## Dónde está cada cosa

| Lo que pide el ejercicio | Dónde |
|---|---|
| Un evento `turn_observed` por mensaje, con 13 campos | [`app/schemas/estimation.py`](../../app/schemas/estimation.py) (`TurnObservation`) y [`app/services/llm_service.py`](../../app/services/llm_service.py) |
| Las tres conversaciones y los datos que hay que recordar | [`scenarios.py`](scenarios.py) |
| Los PDF de prueba, que se generan y no se suben | [`fixtures/build_pdfs.py`](fixtures/build_pdfs.py) |
| Las tres métricas y sus pruebas | [`metrics.py`](metrics.py) y [`tests/test_stress_metrics.py`](../../tests/test_stress_metrics.py) |
| El programa que lo ejecuta todo | [`run.py`](run.py) |

## Dos decisiones que el ejercicio pide justificar

### Dónde se guardan las métricas

Una métrica es una comprobación automática. El proyecto ya tenía un archivo con las suyas, que revisan **si la estimación es buena**: que las sumas cuadren, que las horas sean razonables...

Las tres nuevas revisan otra cosa: **cómo se comportó el programa en cada mensaje**, es decir, cuánto tardó, cuánto costó y si recordaba el dato.

### Cómo se conecta el test con el estimador

| | Dentro del programa (*in-process*) | Contra un servidor (`--http`) |
|---|---|---|
| Cómo funciona | El test y el estimador se ejecutan juntos | El estimador está en marcha aparte y el test le envía mensajes, como haría un usuario |
| Qué puede ver | La respuesta **y la memoria interna** | Solo la respuesta |
| ¿Mide tiempo y coste? | Sí | Sí |
| ¿Mide si recuerda los datos? | **Sí** | No |

### En resumen

- **Las tres métricas nuevas van en un archivo propio**, [`evals/stress/metrics.py`](metrics.py). Las que ya existían, en [`evals/metrics.py`](../metrics.py), comprueban si la estimación es buena; estas comprueban cuánto tarda, cuánto cuesta y qué recuerda el programa en cada mensaje. Todas devuelven el resultado en el mismo formato (`MetricResult`: nombre, nota, si pasa o no, y detalles).
- **El test se ejecuta junto con el estimador, en el mismo proceso** (*in-process*). Así puede leer su memoria interna y comprobar si recuerda los datos. También funciona contra un servidor en marcha, con la opción `--http`, pero entonces solo ve las respuestas: mide el tiempo y el coste, no la memoria.

---

## Trabajo adicional (no lo pedía el ejercicio)

El ejercicio pide **medir sin mejorar**, y así se hizo: todo lo anterior describe el programa antes de tocarlo (etiqueta `stress-test-v1`). Después nos preguntamos: *si arreglamos lo que ha fallado, ¿se nota?* Esto es lo que añadimos para responder:

| Extra | Qué aporta | Resultado |
|---|---|---|
| [Segundo stress test](extras/01-segundo-stress-test.md) | Repite las mismas conversaciones con el programa mejorado y con los criterios escritos antes de medir | Cumple 5 de los [7 criterios](extras/01-segundo-stress-test.md#los-7-criterios). No cumple el de calidad (19 de 22 casos; hacían falta 21) ni el de coste: el mensaje 20 cuesta más de 1,5 veces lo que el primero |
| [Comparación entre los dos](extras/02-comparacion.md) | Pone el antes y el después en la misma tabla | En `contradiction`, los mensajes lentos pasan de 17,7 a 4,8 s y la conversación cuesta un 48 % menos |
| [Ráfagas](extras/02-comparacion.md#varios-usuarios-a-la-vez-ráfagas) | Varios usuarios escriben a la vez, con los dos programas | Con 10 usuarios, el último esperaba 117 s y ahora espera 7 s |
| [Memoria que se corrige](extras/03-mejoras-del-estimador.md#1-una-memoria-que-no-se-congela) | Ya no se congela, y cambia el dato viejo por el nuevo | De 5 de 31 comprobaciones correctas a todas |
| [Control de cambios](extras/03-mejoras-del-estimador.md#3-cambios-que-se-pueden-seguir) | Si solo se pregunta algo, las horas no se mueven; si se añade algo, se ve qué ha cambiado | Coherente en los 20 mensajes de la prueba |
| [Diez conversaciones de calidad](extras/03-mejoras-del-estimador.md#7-más-pruebas-de-calidad) | Comprueban charlas completas, no solo mensajes sueltos | Descubrieron fallos que la prueba de mensajes sueltos no veía |

**También hay algo que no mejoró:** la nueva versión acierta menos en la prueba de calidad (19 de 22 casos, frente a 21). Lo explicamos en la [comparación](extras/02-comparacion.md#lo-que-no-ha-mejorado-la-calidad).
