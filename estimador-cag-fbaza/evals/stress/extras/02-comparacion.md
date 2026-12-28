# Extra 2 · Comparación entre los dos stress tests

> Material adicional: el ejercicio no lo pedía. Lo obligatorio está en [`REPORT.md`](../REPORT.md) y [`results.csv`](../results.csv).

## En pocas palabras

Medimos el programa, lo mejoramos y lo volvimos a medir con los mismos mensajes. Ahora:

- **Es más rápido, más barato y recuerda mejor.** Los datos lo muestran con claridad.
- **Atiende a varios usuarios a la vez**, en vez de ponerlos en cola.
- **Acepta documentos**, que antes lo rompían, y usa lo que lee. Pero lo olvida pronto.
- **No calcula mejor las horas.** En la prueba de calidad aprueba menos casos que antes.

En resumen: aguanta mucho mejor las conversaciones largas, pero sigue calculando de menos en los proyectos grandes.

Los tiempos son de las respuestas en texto normal. En la aplicación, que muestra una tabla de tareas, tarda más, y no hay medición anterior con la que compararla.

## Cómo se han comparado

Dos cosas solo se pueden comparar si se han medido igual. El primer test medía únicamente la respuesta principal, sin contar la llamada que toma las notas de la memoria. El segundo mide las dos. Por eso hay dos tablas:

1. **Solo la respuesta principal:** compara el primer test completo con el segundo.
2. **Todas las llamadas:** compara el segundo test con una prueba pequeña (piloto) del programa antiguo que sí lo medía todo.

## Tabla 1: solo la respuesta principal

Texto normal y memoria sencilla en los dos casos.

| Qué se mide | Conversación | Antes | Ahora | Cambio |
|---|---|---|---|---|
| Tiempo de los mensajes lentos (P95) | `growing` | 9,6 s | 4,5 s | −54 % |
| | `pivot` | 15,0 s | 4,2 s | −72 % |
| | `contradiction` | 17,7 s | 4,8 s | −73 % |
| Coste de 20 mensajes | `growing` | 0,157 $ | 0,106 $ | −32 % |
| | `pivot` | 0,190 $ | 0,108 $ | −43 % |
| | `contradiction` | 0,216 $ | 0,113 $ | −48 % |
| Turno 20 frente al turno 1 | `growing` | × 1,9 | × 1,3 | Crece menos |
| | `pivot` | × 2,7 | × 1,5 | Crece menos |
| | `contradiction` | × 3,3 | × 1,3 | Crece menos |
| Documentos que responden | 5, 20, 50 y 100 KB | 0 de 4 tamaños | 4 de 4 tamaños | Arreglado |
| Datos del documento que usa al contestar | 5, 20 y 100 KB | Ninguno: fallaba | 21 de los 21 que lee | Arreglado |
| Datos que recuerda dos mensajes después | 5, 20 y 100 KB | Ninguno: fallaba | 12 de 21 | **Pendiente** |

**¿Puede ser casualidad?** El programa antiguo se midió tres veces. En las tres conversaciones, el resultado nuevo es mejor que la **mejor** de esas tres veces, tanto en tiempo como en coste. Eso hace muy difícil que sea suerte, aunque con la memoria sencilla solo hay una medición nueva de cada conversación.

**El programa antiguo variaba mucho de una vez a otra**, así que el tamaño de la mejora depende de con qué se compare. Los porcentajes de la tabla usan las tres veces juntas. Comparado solo con la mejor de las tres, en `contradiction` el tiempo baja un 43 %, no un 73 %, y el coste, un 30 %, no un 48 %.

## Tabla 2: todas las llamadas

Conversación `contradiction`, con la memoria del modelo.

| Qué se mide | Antes (1 vez) | Ahora (3 veces) |
|---|---|---|
| Coste de 20 mensajes | 0,454 $ | 0,157 $ y 0,172 $ (1) |
| Tiempo de los mensajes lentos (P95) | 37,7 s | 8,0 s |
| Turno 20 frente al turno 1 | × 5,5 | × 1,56 y × 1,86 |
| Notas de la memoria cortadas | 18 de 20 mensajes | Ninguna |
| Comprobaciones de memoria correctas | 5 de 31 | Todas, 91 de 91 |

(1) La tercera repetición se paró en el mensaje 19, así que no sirve para comparar 20 mensajes.

La última fila es la mejora más importante. Antes el programa **fallaba en silencio**: decía que el presupuesto era de 30.000 € cuando ya se había corregido a 80.000 €. Ahora guarda el dato nuevo y quita el viejo.

## Varios usuarios a la vez: ráfagas

Las tablas anteriores miden una sola conversación. ¿Y si varios usuarios escriben en el mismo momento? A eso se lo llama **ráfaga** (*burst*). Lo probamos con el modelo real: cada usuario envía el primer mensaje de `growing` en el mismo instante.

| Usuarios a la vez | Antes: espera el último | Ahora: espera el último |
|---|---|---|
| 1 | 12,7 s | 7,8 s |
| 5 | 59,7 s | 8,3 s |
| 10 | 117,5 s | 7,1 s |
| 20 | No se midió | 7,9 s |

- **Antes había cola, como en una tienda con una sola caja.** Mientras el programa esperaba la respuesta del modelo para un usuario, no atendía a nadie más. Cada usuario añadía unos 12 segundos a la espera.
- **Ahora se atiende a todos a la vez.** Cada petición espera en su propio hilo (`run_in_threadpool`) y no bloquea a las demás.
- **El proveedor aguantó.** Contestó los 52 mensajes, sin rechazar ninguno y sin usar el proveedor de reserva.

**Cómo leerlo:**

- La espera incluye la llamada que toma las notas de la memoria. Por eso, con un solo usuario, sale más que en la tabla 1.
- Cada ráfaga se hizo una sola vez. Que con 10 usuarios se espere menos que con 1 es variación normal del modelo, no una mejora.
- Para medirlo se quitó el límite de 30 peticiones por minuto desde la misma conexión. Con el límite puesto, el programa rechaza las que sobran, a propósito.
- No sabemos qué pasaría con más de 20 usuarios.

Datos: [`rafagas_v1.csv`](../rafagas_v1.csv) y [`rafagas_v2.csv`](../rafagas_v2.csv). Programa: [`rafagas.py`](../rafagas.py).

## Por qué ha mejorado

| Lo que pasaba | Lo que se cambió | Lo que se ve ahora |
|---|---|---|
| El límite contaba mensajes, no lo largos que eran | Límite de 2.500 tokens de historial | Lo que lee deja de crecer sin parar |
| Las respuestas eran cada vez más largas | Las instrucciones fijan una extensión máxima | En `contradiction`, de 924 a 376 tokens de media |
| La memoria se reescribía entera y no cabía | Solo se apuntan los cambios | Ninguna nota cortada |
| Los documentos chocaban con un tope de 2.000 caracteres | Tienen su propio límite, 60.000, y un aviso | Los cinco tamaños responden |

**De dónde viene el ahorro:** una parte, de que las respuestas son más cortas. El modelo tarda sobre todo por lo que escribe, y se paga tanto lo que lee como lo que escribe. Como se cambiaron varias cosas a la vez, no podemos decir cuánto aporta cada una.

## Lo que no ha mejorado: la calidad

Que un programa sea rápido no quiere decir que acierte. Para comprobar el acierto hay otra prueba, con 22 encargos de los que ya sabemos qué respuesta sería razonable (*golden dataset*).

| Versión de las instrucciones | Casos aprobados |
|---|---|
| Versión 1, la del primer stress test | 21 de 22 |
| Versión 4, la del segundo | 16 de 22 |

¿Qué pasa en los 6 que fallan?

- **En 3 proyectos grandes se queda corto:** calcula menos trabajo del esperado (casos 10, 12 y 14). El 12 también fallaba con la versión 1. Este es el problema de verdad.
- **En 3 encargos confusos o imposibles no da ninguna cifra** (casos 18, 20 y 21): en dos hace preguntas y en otro solo explica que no es viable.

Sobre esos últimos hay algo que contar. Pensándolo bien, si alguien pide «una web como la de otro» sin decir más, **lo correcto es preguntar**. Así que añadimos un segundo criterio que lo da por bueno. Con él, los dos casos en los que pregunta pasan a estar bien y la nota sube a **18 de 22**. Pero ese criterio se decidió **después** de ver los resultados. Por eso damos las dos notas, y la que cuenta es la primera: **la versión 4 no alcanzó los 21 casos que nos habíamos puesto como mínimo**.

Entonces, ¿por qué la usamos en el segundo test? Porque es la única que mantiene la misma estimación durante toda la conversación, y eso era lo que queríamos probar. La decisión, los intentos y sus notas están en el [protocolo](../PROTOCOLO.md#por-qué-v4-sin-aprobar).

## Qué significa esto para RAG

El primer informe decía dos cosas, y ahora las hemos podido comprobar:

1. **«Las conversaciones largas se arreglan sin RAG».** Confirmado en parte: con límites mejores, el tiempo y el coste crecen mucho menos, aunque el coste aún no cumple nuestro criterio (el turno 20 cuesta entre 1,50 y 1,86 veces el primero).
2. **«Los documentos grandes sí lo necesitan».** Confirmado con datos. Del PDF de 100 KB solo se lee una quinta parte, así que no ve lo que hay en medio ni al final. Aun así, ese mensaje cuesta 5,5 veces lo que uno sin documento. Y con los PDF de 5 y 20 KB, que sí lee enteros, dos mensajes después ha olvidado la mitad de los datos (9 de 18).

RAG ataca los tres problemas a la vez: guarda el documento entero, busca solo el trozo que responde a la pregunta y puede volver a buscarlo en cualquier mensaje. La [prueba con datos dentro de los documentos](01-segundo-stress-test.md#usa-de-verdad-lo-que-lee) sirve para comprobarlo: con RAG deberían aparecer todos.

## Qué haríamos ahora

1. Mejorar las estimaciones de los proyectos grandes y volver a pasar los 22 casos.
2. Hacer más rápida la aplicación cuando la usa una persona. Ahí la respuesta es una tabla de tareas, no texto normal, y tarda más: unos 8 segundos lo habitual y 15,6 los mensajes lentos.
3. Probar RAG con los documentos y compararlo con estos mismos datos.
