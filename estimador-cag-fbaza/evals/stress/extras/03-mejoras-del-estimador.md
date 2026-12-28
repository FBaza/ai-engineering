# Extra 3 · Las mejoras del estimador

> Material adicional: el ejercicio no lo pedía. Lo obligatorio está en [`REPORT.md`](../REPORT.md) y [`results.csv`](../results.csv).

El primer test enseñó dónde se rompía el programa. Aquí contamos **qué arreglamos, cómo y cómo sabemos que funciona**. Las mejoras van en orden: primero lo que el test había roto, luego lo que descubrimos al usarlo y al final lo que evita que se vuelva a romper.

Las mejoras 3, 4 y 5 solo actúan con la **versión 4** de las instrucciones, que es la que viene puesta. La elegimos aunque no alcanzó la nota de calidad, porque es la única que mantiene la misma estimación durante toda la conversación. En la pantalla se puede cambiar de versión con el **Modo técnico**.

## 1. Una memoria que no se congela

**El problema.** El programa toma notas de lo importante: el nombre, el equipo, el presupuesto. En cada mensaje las reescribía todas. Cuando eran muchas no cabían, llegaban cortadas y se perdían.

**El arreglo.** Ahora solo apunta lo que cambia. Si un dato se corrige, el nuevo sustituye al viejo en un solo paso. Y si alguna vez no puede guardar las notas, la pantalla avisa.

**Término técnico:** memoria incremental, con una operación de corrección única (`MemoryUpdate` en [`app/sessions.py`](../../../app/sessions.py)).

**Cómo sabemos que funciona.** De 5 de 31 comprobaciones correctas a todas ([comparación](02-comparacion.md)).

## 2. Conversaciones y documentos con límite

**El problema.** El límite de la conversación contaba mensajes, no lo largos que eran. Y los documentos chocaban con un tope pensado para mensajes cortos.

**El arreglo.** Cada cosa tiene ahora su propio límite: 2.500 tokens para la conversación y 60.000 caracteres para los documentos. Si se corta un documento o se dejan de recordar los primeros mensajes, el programa lo dice.

**Término técnico:** límite de contexto, en inglés *context budget* (`MAX_HISTORY_TOKENS` y `MAX_ATTACHMENT_CHARS` en [`app/config.py`](../../../app/config.py)). Las entradas no válidas devuelven un error claro (422) en vez de romper el servidor (500).

**Cómo sabemos que funciona.** Los cinco tamaños de documento responden, el coste crece mucho menos y el programa usa todos los datos que lee (21 de 21). Lo que falta es que no los olvide: dos mensajes después recuerda 12.

## 3. Cambios que se pueden seguir

**El problema.** Lo descubrimos hablando con el programa: cada respuesta era una estimación nueva. Preguntabas «¿por qué cuesta eso?» y las horas cambiaban solas.

**El arreglo.** Ahora hay **una sola estimación por conversación**, hecha de tareas numeradas. El modelo propone un cambio («la tarea 3 pasa de 20 a 28 horas, por esto») y el programa lo aplica. Si solo se hace una pregunta, no se toca nada. Quien lo usa ve qué ha cambiado y por qué.

**Término técnico:** control de versiones de la estimación, con cambios validados y aplicados por el código ([`app/estimaciones.py`](../../../app/estimaciones.py)).

**Cómo sabemos que funciona.** En las conversaciones de calidad, ninguna de las 19 preguntas movió las horas. En la pantalla, los 20 mensajes del segundo test son coherentes.

## 4. Las cuentas las hace el programa, no el modelo

**El problema.** Un modelo de lenguaje es bueno con las palabras y regular con las sumas. A veces la frase decía un total y la tabla otro.

**El arreglo.** El modelo propone las tareas y sus horas. El programa suma, calcula el precio y calcula las semanas con una regla fija:

> semanas = horas ÷ (personas × 35 horas útiles por semana), redondeando hacia arriba

*Ejemplo:* 292 horas entre 2 personas son 4,2 semanas; se cuentan 5. A eso se le añade un margen de hasta un 10 % más: por ejemplo, 900 horas entre 2 personas son de 13 a 15 semanas. Si nadie dice cuántas personas hay, se supone que son 2 y se avisa.

En las frases, el modelo ya no escribe el total: deja un hueco y el programa lo rellena.

**Término técnico:** cálculo determinista y marcadores sustituidos por el código ([`app/totales.py`](../../../app/totales.py)).

**Cómo sabemos que funciona.** Las tablas suman bien en las 49 comprobaciones. En las frases quedan errores, porque a veces el modelo escribe el número a mano: en la pantalla pasó en 2 de 20.

## 5. La misma estimación para todos

**El problema.** El programa puede explicar el proyecto a quien programa, a quien lo gestiona o a la dirección. Pero cada explicación era una estimación distinta, con sus propias horas.

**El arreglo.** Las tres vistas enseñan ahora la misma estimación, contada de otra manera. El modelo solo reparte las tareas en grupos y el programa suma. Si el reparto no cuadra, se rechaza y se vuelve a pedir.

**Término técnico:** vistas derivadas de una única fuente de datos ([`app/vistas.py`](../../../app/vistas.py)).

**Cómo sabemos que funciona.** En los 3 cambios de vista que se pudieron comprobar, las cifras eran las mismas. Otros 3 no llegaron a hacerse: el modelo repartió mal las tareas dos veces seguidas y la conversación se cortó.

## 6. Un programa más resistente y más cómodo

- **Atiende a varios usuarios a la vez.** Antes los ponía en cola. Con 10 usuarios a la vez, el último esperaba 117 segundos y ahora espera 7 ([ráfagas](02-comparacion.md#varios-usuarios-a-la-vez-ráfagas)). Cada petición espera en su propio hilo (`run_in_threadpool`, en [`app/routers/sessions.py`](../../../app/routers/sessions.py)).
- **Si el proveedor falla un momento, insiste.** Espera un poco, lo repite y, si sigue fallando, prueba con otro proveedor (*retry con backoff* y *fallback*, en [`app/services/llm_wrapper.py`](../../../app/services/llm_wrapper.py)).
- **Más seguridad.** Se puede exigir una clave, hay un máximo de peticiones por minuto y se pueden borrar las conversaciones ([`app/security.py`](../../../app/security.py)).
- **Pantalla nueva.** Tiene la conversación, una ficha del proyecto que se puede corregir a mano y un botón para descargarlo todo ([`streamlit_app.py`](../../../streamlit_app.py)).

## 7. Más pruebas de calidad

**El problema.** Teníamos 22 casos de prueba, pero todos eran mensajes sueltos. La gente no habla así: pregunta, corrige y cambia de idea.

**El arreglo.** Añadimos **10 conversaciones completas**, con 6 cambios de vista. Lo comprueba todo un programa, sin pedir su opinión a otra inteligencia artificial.

| Qué se comprueba | Resultado (versión del segundo test) |
|---|---|
| Hacer una pregunta no cambia las horas | 19 de 19 |
| Los totales suman bien | 49 de 49 |
| Los datos corregidos se usan | 4 de 4 |
| Las cifras son iguales en todas las vistas | 3 de 3; otras 3 no llegaron a hacerse |
| Lo que no se menciona no cambia | 11 de 12 |
| Las frases citan los totales de la tabla | 49 de 52; 2 de los 3 fallos son falsas alarmas |
| El resto de comprobaciones | 82 %; el mínimo era el 90 % |

Tampoco aquí se alcanzó el mínimo. Leyendo las respuestas una a una encontramos además unas 7 frases de 53 con alguna cifra equivocada, sobre todo semanas y dinero sobrante. Las respuestas completas están en el [informe](../../reports/conversaciones_v4_intento2.md).

**Dos avisos.** Las horas que consideramos razonables son orientativas: no las ha revisado una persona experta. Y estas conversaciones ya se habían usado para encontrar y corregir fallos, así que no son una prueba independiente.

## Los criterios del curso y hasta dónde los llevamos

| Criterio del curso | Cómo lo aplicamos | Cómo lo ampliamos |
|---|---|---|
| **Medir y mejorar son trabajos separados** | El primer test se hizo sin tocar el programa | Segundo test con los criterios escritos antes de medir |
| **Un límite (*budget*) es un contrato** | Límites de tiempo y de coste que se cumplen o no | También hay límites de conversación, de documentos y de gasto de las propias pruebas |
| **Fallar en silencio es lo más peligroso** | Buscamos y encontramos una memoria congelada | Ahora los recortes y los fallos de la memoria se avisan |
| **Comprobar con reglas exactas antes que con otra IA** | Las métricas buscan el dato exacto | Las sumas, el precio y las semanas también los calcula el código |
| **Ampliar las pruebas sin rehacerlas** | Tres métricas nuevas con el formato que ya había | Diez conversaciones completas |
| **Un solo registro por mensaje** (`turn_observed`) | Los 13 campos que pedía el ejercicio | El segundo test suma lo que cuesta la memoria |
| **Las instrucciones del modelo van en plantillas con versión** | Cuatro versiones, fuera del código | Una prueba avisa si alguien toca una versión ya cerrada |
| **No depender de un solo proveedor** | Cambio automático a otro | Antes de cambiar, espera y repite |

Para no olvidarlos, los escribimos como una lista de 56 normas en [`NORMAS.md`](../../../NORMAS.md). Muchas se comprueban solas, y las 348 pruebas gratuitas salen bien. Eso no quiere decir que se cumplan todas: algunas no tienen prueba automática, y lo que falta está justo debajo.

## Lo que falta

- **Las estimaciones de los proyectos grandes.** Se quedan cortas. Es lo primero que mejoraríamos.
- **Aprobar la prueba de calidad.** La versión 4 es la que viene puesta y aprobó 19 de 22 casos; el mínimo era 21 ([cómo se cuenta](02-comparacion.md#lo-que-no-ha-mejorado-la-calidad)). Las versiones 2 y 3 no se han medido.
- **Preguntar siempre que haga falta.** Ante un encargo vago, el programa unas veces pregunta y otras da una cifra. Probamos una regla más estricta, no mejoró la nota y la retiramos.
- **Recordar los documentos.** Pasados dos mensajes, solo recuerda lo que estaba al principio, y a veces dice que el dato no estaba.
- **Filtros de entrada (*guardrails*).** Todavía no detecta mensajes malintencionados ni datos personales.
- **Repasar las normas pendientes.** `NORMAS.md` es un borrador y no se cumplen todas.
