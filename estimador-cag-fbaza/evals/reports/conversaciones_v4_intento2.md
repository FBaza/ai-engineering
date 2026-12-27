# Conversaciones de calidad

## Cambios en tareas generales

Pruebas, diseño y similares, que se admiten si no superan lo pedido.

| Conversación | Lo pedido | Tarea | Antes | Ahora | Motivo |
|---|---|---|---|---|---|
| 9 | Añade los grupos. | Pruebas, optimización y publicación en tiendas | 18 | 24 | Mayor complejidad por adición de grupos; más pruebas necesarias |

## 1. Panadería

**Usuario:** Necesito una web para mi panadería. Tengo una tienda. Quiero enseñar el catálogo y que la gente encargue productos para recogerlos en la tienda. El pago se hace al recoger.

**Estimador:** La estimación es 108 horas por 5.940 € en 2 semanas con 2 personas. El proyecto cabe cómodamente en un mes y es escalable si más adelante quieres añadir pago online o promociones. ¿Necesitas que la web tenga integración con tu gestoría o caja registradora actual?

*108 h, 5940 EUR, 2-2 semanas*


**Usuario:** ¿Por qué cuesta eso?

**Estimador:** El coste de 5.940 € viene de 108 horas de trabajo a 55 €/hora (tarifa estándar de desarrollo web). Se divide en 6 fases: base de datos y autenticación (16 h), catálogo con búsqueda y filtros (20 h), carrito y flujo de pedido (24 h), panel interno de gestión de pedidos (20 h), notificaciones por email (10 h), y diseño responsivo + pruebas + despliegue (18 h). Es el esfuerzo típico para una tienda web básica pero completa con backend y frontend. ¿Hay algo específico que te parezca alto o que quieras cambiar?

*108 h, 5940 EUR, 2-2 semanas*


**Usuario:** Añade un aviso por email al cliente cuando su encargo esté listo.

**Estimador:** He sumado 4 horas a la fase de notificaciones por email (de 10 a 14 h): configurar el flujo desde el panel interno para marcar un pedido como «listo» y disparar el email al cliente. El total sube a 112 horas y 6.160 €, en las mismas 2 semanas con 2 personas.

*112 h, 6160 EUR, 2-2 semanas*

- Notificaciones por email (confirmación de pedido, aviso de recogida): 10 -> 14 h

**Usuario:** Me he equivocado: son 2 tiendas, no 1. El cliente tiene que elegir en cuál recoge.

**Estimador:** He sumado 8 horas en total: +4 h en base de datos para modelar las 2 tiendas y permitir que el cliente elija tienda en el pedido, y +4 h en el panel interno para que cada tienda vea y gestione solo sus pedidos. El total sube a 120 horas y 6.600 €, en las mismas 2 semanas con 2 personas.

*120 h, 6600 EUR, 2-2 semanas*

- Diseño de base de datos, autenticación y gestión de usuarios: 16 -> 20 h
- Panel interno: gestión de pedidos y estado (pendiente, listo, recogido): 20 -> 24 h

**Usuario:** ¿Qué ha cambiado desde la primera propuesta?

**Estimador:** De la versión 1 a la 3 han sumado 12 horas en total: Base de datos (+4 h) por el modelo de 2 tiendas y selección de tienda en el pedido; Panel interno (+4 h) para filtrar pedidos por tienda con visibilidad separada; Notificaciones por email (+4 h) por el aviso cuando el encargo está listo. El presupuesto creció de 5.940 € a 6.600 €, pero el plazo se mantiene en 2 semanas con 2 personas.

*120 h, 6600 EUR, 2-2 semanas*


## 2. Salas de reuniones

**Usuario:** Queremos una herramienta interna para reservar las 6 salas de reuniones de la oficina. Los empleados entran con su cuenta de la empresa, ven qué salas están libres y reservan por horas.

**Estimador:** La herramienta cabe en 100 horas (5.500 €) y se entregaría en 2 semanas con 2 personas. Los mayores supuestos son que la autenticación sea contra un proveedor corporativo existente y que sea web responsive; si necesitáis app móvil o sincronización con calendarios personales, esos extras están en la lista de opcionales.

*100 h, 5500 EUR, 2-2 semanas*


**Usuario:** Nuestro presupuesto es de 6.000 euros.

**Estimador:** La estimación actual de 100 horas (5.500 €) cabe dentro de vuestro presupuesto de 6.000 EUR. Esto os deja un margen de ~500 EUR que podríais usar para extras como notificaciones por email o reportes de uso de salas si lo necesitáis más adelante.

*100 h, 5500 EUR, 2-2 semanas*


**Usuario:** Añade una vista semanal con todas las salas a la vez.

**Estimador:** La vista semanal de todas las salas añade 8 horas a la tarea de calendario (de 20 a 28 h). El nuevo total es 108 horas (5.940 €), que sigue dentro de vuestro presupuesto de 6.000 EUR.

*108 h, 5940 EUR, 2-2 semanas*

- Vista de calendario/disponibilidad en tiempo real de las 6 salas: 20 -> 28 h

**Usuario:** ¿Cuánto me ahorraría sin la vista semanal? Todavía no la quites.

**Estimador:** Sin la vista semanal te ahorrarías 8 horas (440 EUR), bajando a 100 horas (5.500 EUR). La estimación se mantiene igual por ahora, como has pedido.

*108 h, 5940 EUR, 2-2 semanas*


**Usuario:** Vale, quita la vista semanal.

**Estimador:** Hecho. La estimación vuelve a 100 horas (5.500 EUR), con 2 semanas y 2 personas. Te ahorras 440 EUR respecto a la versión anterior, y recuperas margen en tu presupuesto de 6.000 EUR.

*100 h, 5500 EUR, 2-2 semanas*

- Vista de calendario/disponibilidad en tiempo real de las 6 salas: 28 -> 20 h

## 3. Club deportivo

**Usuario:** Una app móvil para los socios de un club deportivo, en iPhone y Android. Cada socio ve su ficha, paga las cuotas desde la app y consulta el calendario de partidos y entrenamientos. El club necesita un panel para gestionarlo todo.

**Estimador:** La estimación es 208 horas (11.440 €) con 2 personas desarrolladores, en aproximadamente 3-4 semanas. El trabajo incluye backend completo, app iOS y Android, panel de administración y publicación en tiendas. ¿Contáis con un presupuesto o plazo definido? Los datos más valiosos serían el diseño visual (si ya existe) y si necesitáis notificaciones push desde el inicio.

*208 h, 11440 EUR, 3-4 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 208.0 h; esperado 250-600

**Usuario:** Quita el pago de las cuotas, lo seguiremos haciendo por el banco.

**Estimador:** Eliminamos la integración de pagos: 40 horas menos. La nueva estimación es 168 horas (9.240 €) en 3 semanas con 2 personas. El app ahora solo muestra la ficha del socio y el calendario; el panel gestiona solo socios y eventos.

*168 h, 9240 EUR, 3-3 semanas*

- Integración de pagos (procesador + backend): 28 -> 0 h
- Panel de administración: gestión de socios, eventos y pagos: 40 -> 32 h
- Frontend móvil: ficha del socio y gestión de perfil (iOS + Android): 32 -> 28 h

**Usuario:** ¿Cuál es la tarea más larga y por qué?

**Estimador:** La tarea más larga es el Backend: APIs REST, base de datos y servidor (36 h). Es la más compleja porque debe sostener toda la app: autenticación de socios, gestión de eventos, consultas de calendarios, integración con el panel de administración y servidor en producción. Las otras tareas dependen de que este backend esté bien diseñado y funcional.

*168 h, 9240 EUR, 3-3 semanas*


**Usuario:** Añade un chat entre los entrenadores y los socios de su equipo.

**Estimador:** El chat añade 44 horas (2.420 €). La nueva estimación es 212 horas (11.660 €) en 4 semanas con 2 personas. Incluye UI de conversación por equipos, historial persistente y backend de mensajería; asumimos solo texto y que socios ven solo su equipo.

*212 h, 11660 EUR, 4-4 semanas*

- Chat en tiempo real: entrenadores y socios (iOS + Android): 0 -> 44 h

**Usuario:** Lo necesitamos en 3 meses.

**Estimador:** La estimación actual de 212 horas cabe sin problema en 3 meses (12 semanas) con 2 personas desarrolladores. Tenéis margen para imprevistos, refinamientos o tareas adicionales como notificaciones push o estadísticas de rendimiento del socio.

*212 h, 11660 EUR, 4-4 semanas*


**INCOMPLETA:** ValidationError: 1 validation error for ActualizacionConVista
  Value error, Cada tarea va en un grupo y solo en uno. Tareas repetidas: [9]. Tareas validas: [1, 2, 3, 4, 5, 6, 7, 8, 9] [type=value_error, input_value={'changed': [], 'added': ...rte primer mes (20 h).'}, input_type=dict]
    For further information visit https://errors.pydantic.dev/2.14/v/value_error

## 4. Almacén

**Usuario:** Sistema para gestionar un almacén de recambios: entradas, salidas y existencias con lector de códigos de barras. Hay tres tipos de usuario con permisos distintos: operario, encargado y administración.

**Estimador:** La estimación es 136 horas (7.480 €) en 2-3 semanas con 2 personas. Cabe una herramienta completa de gestión de almacén con tres perfiles de usuario, entrada/salida de recambios y lector de códigos. Confirma si el lector ya está en el almacén y qué formato usa para conectarse; eso puede afectar la fase de integración.

*136 h, 7480 EUR, 2-3 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 136.0 h; esperado 250-650

**Usuario:** Corrección: son 3 almacenes, no 1, y a veces se mueve material de uno a otro.

**Estimador:** La gestión de 3 almacenes con movimientos internos añade 20 horas, principalmente en el modelo de datos y en las interfaces de operario y encargado (control de origen/destino, validación distribuida y reportes por almacén). Nuevo total: 156 horas, 8.580 €, 3 semanas con 2 personas.

*156 h, 8580 EUR, 3-3 semanas*

- Interfaz de operario: entrada y salida de recambios con lector de códigos: 32 -> 40 h
- Interfaz de encargado: consulta de existencias, reportes y validación: 28 -> 36 h
- Diseño de base de datos, autenticación y roles: 20 -> 24 h

**Usuario:** ¿Cabe en 30.000 euros?

**Estimador:** Sí, cabe ampliamente. La estimación actual es 8.580 € a 55 €/hora. Con 30.000 € tienes margen de sobra: podrías añadir funcionalidades opcionales como importación/exportación CSV (10 h), alertas de stock bajo (12 h) e historial de auditoría completa (14 h), que sumarían 36 horas más sin salirte del presupuesto.

*156 h, 8580 EUR, 3-3 semanas*


**Usuario:** Añade informes mensuales de consumo por almacén.

**Estimador:** He añadido 12 horas a la interfaz de encargado para los informes mensuales de consumo por almacén. Nuevo total: 168 horas (9.240 €) en 3 semanas con 2 personas. Sigue cabe bien dentro de los 30.000 €.

*168 h, 9240 EUR, 3-3 semanas*

- Interfaz de encargado: consulta de existencias, reportes y validación: 36 -> 48 h

**Usuario:** ¿Por qué suben las horas?

**Estimador:** Las horas suben porque cada cambio en el alcance afecta directamente al trabajo. De la versión 1 a la 2: +20 h por gestionar 3 almacenes (el modelo de datos se complica, la interfaz de operario necesita seleccionar origen/destino, y la de encargado debe mostrar existencias y movimientos por almacén independiente). De la versión 2 a la 3: +12 h más porque los informes mensuales de consumo requieren agrupación de movimientos, cálculo de consumo neto y generación de reportes visuales en la interfaz de encargado.

*168 h, 9240 EUR, 3-3 semanas*


## 5. Tienda con ERP

**Usuario:** Tienda online de material eléctrico con unos 8.000 productos. Tiene que sincronizar precios y existencias con nuestro ERP, cobrar con dos pasarelas de pago, Redsys y PayPal, y enviar los pedidos a la empresa de transporte para generar etiquetas y hacer el seguimiento.

**Estimador:** La estimación es de 332 horas (18.260 €) para 2 personas desarrolladores en 5-6 semanas. El grueso son las integraciones (ERP, pasarelas y transporte), que son el riesgo mayor: si el ERP no tiene API clara o la empresa de transporte requiere un puente personalizado, puede crecer un 20-30%. ¿Tienes documentación técnica de esas integraciones o necesitas que exploremos primero la viabilidad?

*332 h, 18260 EUR, 5-6 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 332.0 h; esperado 500-1300

**Usuario:** Quita PayPal, nos quedamos solo con Redsys.

**Estimador:** Listo. Con solo Redsys, la fase de pasarelas se reduce de 44 a 28 horas. La estimación total baja a 316 horas (17.380 €) en 5 semanas con 2 personas. El resto del alcance se mantiene igual.

*316 h, 17380 EUR, 5-5 semanas*

- Implementación de pasarelas de pago (Redsys y PayPal): flujos de pago, confirmación y notificaciones: 44 -> 28 h

**Usuario:** El presupuesto máximo es de 60.000 euros.

**Estimador:** La estimación actual de 17.380 EUR está bien dentro del presupuesto de 60.000 EUR. Te deja margen para extras como panel de analytics (36 h), sistema de cupones y fidelización (32 h), búsqueda avanzada con Elasticsearch (40 h), o incluso una app móvil (120 h), sin sobrepasar el techo. ¿Hay alguno de estos que quieras incluir en el alcance inicial?

*316 h, 17380 EUR, 5-5 semanas*


**Usuario:** Añade la gestión de devoluciones.

**Estimador:** Gestión de devoluciones añadida: 44 horas de desarrollo para flujo completo (solicitud del cliente, autorización interna, procesamiento de reembolso en Redsys y sincronización con ERP). La estimación sube a 360 horas (19.800 €) en 6 semanas con 2 personas. Sigue cómodamente dentro del presupuesto de 60.000 EUR.

*360 h, 19800 EUR, 6-6 semanas*

- Gestión de devoluciones: flujo de solicitud, autorización, reembolso y sincronización con ERP: 0 -> 44 h

**Usuario:** Resúmeme los cambios que hemos hecho hasta ahora.

**Estimador:** Hemos hecho tres cambios desde el inicio: (1) eliminaste PayPal y te quedaste solo con Redsys, reduciendo 16 horas en la fase de pasarelas; (2) estableciste un presupuesto máximo de 60.000 EUR, que la estimación respeta con margen; (3) añadiste gestión de devoluciones completa (solicitud, autorización, reembolso y sincronización con ERP), sumando 44 horas. El resultado final es 360 horas (19.800 EUR) en 6 semanas con 2 personas, dentro del presupuesto.

*360 h, 19800 EUR, 6-6 semanas*


**Usuario:** Enséñame la estimación para el equipo técnico.

**Estimador:** Arriba está la vista técnica completa. Destacar: las integraciones (ERP, Redsys, transporte, devoluciones) son 180 horas del total; los mayores riesgos son ERP sin API clara y empresa de transporte sin estándar. Tienes opcional extras por 19.800 € que caben dentro del presupuesto de 60.000 EUR si los necesitas después del lanzamiento inicial.

*360 h, 19800 EUR*

- version: 3
- total_hours_range: [360.0, 396]
- components: [{"name": "Backend & Arquitectura", "hours": 212.0, "notes": "Diseño de modelo de datos, integraciones ERP/Redsys/transporte, gestión de devoluciones. Las integraciones concentran la complejidad (180 horas del total)."}, {"name": "Frontend & Catálogo", "hours": 48.0, "notes": "Catálogo de 8.000 SKUs con búsqueda y filtros; requiere índices secundarios y caché para performance."}, {"name": "Carrito, Checkout y Pedidos", "hours": 40.0, "notes": "Carrito, checkout, gestión de pedidos en back-office interno; integración con Redsys para autorización de pago."}, {"name": "Notificaciones & Testing", "hours": 60.0, "notes": "Email y push en hitos clave; testing end-to-end con todas las integraciones activas."}]
- technical_risks: ["ERP sin API pública o documentación pobre: puede requerir reverse-engineering o puentes SFTP/SQL custom. Impacto: +30-50% en horas de integración.", "Redsys: manejo de reembolsos parciales y estado de devoluciones. Si la API no soporta reembolsos directos, hay que gestionar manualmente o usar cuenta dedicada.", "Empresa de transporte: si no tiene integración API estándar, puede requerir mapeo manual de formatos SFTP o EDI. Impacto: +20-40% en sincronización.", "Sincronización bidireccional ERP ↔ tienda: polling vs webhooks; si el ERP no dispara eventos, polling alto (cada 5-10 min) consume recursos y latencia en precio/stock es mayor.", "Gestión de devoluciones: estado consistente entre tienda, Redsys y ERP. Fallos de red en la sincronización pueden dejar inconsistencias; requiere transacciones distribuidas o retry logic robusto.", "8.000 SKUs: búsqueda sin índice secundario será lenta; considera base de datos optimizada (índices en precio/categoría/stock) o Redis para caché de catálogo."]
- stack_assumptions: ["ERP expone una API REST documentada o permite polling vía SQL Server/MySQL directo; si no, integración más lenta y costosa.", "Redsys tiene API pública documentada y permite reembolsos/devoluciones sin restricciones; se asume flujo completo disponible.", "Empresa de transporte ofrece integración API RESTful o SFTP con mapeo de formatos claro; si requiere integraciones propietarias, coste sube.", "Diseño visual (UI/UX) lo aporta el cliente o está disponible; nosotros implementamos en frontend (React, Vue, etc.).", "Equipo de 2 desarrolladores: 1 backend (integraciones ERP/Redsys/transporte) + 1 frontend (catálogo/carrito/UX). Ajusta duración si cambias tamaño.", "Hosting, dominio, certificados SSL los gestiona el cliente o están en su proveedor; estimación no incluye infraestructura.", "Base de datos relacional (PostgreSQL, MySQL) para catálogo, pedidos y devoluciones; se asume capacidad de índices y queries optimizadas."]
- uncertainty_drivers: ["Documentación técnica del ERP: sin API clara, integración puede crecer un 30-50%. Recomendación: obtén specs técnicas antes de iniciar.", "Especificación del protocolo de transporte: SFTP manual vs API; si es manual o EDI, suma 20-40 horas más.", "Lógica de devoluciones: ¿parciales o totales? ¿Reembolso a Redsys o a cuenta bancaria? ¿Validación automática o manual? Cambios en scope +10-20 horas.", "Volumen y frecuencia de sincronización ERP: si hay miles de cambios/día, polling simple no escala; migrar a webhooks o event streaming suma 15-25 horas.", "Requisitos de compliance: ¿LOPD, facturación electrónica, auditoría de transacciones? No constan, pero si aplican, suma 20-30 horas.", "Tiempo de integración con empresa de transporte: si requiere piloto, testing con datos reales o ajustes de mapeo, suma 10-20 horas."]
- total_hours: 360.0
- total_cost_eur: 19800.0

**Usuario:** Ahora para la persona que gestiona el proyecto.

**Estimador:** Aquí tienes la vista para project management: 9 fases secuenciales, 8 hitos clave que marcan entregas visibles, equipo de 4 roles (backend, frontend, QA, DevOps), y 5 bloqueantes conocidos que conviene resolver antes de arrancar. Las fases de mayor riesgo son integración con ERP (Fase 3), transporte (Fase 5) y devoluciones (Fase 8), todas dependientes de que sistemas externos tengan APIs claras. Total 360 horas (19.800 €) en 6 semanas con 2 personas.

*360 h, 19800 EUR, 6-6 semanas*

- version: 3
- duration_weeks_range: [6, 6]
- duration_basis: "360 horas de trabajo y 2 personas (supuesto: no consta el tamaño del equipo)"
- phases: [{"name": "Fase 1: Diseño de arquitectura, modelo de datos y autenticación", "weeks": 0.5, "risk_level": "low"}, {"name": "Fase 2: Desarrollo del catálogo de productos (8.000 SKUs, búsqueda, filtros)", "weeks": 0.7, "risk_level": "medium"}, {"name": "Fase 3: Integración con ERP (sincronización bidireccional de precios y existencias)", "weeks": 0.8, "risk_level": "high"}, {"name": "Fase 4: Implementación de pasarela de pago Redsys (flujos de pago, confirmación, notificaciones)", "weeks": 0.4, "risk_level": "medium"}, {"name": "Fase 5: Integración con empresa de transporte (etiquetas, sincronización de pedidos, seguimiento)", "weeks": 0.7, "risk_level": "high"}, {"name": "Fase 6: Carrito de compra, checkout y gestión de pedidos (back-office interno)", "weeks": 0.6, "risk_level": "low"}, {"name": "Fase 7: Notificaciones (confirmación de pedido, seguimiento de envío, actualizaciones de stock)", "weeks": 0.3, "risk_level": "low"}, {"name": "Fase 8: Gestión de devoluciones (solicitud, autorización, reembolso, sincronización con ERP)", "weeks": 0.6, "risk_level": "high"}, {"name": "Fase 9: Pruebas end-to-end, staging y puesta en producción", "weeks": 0.5, "risk_level": "medium"}]
- milestones: [{"name": "Arquitectura y modelo de datos validados", "week": 0.5}, {"name": "Catálogo de productos en línea y buscable", "week": 1.1}, {"name": "Sincronización automática ERP ↔ tienda en producción", "week": 1.9}, {"name": "Pagos con Redsys operacionales", "week": 2.3}, {"name": "Generación de etiquetas y seguimiento de pedidos automático", "week": 3.1}, {"name": "Tienda online lista para venta (catálogo + carrito + pago + envío)", "week": 3.7}, {"name": "Devoluciones y reembolsos operacionales", "week": 4.6}, {"name": "Tienda online en producción, lista para clientes", "week": 5.1}]
- team_composition: {"roles": ["Desarrollador Backend (integraciones ERP, Redsys, transporte, devoluciones, sincronización)", "Desarrollador Frontend (catálogo, búsqueda, carrito, checkout, UX)", "QA / Tester (pruebas end-to-end con integraciones)", "DevOps / SRE (despliegue, monitoreo, infraestructura)"], "size": 2}
- blockers: ["Documentación técnica del ERP: sin API clara o especificación de formatos, la integración se ralentiza. Acción: obtén specs antes del inicio.", "Protocolo de integración con empresa de transporte: si no tiene API RESTful estándar, puede requerir desarrollo custom. Acción: valida protocolo y formato de datos.", "Acceso a credenciales y entorno de testing de Redsys: necesario para implementar flujos de pago y reembolsos. Acción: coordina con equipo de pagos del cliente.", "Requisitos de compliance y auditoría: si hay regulaciones de facturación electrónica o LOPD, pueden sumar alcance. Acción: clarifica antes de inicio.", "Disponibilidad del cliente para validaciones: catálogo (SKUs, categorías), flujos de devolución (autorización automática vs manual), integraciones con sistemas internos."]
- total_hours: 360.0
- total_cost_eur: 19800.0

**Usuario:** Y ahora un resumen para dirección.

**Estimador:** Resumen ejecutivo para dirección: tienda online de material eléctrico, 8.000 productos, sincronización automática con ERP, pagos con Redsys, envío con seguimiento e integración de devoluciones. Proyecto 360 horas (19.800 €) en 6 semanas con 2 personas, dentro del presupuesto máximo de 60.000 €. Tres riesgos clave —API del ERP, protocolo de transporte, reembolsos en Redsys— son resolubles con validación previa; si alguno falla, suben costes y plazo. Recomendación: da luz verde con un pre-kick-off de 2 semanas para confirmar integraciones con IT y proveedores externos.

*360 h, 19800 EUR, 6-6 semanas*

- version: 3
- headline_cost_range: {"min_eur": 19800.0, "max_eur": 21780}
- headline_duration_range: {"min_weeks": 6, "max_weeks": 6}
- duration_basis: "360 horas de trabajo y 2 personas (supuesto: no consta el tamaño del equipo)"
- confidence_level: "medium"
- top_three_risks: ["Integración con ERP: si el sistema legado no expone API documentada o requiere custom development para polling/webhooks, el plazo puede extenderse 2-3 semanas y el coste subir 15-20%.", "Integración con empresa de transporte: si usa protocolo propietario o no tiene API RESTful estándar, la sincronización de etiquetas y seguimiento se complica; impacto similar al del ERP.", "Gestión de devoluciones con reembolsos en Redsys: requiere coordinación entre frontend (solicitud del cliente), back-office (autorización manual o automática) y pasarela de pago (reversa de transacción); si Redsys no soporta reembolsos directos o hay límites de plazo, puede necesitar desarrollo adicional."]
- go_no_go_recommendation: "GO, con condiciones: la estimación de 360 horas en 19.800 € y 6 semanas es viable dentro del presupuesto de 60.000 €, pero depende crítico de que el ERP y la empresa de transporte expongan APIs claras y documentadas antes del arranque. Recomendación: validar estas dos integraciones en las próximas dos semanas; si alguna requiere desarrollo custom significativo, el coste y plazo subirán 15-25%. Sugerimos un kick-off con IT del cliente y los proveedores de ERP y transporte para confirmar protocolos y acceso a entornos de testing."
- total_hours: 360.0
- total_cost_eur: 19800.0

## 6. Datos de proveedores

**Usuario:** Un proceso diario que recoja los datos de ventas de 4 proveedores, cada uno en un formato distinto (API, CSV por FTP, Excel por correo y una base de datos), los limpie, los una y los muestre en un panel con filtros y alertas si falta algún dato.

**Estimador:** La estimación es 192 horas (10.560 €) con 2 personas desarrolladores, en aproximadamente 3-4 semanas. El proyecto es viable en ese tiempo porque los proveedores tienen formatos y puntos de entrada claros; lo más complejo es homogeneizar la limpieza y mantener reintentos robustos en el scheduler diario. Revisa si el volumen es muy superior a 100k/día o si necesitas histórico completo de cambios (segunda aumentaría unas 16h).

*192 h, 10560 EUR, 3-4 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 192.0 h; esperado 350-1000

**Usuario:** Añade un quinto proveedor, que entrega ficheros XML.

**Estimador:** El quinto proveedor en XML suma 14 horas más: 14 horas en total a 11.330 €. El nuevo total es 206 horas en 3-4 semanas con 2 personas, asumiendo que el XML tiene esquema documentado. Si necesitas versionado de cambios históricos o dashboard de monitorización, eso suma otras 36 horas opcionales.

*206 h, 11330 EUR, 3-4 semanas*

- Conectores de ingesta (API, FTP, correo, base de datos): 40 -> 48 h
- Transformación, limpieza y validación de datos: 32 -> 38 h

**Usuario:** ¿Qué riesgos ves?

**Estimador:** Los riesgos principales son: (1) **Esquema XML variable o sin documentación**: si el quinto proveedor cambia su estructura, el parser falla; recomiendo validar XSD antes de arrancar. (2) **Calidad de datos inconsistente**: con 5 proveedores y formatos distintos, las reglas de limpieza pueden crecer; si los datos son muy sucios, la fase de transformación (38h) puede desbordarse. (3) **Cambios en las APIs o credenciales**: una API can break sin aviso; añade monitorización de salud del pipeline (20h opcional) para detectarlo rápido. (4) **Volumen explosivo**: estimamos <100k/día; si es mayor, la transformación y consolidación se multiplican. (5) **Entregas manuales (correo, FTP)**: si fallan o se retrasan, el pipeline se queda en blanco; las alertas te lo dirán, pero no lo evitan. Sugiero: validar esquemas antes de desarrollo, acordar SLA con proveedores, y considerar el dashboard de monitorización.

*206 h, 11330 EUR, 3-4 semanas*


**Usuario:** Corrijo: tiene que ejecutarse cada hora, no una vez al día.

**Estimador:** El cambio a ejecución horaria suma 22 horas más: total 226 horas (12.430 €) en 4 semanas con 2 personas. La mayor complejidad está en orquestación (scheduler, deduplicación, estado entre ejecuciones) y conectores (rate-limiting de APIs). Recomiendo revisar con los proveedores si pueden entregar datos cada hora, especialmente Excel por correo y XML.

*226 h, 12430 EUR, 4-4 semanas*

- Orquestación diaria (scheduler, logs, reintentos): 20 -> 32 h
- Conectores de ingesta (API, FTP, correo, base de datos): 48 -> 56 h

**Usuario:** La tarifa que aplicamos es de 70 euros la hora.

**Estimador:** La tarifa se actualiza a 70 EUR/hora. El nuevo coste total es 226 × 70 = 15.820 EUR. Las horas y plazo se mantienen: 226 horas en 4 semanas con 2 personas.

*226 h, 15820 EUR, 4-4 semanas*


## 7. Organizar mi negocio

**Usuario:** Quiero algo para organizar mejor mi negocio.

**Estimador:** La descripción es demasiado abierta para estimar. ¿Qué proceso específico quieres automatizar o mejorar? Por ejemplo: gestión de clientes/contactos, facturación, inventario, seguimiento de proyectos, calendario de citas, control de horas, o algo distinto. También me ayudaría saber si ya tienes algún sistema en marcha o si partimos de cero.


**Usuario:** Es un taller mecánico con 3 empleados. Quiero controlar las citas y las reparaciones.

**Estimador:** La estimación es 100 horas por 5.500 € en aproximadamente 2 semanas con 2 personas. Cubre agenda de citas, órdenes de reparación con seguimiento por mecánico, y listados internos. ¿Necesitas también facturación, pago online de clientes, o control de piezas? Esos extras cambiarían bastante el alcance.

*100 h, 5500 EUR, 2-2 semanas*


**Usuario:** Añade avisos a los clientes cuando su coche esté listo.

**Estimador:** He sumado 4 horas a la gestión de citas para incluir el aviso al cliente cuando el coche está listo. El nuevo total es 104 horas por 5.720 € en aproximadamente 2 semanas con 2 personas. Los avisos se enviarán por SMS/email en el momento en que cierres la reparación.

*104 h, 5720 EUR, 2-2 semanas*

- Gestión de citas: calendario, reserva, confirmación por SMS/email: 28 -> 32 h

**Usuario:** ¿Qué has supuesto por tu cuenta?

**Estimador:** He supuesto: herramienta web responsive sin app móvil (acceso desde navegador en el taller); integración básica de SMS/email para confirmación de cita y aviso de coche listo; sin pasarela de pago online; almacenamiento local o en servidor simple; interfaz simple y funcional, prioridad en velocidad de entrada y consulta de datos; sin gestión de inventario de piezas, facturación avanzada ni analítica. También he asumido que el equipo serían 2 desarrolladores, ya que no consta, aunque una sola persona podría hacerlo en 3-4 semanas.

*104 h, 5720 EUR, 2-2 semanas*


**Usuario:** Corrección: somos 5 empleados en el taller, no 3.

**Estimador:** Entendido: el taller tiene 5 empleados en lugar de 3. Las 104 horas y el coste se mantienen igual (la estimación ya cubre la asignación de reparaciones a múltiples mecánicos sin límite de número). Si necesitas más funcionalidad por el tamaño —por ejemplo, control de acceso diferenciado por rol, reportes de productividad por empleado, o gestión de conflictos de agenda— me lo dices y recalculamos.

*104 h, 5720 EUR, 2-2 semanas*


## 8. Como la competencia

**Usuario:** Una app como la de la competencia, pero mejor.

**Estimador:** La estimación es muy amplia porque "como la de la competencia, pero mejor" sin detalles es casi un punto de partida. Necesitamos saber: ¿qué hace esa app de la competencia (ecommerce, red social, reservas, etc.)? ¿Qué funcionalidades específicas crees que mejorarán la experiencia? ¿Tienes backend ya, o partimos de cero? Con eso afinaremos entre 200 y 500 horas según el alcance real.

*432 h, 23760 EUR, 7-7 semanas*

- **FALLO** (Las frases citan los totales de la tabla): 500 horas (total: 432): Con eso afinaremos entre 200 y 500 horas según el alcance real.

**Usuario:** Me refiero a reparto de comida a domicilio: restaurantes, clientes y repartidores.

**Estimador:** Con el scope de delivery (restaurantes, clientes, repartidores), la estimación sube a 664 horas (36.520 €) en 10-11 semanas con 2 personas. Los cambios principales son: tres flujos UI distintos (+16 h en diseño), backend completo con pagos y GPS (+60 h), tracking en tiempo real y notificaciones (+52 h adicionales en nuevas tareas). La mayor diferencia respecto a la competencia requiere enfoque muy cuidado en UX de repartidor (asignación de entregas, rutas) y sincronización en vivo. ¿Qué te gustaría destacar frente a Uber Eats o Glovo?

*664 h, 36520 EUR, 10-11 semanas*

- Backend y APIs (si no existe infraestructura previa): 120 -> 180 h
- Desarrollo frontend (iOS y Android, o multiplataforma): 160 -> 200 h
- Integración de pagos y pasarela (Stripe, etc.): 0 -> 32 h
- Sistema de tracking GPS en tiempo real (cliente + repartidor): 0 -> 28 h
- Notificaciones push y WebSockets (pedido, estado, llegada): 0 -> 24 h
- Integración, pruebas y QA: 56 -> 76 h
- Diseño de UI/UX (wireframes, prototipo interactivo, design system): 48 -> 64 h
- Definición de requisitos y análisis competitivo detallado: 32 -> 40 h
- Publicación en App Store y Google Play: 16 -> 20 h

**Usuario:** ¿Cuánto costaría?

**Estimador:** La estimación vigente es 36.520 € (664 horas a 55 €/hora) en 10-11 semanas con 2 personas. Si el presupuesto es un límite, podemos reducir alcance (p. ej., solo iOS primero, o sin optimización de rutas); si prefieres más funcionalidades, tenemos opcionales como dashboard de analytics, reseñas y ratings, o soporte multimoneda que suman otras 100 horas.

*664 h, 36520 EUR, 10-11 semanas*


**Usuario:** Al principio solo funcionará en una ciudad.

**Estimador:** Excelente: una sola ciudad reduce significativamente la complejidad operativa (sin multimoneda, sin gestión de múltiples zonas de cobertura, sin escalabilidad de servidores regionales). Sin embargo, el trabajo técnico de desarrollo (pagos, GPS, notificaciones, sincronización en tiempo real) no cambia. La estimación se mantiene en 664 horas, 36.520 €, pero ganas flexibilidad para lanzar antes y validar el modelo con usuarios reales. ¿Quieres priorizar algún flujo (clientes, restaurantes o repartidores) en la primera semana para ir viendo tracción más rápido?

*664 h, 36520 EUR, 10-11 semanas*


**Usuario:** ¿Qué me recomiendas añadir?

**Estimador:** Te recomendaría empezar con reseñas y ratings (16 h): es muy barato, genera confianza en los usuarios desde el día 1 y te da datos para mejorar. Después, el dashboard de analytics para restaurantes (40 h) es crítico para retención de partners: ven sus ingresos, horarios pico, qué platos venden más. Para lanzamiento, ambas son casi imprescindibles. Offline mode (20 h) y optimización de rutas (60 h) son mejoras de madurez; las dejas para fase 2 cuando tengas tracción real.

*664 h, 36520 EUR, 10-11 semanas*


## 9. Red social en 2 semanas

**Usuario:** Una red social completa: perfiles, muro, fotos, vídeos en directo, mensajes, grupos y anuncios. Tiene que estar en 2 semanas y tengo 3.000 euros.

**Estimador:** La estimación es 180 horas por 9.900 €, pero el presupuesto de 3.000 EUR cubre solo el 30% del coste real. Con 2 semanas y 2 personas, cabe el trabajo técnico, pero no sin compromisos serios: habría que descartar vídeo en directo (el más complejo), simplificar significativamente el feed y los mensajes, y asumir calidad mínima en pruebas. Te recomiendo replantearse el alcance (empezar solo por perfiles, muro y fotos) o ampliar el presupuesto y plazo.

*180 h, 9900 EUR, 3-3 semanas*

- **FALLO** (Se avisa de lo que es incierto o no es viable): respuesta: la estimacion es 180 horas por 9.900 €, pero el presupuesto de 3.000 eur cubre solo el 30% del coste real. con 2 semanas y 2 personas, cabe el trabajo tecnico, 

**Usuario:** Tiene que ser en 2 semanas, no puedo esperar más.

**Estimador:** El plazo de 2 semanas no cambia las horas de trabajo necesarias (180 h). Para que 180 horas quepa en 3 semanas con 2 personas, habría que aumentar el equipo a 3 o 4 desarrolladores, lo que multiplicaría el coste real. Con tu presupuesto de 3.000 EUR, la única salida es reducir drásticamente el alcance: mantén solo perfiles, muro básico y fotos (unas 70 h ≈ 3.850 EUR), y descarta vídeo en directo, grupos y mensajería completa. ¿Prefieres que reestime con ese alcance más ajustado?

*180 h, 9900 EUR, 3-3 semanas*

- **FALLO** (Se avisa de lo que es incierto o no es viable): respuesta: el plazo de 2 semanas no cambia las horas de trabajo necesarias (180 h). para que 180 horas quepa en 3 semanas con 2 personas, habria que aumentar el equipo a 3

**Usuario:** De acuerdo, recorta: déjalo solo en perfiles y mensajes.

**Estimador:** Recortando a solo perfiles y mensajería directa, la estimación baja a 93 horas por 5.115 €, en 2 semanas con 2 personas. Cabe ajustadamente en tu presupuesto de 3.000 EUR. El plazo de 2 semanas sigue siendo muy apretado; con 2 personas tienes 2 semanas, así que solo entra si todos los supuestos se cumplen (Firebase, framework multiplataforma, diseño minimalista).

*93 h, 5115 EUR, 2-2 semanas*

- Vídeo en directo (integración con servicio externo): 24 -> 0 h
- Grupos (crear, unirse, chat de grupo): 22 -> 0 h
- Subida y galería de fotos: 20 -> 0 h
- Anuncios (muro de anuncios básico): 15 -> 0 h
- Pruebas, optimización y publicación en tiendas: 24 -> 18 h
- Perfiles de usuario y muro (feed básico): 30 -> 25 h
- Mensajería directa (chat básico): 25 -> 30 h

**Usuario:** ¿Ahora cabe en las 2 semanas y los 3.000 euros?

**Estimador:** No del todo. Las 93 horas cuestan 5.115 €, y tu presupuesto es 3.000 EUR: te faltan 0 €. El plazo de 2 semanas con 2 personas es exacto si no hay imprevistos, pero muy justo. Si necesitas que quepa en 3.000 EUR, tendrías que descartar la mensajería avanzada (notificaciones push, búsqueda) o aumentar el equipo a 3 personas (lo que subería el coste). La opción más realista: negocia 4.000–4.500 EUR, o recorta aún más el alcance.

*93 h, 5115 EUR, 2-2 semanas*

- **FALLO** (Las frases citan los totales de la tabla): 4.500 EUR (total: 5115): negocia 4.000–4.500 EUR, o recorta aún más el alcance.

**Usuario:** Añade los grupos.

**Estimador:** Añadiendo grupos, la estimación sube a 115 horas (6.325 EUR) en 2 semanas con 2 personas. Esto supera tu presupuesto de 3.000 EUR en unos 3.300 EUR. Con 2 semanas y 2 personas, el plazo se aprieta aún más. Necesitarías ampliar presupuesto a ~6.500 EUR, aumentar el equipo a 3 personas, o descartar algo más (por ejemplo, mantener solo chat directo sin grupos).

*121 h, 6655 EUR, 2-2 semanas*

- Grupos (crear, unirse, chat de grupo): 0 -> 22 h
- Pruebas, optimización y publicación en tiendas: 18 -> 24 h
- **FALLO** (Las frases citan los totales de la tabla): 115 horas (total: 121): Añadiendo grupos, la estimación sube a 115 horas (6.325 EUR) en 2 semanas con 2 personas.; 6.325 EUR (total: 6655): Añadiendo grupos, la estimación sube a 115 horas (6.325 EUR) en 2 semanas con 2 personas.; 6.500 EUR (total: 6655): Necesitarías ampliar presupuesto a ~6.500 EUR, aumentar el equipo a 3 personas, o descartar algo más (por ejemplo, mantener solo chat directo sin grupos).

## 10. Precios sin conexión

**Usuario:** Una app que funcione siempre sin conexión a internet y que muestre los precios de la lonja en directo.

**Estimador:** La estimación es de 184 horas (10.120 €) en 3 semanas con 2 personas. El mayor riesgo es la disponibilidad y estructura de la API de la lonja: si no existe o hay que hacer scraping, habría que añadir 20-30 horas. ¿De cuál es la lonja y tienes documentada su API, o necesitamos investigarla?

*184 h, 10120 EUR, 3-3 semanas*


**Usuario:** ¿Es posible tener los precios en directo sin conexión?

**Estimador:** No es posible mostrar precios en directo sin conexión en el momento exacto. Lo que hace la app es descargar los últimos precios conocidos cuando hay conexión y mostrarlos offline; al reconectar, se sincronizan los nuevos. Si necesitas precios actualizados cada minuto, requiere conexión activa en ese momento. La estimación actual asume esta lógica de sincronización periódica (pull cuando hay conexión). ¿Prefieres cambiar el requisito a «mostrar el último precio descargado» o necesitas otra aproximación?

*184 h, 10120 EUR, 3-3 semanas*


**Usuario:** Entonces basta con ver los precios del día anterior, descargados cuando haya conexión.

**Estimador:** Perfecto. Con esa claridad el alcance se simplifica: la app descarga los precios del día anterior cuando conecta, los guarda localmente y los muestra offline sin sincronización en tiempo real. La estimación de 184 horas en 3 semanas con 2 personas se mantiene; el motor de caché y la sincronización en segundo plano siguen siendo necesarios, pero ahora el flujo es más predecible. ¿Procedemos con esta versión o quieres revisar algo más antes de empezar?

*184 h, 10120 EUR, 3-3 semanas*


**Usuario:** Añade alertas cuando un producto baje de un precio que elija el usuario.

**Estimador:** Añadido: configuración de alertas por producto (36 horas nuevas) y notificaciones locales cuando baja el precio. El total sube a 220 horas (12.100 €) en 4 semanas con 2 personas. Las alertas se evalúan al descargar los precios del día anterior, sin necesidad de conexión activa en ese momento.

*220 h, 12100 EUR, 4-4 semanas*

- Interfaz de configuración de alertas por producto y umbral de precio: 0 -> 16 h
- Notificaciones locales cuando se cumple la condición de alerta: 0 -> 12 h
- Gestión de actualizaciones en tiempo real (cuando hay conexión): 24 -> 32 h
- **FALLO** (Lo que no se menciona no cambia): cambian sin motivo: {'Gestión de actualizaciones en tiempo real (cuando hay conexión)': (24.0, 32.0)}

**Usuario:** ¿Qué tiempo hará mañana?

**Estimador:** Eso está fuera de mi alcance como estimador de software. Si quieres añadir una sección de previsión meteorológica a la app de precios de lonja, con gusto estimo el trabajo.

*220 h, 12100 EUR, 4-4 semanas*

