# Extra 1 · Segundo stress test

> Material adicional: el ejercicio no lo pedía. Lo obligatorio está en [`REPORT.md`](../REPORT.md) y [`results.csv`](../results.csv).

## La idea

El [primer test](../REPORT.md) encontró tres problemas: el programa se volvía lento y caro al alargar la conversación, fallaba con los documentos y una de sus memorias se congelaba sin avisar.

Arreglamos esos problemas y repetimos el test **con los mismos mensajes**, para poder comparar los resultados.

**Resultado: cumple 5 de los [7 criterios](#los-7-criterios).** Es más rápido y más barato, y recuerda bien. No cumple el de coste (el turno 20 cuesta entre 1,50 y 1,86 veces lo que el primero; el máximo era 1,5) ni el de calidad (19 de 22 casos; hacían falta 21).

## Qué es igual y qué cambia

| | Primer test | Segundo test |
|---|---|---|
| Mensajes, documentos y modelo | Los mismos | Los mismos |
| Programa | Sin mejoras (`stress-test-v1`) | Mejorado (`stress-test-v2`) |
| Instrucciones para el modelo | Versión 1 | Versión 4 |
| Repeticiones | 3 de cada conversación | 1 de cada una y 3 más de `contradiction` |
| Conversación en el formato de la pantalla | No se midió | 1 de 20 mensajes |

Se repitió menos para gastar menos: el segundo test costó 1,31 $, y la prueba de los datos dentro de los documentos, 0,41 $ más. Por eso, donde solo hay una repetición, el resultado es un **indicio**, no una prueba definitiva.

Las tres repeticiones extra de `contradiction` son necesarias porque el programa lleva dos memorias a la vez:

- **La memoria sencilla (heurística):** busca palabras concretas con reglas fijas. No cuesta nada, pero entiende poco.
- **La memoria del modelo (LLM):** el propio modelo escribe las notas. Entiende mejor, pero cuesta una llamada más.

El programa usa solo una de las dos para contestar. El test grande usa la sencilla, como el primero. Las tres repeticiones usan la del modelo, que es la que lleva puesta por defecto.

## Los 7 criterios

| # | Criterio | Qué comprueba | Valor exigido | Por qué se eligió |
|---|---|---|---|---|
| 1 | **Tiempo** | Cuánto tardan los mensajes lentos (P95) en `pivot` y `contradiction` | Al menos un 25 % menos que en el primer test | Tardaban 15,0 y 17,7 s |
| 2 | **Coste** | Cuánto se encarece la conversación al alargarse | El turno 20 cuesta como mucho 1,5 veces el turno 1 | Costaba entre 1,9 y 3,3 veces |
| 3 | **Memoria del modelo** | Si guarda los datos y los corrige | 0 notas cortadas y al menos un 95 % de aciertos | Se cortaban en 18 de 20 mensajes |
| 4 | **Respuestas** | Si llegan completas | 0 cortadas | En una prueba previa, algunas llegaban al máximo de tokens |
| 5 | **Documentos** | Si responde al recibir un PDF | Responden los cinco tamaños | Fallaban todos los PDF |
| 6 | **Pantalla** | Si la estimación es coherente entre mensajes | Las horas solo cambian con motivo y las tareas suman el total | Las horas cambiaban sin motivo |
| 7 | **Calidad** | Si las estimaciones siguen siendo razonables | No perder ninguno de los 21 casos, de 22, que ya se aprobaban | Ir más rápido no sirve si se estima peor |

Los criterios y sus valores son una elección nuestra, no un estándar: el ejercicio no pide un segundo test. Se escribieron **antes** de medir, en el [protocolo](../PROTOCOLO.md), para no ajustarlos a los resultados. El de calidad ya se sabía incumplido, porque esa prueba se hizo antes; decidimos seguir y contarlo ([motivo](../PROTOCOLO.md#por-qué-v4-sin-aprobar)).

### Qué ha salido

| # | Criterio | Resultado | ¿Cumple? |
|---|---|---|---|
| 1 | Tiempo | Un 72 % menos en `pivot` y un 73 % menos en `contradiction` | ✅ |
| 2 | Coste | Entre 1,50 y 1,86 veces | ❌ |
| 3 | Memoria del modelo | 0 cortadas y 100 % de aciertos | ✅ |
| 4 | Respuestas | 0 cortadas | ✅ |
| 5 | Documentos | Responden los cinco | ✅ |
| 6 | Pantalla | Bien en los 20 mensajes | ✅ |
| 7 | Calidad | Se aprueban 19 de 22; antes, 21 ([cómo se cuenta](02-comparacion.md#lo-que-no-ha-mejorado-la-calidad)) | ❌ |

## Resultados

Son 144 mensajes, todos con respuesta. Las cifras de esta tabla son de la respuesta principal, como en el primer test.

| Escenario | Memoria que usa | Mensajes | P50 | P95 | Coste por conversación |
|---|---|---|---|---|---|
| `growing` | Sencilla | 20 | 3,4 s | 4,5 s | 0,1057 $ |
| `pivot` | Sencilla | 20 | 3,7 s | 4,2 s | 0,1080 $ |
| `contradiction` | Sencilla | 20 | 4,0 s | 4,8 s | 0,1132 $ |
| `contradiction` | Del modelo | 59 | 3,8 s | 4,8 s | 0,1115 $, 0,1184 $ y 0,1082 $ (1) |

(1) La tercera repetición tiene 19 mensajes: el tope de gasto cortó el último. No se rellenó con un dato inventado.

Los 119 mensajes de estas conversaciones cumplen los dos límites del primer test, 8 segundos y 0,02 $. **Los documentos, no siempre:** todos cumplen el de tiempo, pero los PDF de 20, 50 y 100 KB pasan del de dinero, porque cuestan unos 0,023 $ por mensaje.

Esta vez también medimos lo que cuesta tomar las notas de la memoria. Con todo incluido, los mensajes lentos tardan unos 8 segundos y la conversación cuesta entre 0,157 $ y 0,172 $.

### El coste: por qué no cumple

Con todas las llamadas incluidas, el turno 20 cuesta esto en comparación con el primero:

| Conversación | Turno 20 frente al turno 1 | Límite |
|---|---|---|
| `growing` | × 1,54 | × 1,5 |
| `pivot` | × 1,58 | × 1,5 |
| `contradiction`, memoria sencilla | × 1,502 | × 1,5 |
| `contradiction`, memoria del modelo | × 1,56 y × 1,86 | × 1,5 |

En las conversaciones con la memoria sencilla se queda cerca; con la del modelo llega a 1,86. El criterio era 1,5 y no se cambia después de medir. Lo importante es que la bola de nieve se ha frenado: en la conversación `contradiction` con la memoria sencilla, lo que lee el modelo se mantiene alrededor de 4.000 tokens desde el turno 6. En el primer test seguía creciendo hasta pasar de 9.000.

### La memoria: una acierta todo y la otra no

| Memoria | Nombre («Aurora») | Cambio a Flutter | Presupuesto corregido |
|---|---|---|---|
| Del modelo | ✅ | ✅ | ✅ En las cuatro conversaciones |
| Sencilla | ✅ | ❌ No apunta Flutter | ❌ No apunta el presupuesto |

La sencilla solo reconoce lo que está en su lista de palabras. Por eso la que viene puesta por defecto es la del modelo.

### Los documentos: ya responde, pero no lo lee todo

| PDF | Caracteres leídos | Tiempo | Coste |
|---|---|---|---|
| Sin PDF | 0 | 5,5 s | 0,0042 $ |
| 5 KB | 13.540 | 5,5 s | 0,0083 $ |
| 20 KB | 59.318 | 6,0 s | 0,0230 $ |
| 50 KB | 60.163 | 5,3 s | 0,0228 $ |
| 100 KB | 60.164 | 6,3 s | 0,0233 $ |

El programa lee como mucho unos 60.000 caracteres y avisa de que ha cortado el resto. Del PDF más grande, que tiene 288.148, solo lee uno de cada cinco. Ya no se rompe, pero **sigue haciendo falta RAG** para los documentos largos.

### ¿Usa de verdad lo que lee?

Los PDF de arriba son texto de relleno. Sirven para medir el tiempo y el coste, pero no para saber si el programa entiende el documento. Así que hicimos una prueba más, con PDF que llevan tres datos dentro: **uno al principio, otro en medio y otro al final.**

Cada dato decía con qué programa hay que conectarse y qué versión usa el cliente. Preguntamos dos veces:

1. **Con el documento delante:** «¿con qué programas hay que conectarse?».
2. **Dos mensajes después:** «¿qué versión de cada programa usa el cliente?».

Lo repetimos tres veces con cada tamaño. En la tabla, «9 de 9» son 3 datos × 3 repeticiones:

| PDF | Datos que llega a leer | Los usa con el documento delante | Los recuerda dos mensajes después |
|---|---|---|---|
| 5 KB | 9 de 9 | 9 de 9 | 6 de 9: olvida el del final |
| 20 KB | 9 de 9 | 9 de 9 | 3 de 9: solo recuerda el del principio |
| 100 KB | **3 de 9:** solo el del principio | 3 de 3 | 3 de 3 |
| **Total** | 21 de 27 | **21 de 21 (100 %)** ✅ | **12 de 21 (57 %)** ❌ |

Antes de medir pedimos un 90 % en las dos últimas columnas. Cumple la primera y no la segunda, y así lo esperábamos.

**¿Por qué lo olvida?** Un documento ocupa mucho, así que el programa lo quita pronto de la conversación. Solo quedan las notas de la memoria, y esas notas se toman de los primeros 6.000 caracteres. Lo que está más adelante no llega a la memoria.

**Lo bueno:** cuando no recuerda una versión, no se la inventa. Lo dice y pregunta.

**Lo malo:** a veces echa la culpa al documento. Dice que el dato «no consta en la especificación», cuando sí estaba y lo ha olvidado. En dos respuestas llegó a decir que un programa del documento era una suposición suya. Eso es **fallar en silencio**: quien lo lee se lo puede creer.

**Y otro aviso que falta:** con el PDF de 100 KB, la pantalla avisa de que está cortado. Pero la respuesta del modelo no lo dejó claro ninguna de las tres veces, aunque se lo pedimos en las instrucciones.

### La pantalla: coherente, pero más lenta

Las pruebas anteriores piden la respuesta en texto normal. La pantalla del programa pide algo más difícil: una tabla ordenada de tareas (*structured output*). Por eso repetimos `contradiction` en ese formato.

- **Coherencia:** los 20 mensajes están bien. Al decir el equipo o el presupuesto, las horas no se mueven. Al pedir algo nuevo, suben, de 190 a 696 horas en total.
- **Frases:** en 2 de las 20 respuestas, la frase dice un total distinto del de la tabla (468 en vez de 456, y 630 en vez de 640). La tabla es la correcta: la calcula el programa.
- **Tiempo:** es más lenta. Lo normal son 8,1 s y los mensajes lentos llegan a 15,6 s. Solo 10 de 20 cumplen el límite de 8 segundos.

Esta conversación no se midió en el primer test, así que no podemos decir si ha mejorado.

## Lo que este test no demuestra

- **No dice si las estimaciones aciertan.** Eso lo mira la prueba de los 22 casos, que está en la [comparación](02-comparacion.md).
- **La prueba de los datos dentro de los documentos es sencilla.** Son datos claros en un texto de relleno, y las respuestas en texto normal. Un documento real es más difícil.
- **Hay pocas repeticiones.** Cuando hay una sola, el resultado es un indicio.
- **No separa cada mejora.** Se cambiaron varias cosas a la vez, así que medimos el efecto del conjunto.

## Datos y cómo repetirlo

- Los datos, sin retocar: [`results_v2_heuristica.csv`](../results_v2_heuristica.csv), [`results_v2_llm.csv`](../results_v2_llm.csv), [`results_v2_pantalla.csv`](../results_v2_pantalla.csv) y, para los datos dentro de los documentos, [`results_v2_documentos.csv`](../results_v2_documentos.csv).
- Los criterios y las órdenes exactas: [`PROTOCOLO.md`](../PROTOCOLO.md).
- Cada orden lleva un tope de gasto (`--max-cost`). Si se alcanza, el test se para solo.
