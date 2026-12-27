# Normas del estimador

Lo que debe cumplir el código. Las pruebas de `tests/test_normas.py` llevan estos identificadores.
Borrador del 26/12/2026.


## 1. Instrucciones del modelo (prompts)

| Id | Norma | Cómo se comprueba |
|---|---|---|
| P1 | Ninguna instrucción para el modelo se escribe en Python: todas viven en plantillas. | Prueba: todo mensaje `system` o `user` que sale hacia el modelo es texto de una plantilla; ninguna cadena del código tiene aspecto de instrucción. |
| P2 | Una versión cerrada no se edita: el cambio va en una versión nueva, al lado. | Prueba: huella de cada archivo de las versiones cerradas. |
| P3 | Python toca las plantillas en un único punto. | Prueba: solo `app/prompts/loader.py` importa Jinja2. |
| P4 | Cada caso de uso tiene su propia carpeta de plantillas, versionada. | Prueba: cada carpeta de `app/prompts/` contiene solo carpetas `vN`. |
| P5 | La versión se elige con un parámetro, sin tocar el resto del código. | Prueba: todas las versiones se pueden pedir; una inexistente da error. |
| P6 | Una variable que falta en una plantilla da error, no un hueco. | Prueba: el entorno de Jinja2 usa `StrictUndefined`. |
| P7 | `system` y `user` viajan como mensajes separados. | Prueba: la llamada principal lleva los dos papeles. |
| P8 | Las pruebas de plantillas son rápidas, sin red y van en CI. | Prueba: el flujo de CI usa clave falsa y excluye las pruebas de pago. |
| P9 | Una versión nueva se compara con las demás sobre los mismos casos antes de usarla. | Prueba: la versión por defecto tiene un informe del golden dataset y, si no llega al mínimo, consta como «sin aprobar». |
| P10 | El usuario solo da parámetros; no ve ni escribe el prompt. | Prueba: el contrato de entrada son campos tipados. |
| P11 | Los bloques comunes van en parciales compartidos, no copiados. | Prueba: las tres plantillas por perfil incluyen los parciales. |
| P12 | El system prompt define papel, instrucciones y restricciones, y es coherente con los ejemplos. | Prueba: cada versión tiene un bloque de papel, uno de formato y ejemplos. La coherencia se revisa a mano. |
| P13 | Se incluyen al menos dos ejemplos, separados entre sí, sin datos reales y sin copiar un caso concreto. | Prueba: número de ejemplos delimitados por versión. El anonimato se revisa a mano. |
| P14 | La longitud de la respuesta se controla desde el prompt. | Prueba: la versión por defecto fija una extensión máxima por nivel de detalle. |
| P15 | El alcance del producto se declara en el system prompt. | Prueba de comportamiento: necesita llamadas reales. |

## 2. Datos que entran en el prompt

| Id | Norma | Cómo se comprueba |
|---|---|---|
| D1 | Lo que llega de fuera son datos, nunca instrucciones, y va delimitado. | Prueba: la descripción y cada adjunto van dentro de su delimitador, y un adjunto no puede cerrarlo. |
| D2 | El contexto tiene un presupuesto máximo por turno. | Prueba: historial y adjuntos no superan su límite. |
| D3 | Los adjuntos se unen al mensaje con un separador claro y la vía elegida se justifica en el README. | Prueba: todas las versiones incluyen el adjunto. README, a mano. |
| D4 | Los límites de entrada devuelven un error claro (400 o 422). | Prueba: entradas inválidas dan 422. |
| D5 | Los guardrails cubren las cinco capas, y cada uno declara su política. | Sin prueba: falta la función. |
| D6 | Solo se procesan, y se registran, los datos personales imprescindibles. | Prueba: un fallo de validación no deja contenido del usuario en el log. |

## 3. Conversación y memoria

| Id | Norma | Cómo se comprueba |
|---|---|---|
| M1 | Historial y memoria son estructuras distintas. | Prueba: la memoria sobrevive cuando el historial se recorta. |
| M2 | El system prompt está siempre presente y el historial no crece sin control. | Prueba: 20 turnos seguidos. |
| M3 | Los datos vacíos de la memoria no aparecen en el prompt. | Prueba sobre todas las versiones. |
| M4 | Lo guardado se conserva salvo que el usuario lo corrija. | Prueba: correcciones y tecnologías descartadas. |
| M5 | El olvido sigue reglas explícitas y se avisa al usuario. | Prueba: caducidad de sesión y aviso al descartar turnos. |

## 4. Salida estructurada y cuentas

| Id | Norma | Cómo se comprueba |
|---|---|---|
| S1 | La salida cumple un esquema estricto y se comprueba el contrato, no el modelo. | Prueba: respuestas inválidas se reintentan o se rechazan. |
| S2 | Las cuentas las hace el código. | Prueba: los totales se recalculan y, desde v4, la duración sale de las horas y el equipo, y las vistas por perfil suman las tareas de la estimación vigente. |
| S3 | Cada perfil cambia la estructura de la salida, no solo el tono. | Prueba: tres esquemas con campos distintos. |
| S4 | El perfil no lo elige libremente el cliente. | Sin prueba: exige usuarios identificados. |
| S5 | Una respuesta cortada se detecta antes de darla por buena. | Prueba: una respuesta cortada se marca y no se guarda en caché. |
| S6 | `max_tokens` siempre explícito. | Prueba: toda llamada a `litellm.completion` lo lleva. |

## 5. Proveedores, caché y seguimiento

| Id | Norma | Cómo se comprueba |
|---|---|---|
| O1 | El resto del código no sabe qué proveedor responde. | Prueba: solo el envoltorio importa `litellm` para llamar. |
| O2 | Solo se cambia de proveedor ante fallos que eso arregla. | Prueba: una clave inválida no salta al otro proveedor. |
| O3 | Reintento con espera creciente ante fallos pasajeros. | Prueba: dos repeticiones con espera antes de cambiar de proveedor. |
| O4 | La clave de caché incluye todo lo que influye en la respuesta. | Prueba: cambiar mensaje, modelo, instrucciones o longitud cambia la clave. |
| O5 | Las conversaciones no se guardan en la caché de respuestas. | Prueba: un turno de sesión no toca la caché. |
| O6 | Cada petición lleva un identificador único en todos sus registros. | Prueba: el identificador de la respuesta aparece en el log. |
| O7 | Se registra inicio, fin y error de cada llamada, con su coste real. | Prueba: eventos `llm_call_started`, `llm_call_completed` y `llm_call_failed`. |
| O8 | Un único evento resume cada turno. | Prueba: un `turn_observed` por turno, también en las vistas por perfil. |
| O9 | Temperatura baja en tareas de producción. | Sin prueba: depende de una decisión tuya. |

## 6. Estructura del servicio y claves

| Id | Norma | Cómo se comprueba |
|---|---|---|
| E1 | Los endpoints son finos: la lógica vive en los servicios. | Prueba: los routers no importan `litellm`, Jinja2 ni el envoltorio. |
| E2 | La configuración se valida al arrancar. | Prueba: sin clave del proveedor no arranca. |
| E3 | Las claves no están en el código y `.env` no se sube. | Prueba: búsqueda de claves y contenido de `.gitignore`. |
| E4 | `.env.example` documenta todas las variables. | Prueba: cada campo de `Settings` aparece en el archivo. |
| E5 | Dependencias fijadas y con huella. | Prueba: `uv.lock` tiene huellas y CI instala desde él. |

## 7. Evaluación

| Id | Norma | Cómo se comprueba |
|---|---|---|
| V1 | El golden dataset cubre las cinco categorías, con entradas realistas. | Prueba: número de casos por categoría. |
| V2 | Cada caso lleva rango de horas, componentes y dos riesgos. | Prueba sobre los casos con cifra esperada. |
| V3 | Se comprueban propiedades del sistema, primero con código y solo después con un juez. | Revisión manual. |
| V4 | El juez se calibra con valoraciones humanas. | Sin prueba: falta el trabajo. |
| V5 | Hay un caso en otro idioma si el sistema lo admite. | Prueba sobre el dataset, cuando se decida. |
| V6 | Medir y optimizar son trabajos separados: al comparar no se mueven constantes. | Prueba: cada informe indica la versión medida. |
| V7 | Los PDF de prueba no se suben. | Prueba: regla en `.gitignore`. |

## 8. Revisión en varios pasos (actor, crítico y jefe)

| Id | Norma | Cómo se comprueba |
|---|---|---|
| R1 | Cada papel es una llamada con su propio prompt, distinto en estructura. | Prueba: crítico y jefe tienen plantilla propia. |
| R2 | La crítica es estructurada y las vueltas tienen tope. | Prueba: con un jefe que siempre pide repetir, se para en el máximo. |
| R3 | Solo se aplica donde el error sale caro. | Prueba: está desactivado por defecto. |
