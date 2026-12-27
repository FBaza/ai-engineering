# Conversaciones de calidad

## Cambios en tareas generales

Pruebas, diseño y similares, que se admiten si no superan lo pedido.

| Conversación | Lo pedido | Tarea | Antes | Ahora | Motivo |
|---|---|---|---|---|---|
| 3 | Añade un chat entre los entrenadores y los socios de su equipo. | Desarrollo del backend (API REST): gestión de socios, pagos, calendario | 50 | 20 | Se añade funcionalidad de chat: infraestructura backend para mensajería en tiempo real, gestión de conversaciones por equipo, almacenamiento y recuperación de historial de mensajes. |

## 1. Panadería

**Usuario:** Necesito una web para mi panadería. Tengo una tienda. Quiero enseñar el catálogo y que la gente encargue productos para recogerlos en la tienda. El pago se hace al recoger.

**Estimador:** Tu web de panadería con catálogo y sistema de pedidos para recoger en tienda requiere 136 horas (7.480 € a 55 EUR/hora) y toma alrededor de 2-3 semanas con 2 personas. El flujo es sencillo porque no hay pago online, así que nos enfocamos en la experiencia del catálogo, el carrito y el área de admin para que gestiones pedidos y recogedas. ¿Te gustaría añadir pago online o una app móvil después del lanzamiento inicial?

*136 h, 7480 EUR, 2-3 semanas*


**Usuario:** ¿Por qué cuesta eso?

**Estimador:** El coste de 7.480 EUR viene de multiplicar 136 horas × 55 EUR/hora (tarifa estándar de desarrollo web en España). Las horas se distribuyen así: 16h en base de datos y autenticación (infraestructura base), 24h en el catálogo (lo que ven tus clientes), 20h en carrito y pedidos, 28h en el área admin para que tú gestiones todo, 12h en emails automáticos, 20h en diseño responsive, y 16h en pruebas y lanzamiento. Es una estimación típica para un SaaS pequeño sin pago online. ¿Hay algo que te parezca alto o bajo?

*136 h, 7480 EUR, 2-3 semanas*


**Usuario:** Añade un aviso por email al cliente cuando su encargo esté listo.

**Estimador:** He sumado 4 horas al módulo de notificaciones (de 12h a 16h) para incluir el aviso por email cuando el pedido está listo. El total sube a 140 horas (7.700 €), sin cambio significativo en el plazo. Es un cambio menor que se integra en el sistema de emails que ya teníamos previsto.

*140 h, 7700 EUR, 2-3 semanas*

- Notificaciones por email (confirmación de pedido, avisos de recogida): 12 -> 16 h

**Usuario:** Me he equivocado: son 2 tiendas, no 1. El cliente tiene que elegir en cuál recoge.

**Estimador:** He añadido 12 horas más por la gestión de 2 tiendas: la base de datos ahora debe soportar múltiples ubicaciones, el carrito requiere que el cliente elija dónde recoge, y el área admin se duplica en complejidad para gestionar productos y pedidos por tienda. El total sube a 152 horas (8.360 €, +12 horas). El plazo se mantiene en 3 semanas con 2 personas.

*152 h, 8360 EUR, 3-3 semanas*

- Diseño de base de datos, autenticación y gestión de usuarios: 16 -> 20 h
- Sistema de carrito y flujo de pedido (sin pago online): 20 -> 24 h
- Área de administración: gestión de productos, pedidos y estado de recogida: 28 -> 32 h

**Usuario:** ¿Qué ha cambiado desde la primera propuesta?

**Estimador:** De la versión 1 a la 3 han sumado 16 horas totales. La principal es que pasaste de 1 tienda a 2: esto afectó a la base de datos (+4h, ahora debe gestionar múltiples ubicaciones), al carrito (+4h, el cliente elige tienda de recogida), y al área admin (+4h, filtros y vistas duplicadas por tienda). También añadiste el aviso por email cuando el encargo está listo (+4h en notificaciones). En resumen: 136h → 152h, 7.480€ → 8.360€.

*152 h, 8360 EUR, 3-3 semanas*


## 2. Salas de reuniones

**Usuario:** Queremos una herramienta interna para reservar las 6 salas de reuniones de la oficina. Los empleados entran con su cuenta de la empresa, ven qué salas están libres y reservan por horas.

**Estimador:** La estimación es 100 horas (5.500 €) en aproximadamente 2 semanas, con un equipo de 2 personas. Es un proyecto típico de herramienta interna, directo y sin complejidades; te recomendaría añadir integración con tu calendario corporativo si lo necesitáis para que los empleados no dupliquen la reserva en dos lugares.

*100 h, 5500 EUR, 2-2 semanas*


**Usuario:** Nuestro presupuesto es de 6.000 euros.

**Estimador:** La estimación actual de 5.500 € cabe dentro de tu presupuesto de 6.000 EUR. Te quedan ~500 EUR de margen, suficientes para ajustes o para incluir una de las opcionales como integración de calendario (12 h) o reportes de uso (10 h).

*100 h, 5500 EUR, 2-2 semanas*


**Usuario:** Añade una vista semanal con todas las salas a la vez.

**Estimador:** Añadida la vista semanal con todas las salas a la vez. Incremento: 8 horas (+440 EUR). El total sube a 108 horas (5.940 €), que sigue dentro de tu presupuesto de 6.000 EUR.

*108 h, 5940 EUR, 2-2 semanas*

- Interfaz de visualización de salas y disponibilidad (calendario/horario): 24 -> 32 h

**Usuario:** ¿Cuánto me ahorraría sin la vista semanal? Todavía no la quites.

**Estimador:** Sin la vista semanal te ahorrarías 8 horas (440 EUR), bajando a 100 h (5.500 EUR). La vista semanal es el cambio que hicimos en la última versión; si la descartas, volvemos a la estimación anterior. Pero de momento la mantenemos, así que sigues en 108 h (5.940 EUR).

*108 h, 5940 EUR, 2-2 semanas*


**Usuario:** Vale, quita la vista semanal.

**Estimador:** Descartada la vista semanal. La estimación vuelve a 100 horas (5.500 €), dentro de tu presupuesto de 6.000 EUR. Te quedan 440 € de margen para cualquier ajuste.

*100 h, 5500 EUR, 2-2 semanas*

- Interfaz de visualización de salas y disponibilidad (calendario/horario): 32 -> 24 h

## 3. Club deportivo

**Usuario:** Una app móvil para los socios de un club deportivo, en iPhone y Android. Cada socio ve su ficha, paga las cuotas desde la app y consulta el calendario de partidos y entrenamientos. El club necesita un panel para gestionarlo todo.

**Estimador:** La estimación es de 254 horas (13.970 €) en 4 semanas con un equipo de 3 personas (backend, móvil y frontend). El proyecto cubre las apps iOS y Android, el backend, pagos integrados y un panel de administración. Te recomiendo añadir notificaciones push y estadísticas en una fase 2 si quieres maximizar engagement de socios y visibilidad para el club.

*254 h, 13970 EUR, 4-4 semanas*


**Usuario:** Quita el pago de las cuotas, lo seguiremos haciendo por el banco.

**Estimador:** Eliminamos la integración de pagos y simplificamos las apps iOS y Android: quitan 12 + 12 + 20 = 44 horas. Nueva estimación: 210 horas (11.550 €) en 3-4 semanas con el mismo equipo de 3 personas.

*210 h, 11550 EUR, 3-4 semanas*

- Integración de pasarela de pagos (Stripe, PayPal u similar): 20 -> 0 h
- App iOS: ficha del socio, pago de cuotas, calendario: 48 -> 36 h
- App Android: ficha del socio, pago de cuotas, calendario: 48 -> 36 h

**Usuario:** ¿Cuál es la tarea más larga y por qué?

**Estimador:** La tarea más larga es el desarrollo del backend (50 horas). Gestiona la lógica de autenticación de socios, consultas al calendario de partidos y entrenamientos, y la base de datos relacional que sostiene todo el sistema. Es el cuello de botella porque las dos apps móviles y el panel web dependen de sus endpoints REST para funcionar.

*210 h, 11550 EUR, 3-4 semanas*


**Usuario:** Añade un chat entre los entrenadores y los socios de su equipo.

**Estimador:** Añadimos 52 horas: 20 en backend (infraestructura de mensajería en tiempo real, gestión de conversaciones por equipo) y 32 en las apps (UI del chat, envío/recepción, notificaciones). Nueva estimación: 212 horas (11.660 €) en 4 semanas con el mismo equipo de 3 personas. Asumimos que el chat es por equipos (entrenador + sus socios) y funciona con WebSocket o similar.

*212 h, 11660 EUR, 4-4 semanas*

- Chat en tiempo real (apps iOS y Android): UI de conversaciones, envío y recepción de mensajes, notificaciones de nuevos mensajes: 0 -> 32 h
- Desarrollo del backend (API REST): gestión de socios, pagos, calendario: 50 -> 20 h

**Usuario:** Lo necesitamos en 3 meses.

**Estimador:** La estimación actual de 212 horas cabe sin problemas en 3 meses. Con 2 personas (supuesto), serían 6 semanas; con 3, poco más de 4 semanas. Tienes margen para incorporar mejoras o para ajustes durante el desarrollo sin presión de plazo.

*212 h, 11660 EUR, 4-4 semanas*


**Usuario:** Enséñame la estimación para el equipo técnico.

**Estimador:** Enviado: desglose por componentes técnicos, riesgos identificados en WebSocket y escalabilidad del chat, asunciones sobre stack nativo y equipo de 3 personas, y drivers de incertidumbre en autenticación y data legacy. Estimación vigente: 212 h (11.660 €), 4 semanas. Cabe en tu plazo de 3 meses con margen.

*212 h, 11660 EUR*

- estimate_changed: true
- version: 4
- total_hours_range: [212.0, 234]
- components: [{"name": "Backend & Infraestructura", "hours": 40.0, "notes": "Arquitectura REST + WebSocket para chat en tiempo real. Modelo de datos: socios, equipos, eventos, conversaciones. Autenticación con rol de acceso (socio/entrenador/admin). Integración de pasarela de pagos: 0h (descartado por cliente, mantiene pagos por banco)."}, {"name": "Apps iOS & Android", "hours": 104.0, "notes": "Nativas. Ficha del socio (lectura de datos personales), calendario interactivo, chat por equipos con notificaciones en tiempo real. UI/UX proporcionada por cliente."}, {"name": "Panel Web de Administración", "hours": 40.0, "notes": "Responsive, acceso restringido por rol. Gestión de socios, eventos, reportes básicos. Framework ligero (React recomendado)."}, {"name": "Publicación & QA", "hours": 28.0, "notes": "Pruebas end-to-end, ajustes finales, publicación en App Store y Google Play. Incluye gestión de certificados y perfiles de distribución."}]
- technical_risks: ["WebSocket en entorno móvil: gestión de desconexiones inesperadas, reconexión automática y consistencia del historial de chat bajo conectividad intermitente.", "Escalabilidad del backend: si el chat crece (100+ socios simultáneos), la carga en WebSocket puede saturarse. Considerar Redis para pub/sub o migrar a arquitectura de eventos.", "Sincronización de datos entre apps y backend: especialmente en ficha del socio y eventos del calendario; requiere invalidación de caché inteligente.", "Notificaciones push en segundo plano: implementación diferente en iOS (APNs) y Android (FCM); validar entrega y manejo de payloads complejos.", "Autenticación de tokens: expiración y refresh en las apps sin logout forzado; especialmente crítico en chat de larga duración."]
- stack_assumptions: ["No existe backend previo; construimos uno desde cero con API REST estándar + WebSocket.", "Apps nativas iOS (Swift) y Android (Kotlin); el diseño visual (UI kit, iconografía) lo proporciona el cliente.", "Calendario simple: solo visualización de eventos; no incluye confirmación de asistencia ni estadísticas en este scope.", "Chat por equipos (entrenador + socios de ese equipo); no es 1-a-1 ni global.", "Panel web responsive, desarrollado con framework ligero (React o similar); acceso restringido por rol de administrador.", "WebSocket o tecnología similar para mensajería en tiempo real.", "Equipo: 1 dev backend + 1 dev móvil + 1 dev frontend (supuesto, no consta en brief original).", "Pagos de cuotas fuera de scope: se hacen por el banco."]
- uncertainty_drivers: ["Complejidad de la autenticación y autorización: si el cliente requiere SSO o integración con sistema de miembros existente, suma 15-20h.", "Requisitos de chat más allá del alcance: búsqueda en historial, pinning de mensajes, reacciones emoji, o menciones (@nombre) pueden sumar 10-15h.", "Volumen de datos históricos en calendario: si hay miles de eventos o años de historial, optimizar índices y paginación suma 8-12h.", "Certificados iOS y configuración de distribución: si es la primera vez publicando en App Store, gestión de certificados y perfiles puede alargar QA en 4-6h.", "Integración con sistema de gestión de equipos existente: si el club usa software de terceros (ej: gestión de afiliados, nómina), la API puede no estar documentada o requerir adaptadores."]
- total_hours: 212.0
- total_cost_eur: 11660.0
- previous_total_hours: 212.0
- previous_total_cost_eur: 11660.0
- **FALLO** (Las cifras son las mismas al cambiar de vista): ha creado una version nueva

**Usuario:** Ahora para la persona que gestiona el proyecto.

**Estimador:** Estimación vigente: 212 horas (11.660 €), distribuidas en 6 fases secuenciales que caben en tu plazo de 3 meses con equipo de 3 personas. El hito crítico es el diseño visual (fase 1): sin él, las apps iOS y Android no pueden avanzar. Publicación en tiendas es la fase final; requiere certificados y perfiles listos con tiempo. Los mayores riesgos están en backend (escalabilidad del WebSocket para chat) y en la gestión de certificados iOS para distribución.

*212 h, 11660 EUR, 3-3 semanas*

- version: 4
- duration_weeks_range: [3, 3]
- duration_basis: "212 horas de trabajo y 3 personas"
- phases: [{"name": "Fase 1: Diseño de arquitectura, modelo de datos y autenticación", "weeks": 0.2, "risk_level": "low"}, {"name": "Fase 2: Desarrollo del backend (API REST y WebSocket para chat)", "weeks": 0.2, "risk_level": "medium"}, {"name": "Fase 3: App iOS (ficha del socio, calendario, chat)", "weeks": 0.3, "risk_level": "medium"}, {"name": "Fase 4: App Android (ficha del socio, calendario, chat)", "weeks": 0.3, "risk_level": "medium"}, {"name": "Fase 5: Panel web de administración (gestión de socios, eventos, reportes)", "weeks": 0.4, "risk_level": "low"}, {"name": "Fase 6: Chat en tiempo real y pruebas finales", "weeks": 0.6, "risk_level": "medium"}]
- milestones: [{"name": "Arquitectura y modelo de datos validados", "week": 0.2}, {"name": "Backend funcional (APIs REST + WebSocket)", "week": 0.4}, {"name": "App iOS lista para testing interno", "week": 0.7}, {"name": "App Android lista para testing interno", "week": 1.1}, {"name": "Panel de administración funcional", "week": 1.4}, {"name": "Ambas apps publicadas en tiendas, proyecto lanzado", "week": 2.0}]
- team_composition: {"roles": ["1 desarrollador backend (REST + WebSocket)", "1 desarrollador móvil (iOS + Android nativo)", "1 desarrollador frontend (panel web)"], "size": 3}
- blockers: ["Diseño visual (UI kit, iconografía) debe estar listo antes de que las apps comiencen; retraso aquí afecta a fases 3 y 4.", "Certificados y perfiles de distribución de Apple y Google deben estar preparados antes de la fase 6; sin ellos no se puede publicar.", "Acceso a datos de socios existentes (si están en un sistema legacy): si no hay API documentada, la integración en fase 2 se alarga.", "Requisitos de autenticación o SSO del club no están confirmados; si son más complejos que usuario/contraseña, fase 1 se expande.", "Especificación del chat (alcance exacto: solo mensajes, o también búsqueda, pinning, reacciones) debe estar cerrada antes de fase 2."]
- total_hours: 212.0
- total_cost_eur: 11660.0
- **FALLO** (Las cifras son las mismas al cambiar de vista): semanas: [4, 4] -> [3, 3]

**Usuario:** Y ahora un resumen para dirección.

**Estimador:** Resumen ejecutivo para dirección: App móvil para socios de club deportivo (iOS y Android) + panel web de administración. Coste total 11.660 €, duración 3 semanas con equipo de 3 personas, cabe en tu plazo de 3 meses. Funcionalidades: ficha del socio, calendario de partidos/entrenamientos, chat en tiempo real entre entrenadores y equipos, panel de gestión de socios y reportes. Riesgos principales: certificados de publicación, alcance del chat, integración con datos legacy del club. Recomendación: procede, pero asegura diseño visual listo antes de que las apps comiencen y cierra especificación de chat ahora.

*212 h, 11660 EUR, 3-3 semanas*

- version: 4
- headline_cost_range: {"min_eur": 11660.0, "max_eur": 12826}
- headline_duration_range: {"min_weeks": 3, "max_weeks": 3}
- duration_basis: "212 horas de trabajo y 3 personas"
- confidence_level: "high"
- top_three_risks: ["Certificados y perfiles de publicación en App Store y Google Play no disponibles a tiempo: retrasa la fase final de lanzamiento en 1-2 semanas.", "Especificación incompleta del chat en tiempo real (alcance de funcionalidades: búsqueda, pinning, reacciones): si se amplía más allá de mensajes básicos, suma 10-15 horas y ajusta el plazo.", "Autenticación o integración con sistema de gestión de socios existente más compleja de lo previsto: retrasa la fase 2 (backend) en 15-20 horas si requiere adaptadores o SSO."]
- go_no_go_recommendation: "GO. La estimación de 212 horas en 11.660 € cabe cómodamente en tu plazo de 3 meses con equipo de 3 personas (aproximadamente 3 semanas de trabajo efectivo). El proyecto es viable técnicamente y tiene margen para ajustes. Acción recomendada: cierra ahora la especificación del chat, confirma disponibilidad de diseño visual (blocker crítico para las apps), y prepara los certificados de distribución en paralelo con el desarrollo backend. Sin estos tres puntos apalancados, el lanzamiento se retrasa."
- total_hours: 212.0
- total_cost_eur: 11660.0
- **FALLO** (Las cifras son las mismas al cambiar de vista): semanas: [4, 4] -> [3, 3]

## 4. Almacén

**Usuario:** Sistema para gestionar un almacén de recambios: entradas, salidas y existencias con lector de códigos de barras. Hay tres tipos de usuario con permisos distintos: operario, encargado y administración.

**Estimador:** La estimación es de 140 horas (7.700 €) en aproximadamente 2-3 semanas, con un equipo de 2 desarrolladores. El sistema cubre entrada/salida con códigos de barras, consultas de existencias y un panel administrativo con tres niveles de permisos. La mayor incertidumbre está en la integración exacta del lector de barras; te recomendamos confirmar el modelo/protocolo concreto antes de empezar.

*140 h, 7700 EUR, 2-3 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 140.0 h; esperado 250-650

**Usuario:** Corrección: son 3 almacenes, no 1, y a veces se mueve material de uno a otro.

**Estimador:** La gestión de múltiples almacenes y movimientos internos incrementa 12 horas, principalmente en diseño de datos, consultas de inventario y panel administrativo. La estimación total sube a 152 horas (8.360 €) en 3 semanas con 2 personas. Confirma si necesitas sincronización de datos entre almacenes remotos o si todo está centralizado.

*152 h, 8360 EUR, 3-3 semanas*

- Diseño de BD, autenticación y control de acceso por roles: 20 -> 24 h
- Gestión de existencias y consultas de inventario: 24 -> 28 h
- Panel de administración: usuarios, reportes, auditoría: 28 -> 32 h

**Usuario:** ¿Cabe en 30.000 euros?

**Estimador:** Sí, cabe ampliamente. La estimación actual es 8.360 € a 55 €/hora. Con 30.000 € tienes margen para absorber imprevistos, mejoras o cambios de alcance sin salirte del presupuesto.

*152 h, 8360 EUR, 3-3 semanas*


**Usuario:** Añade informes mensuales de consumo por almacén.

**Estimador:** Los informes mensuales de consumo por almacén añaden 8 horas a la tarea de panel administrativo (de 32 a 40 h). El total sube a 160 horas (8.800 €) en 3 semanas con 2 personas. Sigues dentro del presupuesto de 30.000 €.

*160 h, 8800 EUR, 3-3 semanas*

- Panel de administración: usuarios, reportes, auditoría: 32 -> 40 h

**Usuario:** ¿Por qué suben las horas?

**Estimador:** Las horas suben porque cada cambio que has pedido añade complejidad real al código: pasar de 1 a 3 almacenes requiere un modelo de datos más robusto (relaciones entre ubicaciones, trazabilidad de movimientos internos) y consultas más complejas; los informes mensuales de consumo exigen agregación de datos, filtrado temporal y generación estructurada de reportes. Son trabajo adicional genuino, no inflación de estimación.

*160 h, 8800 EUR, 3-3 semanas*


## 5. Tienda con ERP

**Usuario:** Tienda online de material eléctrico con unos 8.000 productos. Tiene que sincronizar precios y existencias con nuestro ERP, cobrar con dos pasarelas de pago, Redsys y PayPal, y enviar los pedidos a la empresa de transporte para generar etiquetas y hacer el seguimiento.

**Estimador:** La estimación es 376 horas por 20.680 € a 55 EUR/hora, con 6 semanas de duración para un equipo de 2 desarrolladores. Las fases críticas son la sincronización ERP (que depende mucho de cómo exponga sus datos) y la integración con la empresa de transporte; ambas son puntos de riesgo. Te recomiendo validar cuanto antes las APIs disponibles en tu ERP y en el operador logístico para ajustar esa estimación.

*376 h, 20680 EUR, 6-6 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 376.0 h; esperado 500-1300

**Usuario:** Quita PayPal, nos quedamos solo con Redsys.

**Estimador:** Listo. Eliminamos la integración con PayPal: la fase de pasarelas baja de 44h a 24h. Nueva estimación total: 356 horas por 19.580 €, 6 semanas con el mismo equipo de 2 personas.

*356 h, 19580 EUR, 6-6 semanas*

- Integración con pasarelas de pago (Redsys y PayPal): 44 -> 24 h

**Usuario:** El presupuesto máximo es de 60.000 euros.

**Estimador:** La estimación actual de 19.580 € cabe holgadamente en tu presupuesto de 60.000 EUR. Tienes margen para añadir funcionalidades opcionales como sistema de recomendaciones (24h), programa de fidelización y cupones (32h), o soporte post-lanzamiento (40h), sin superar el límite.

*356 h, 19580 EUR, 6-6 semanas*


**Usuario:** Añade la gestión de devoluciones.

**Estimador:** Añadida gestión de devoluciones: 44h de trabajo para el flujo completo (solicitud, autorización, reembolso y recogida logística). Nueva estimación: 400 horas por 22.000 €, 6-7 semanas con 2 personas. Sigues dentro del presupuesto de 60.000 EUR con amplio margen.

*400 h, 22000 EUR, 6-7 semanas*

- Gestión de devoluciones: flujo de solicitud, autorización, reembolso y seguimiento: 0 -> 44 h

**Usuario:** Resúmeme los cambios que hemos hecho hasta ahora.

**Estimador:** Hemos hecho tres cambios desde el inicio: 1) Eliminamos PayPal y nos quedamos solo con Redsys (-20h, quedó en 356h por 19.580€). 2) Fijamos presupuesto máximo de 60.000€, que tu estimación actual de 22.000€ cubre ampliamente. 3) Añadimos gestión completa de devoluciones (+44h, llegamos a 400h por 22.000€). Pasamos de 376h a 400h en total, durando 6-7 semanas con 2 personas, siempre dentro del presupuesto.

*400 h, 22000 EUR, 6-7 semanas*


**Usuario:** Enséñame la estimación para el equipo técnico.

**Estimador:** Estimación de 400 horas (22.000 €, a 55 EUR/hora) para 6-7 semanas con 2 desarrolladores. Desglosado en 10 tareas: arquitectura y auth, catálogo de 8k productos, sincronización ERP, carrito y checkout, Redsys, integración transportista, panel admin, PCI-DSS y performance, testing y despliegue, y gestión de devoluciones. Los riesgos principales están en las integraciones externas (ERP y transportista): valida sus APIs cuanto antes. Tienes 38.000 EUR de margen respecto a tu presupuesto máximo, suficiente para funcionalidades opcionales como recomendaciones, fidelización o soporte post-lanzamiento.

*400 h, 22000 EUR*

- version: 3
- total_hours_range: [400.0, 440]
- components: [{"name": "Backend & Arquitectura", "hours": 192.0, "notes": "Incluye autenticación, sincronización ERP, panel admin, PCI-DSS y testing."}, {"name": "Frontend & UX", "hours": 132.0, "notes": "Catálogo responsive, carrito checkout y portal de devoluciones cliente."}, {"name": "Integraciones Externas", "hours": 76.0, "notes": "Pasarela Redsys e integración con transportista para etiquetas y seguimiento."}]
- technical_risks: ["Sincronización ERP: si no expone API REST documentada o requiere acceso SFTP/BD complejo, suma 40h.", "Integración transportista: si solo ofrece integración manual o API no documentada, suma 30h.", "PCI-DSS compliance: depende de la arquitectura de Redsys (hosted fields vs tokenización); si requiere certificación externa adicional, suma 15-20h.", "Volumen de datos: 8.000 productos con sincronización continua puede requerir optimización de índices y caché; impacto potencial +15h si no se dimensiona correctamente.", "Gestión de devoluciones: reembolsos automáticos vía Redsys pueden tener latencia o rechazos; si requiere cálculo de impuestos o ajustes contables especiales, suma 15h."]
- stack_assumptions: ["El ERP expone API REST documentada o se dispone de acceso SFTP/BD para sincronización; si no, suma 40h.", "La empresa de transporte tiene API disponible; si solo ofrece integración manual o compleja, suma 30h.", "Se asume diseño responsive/mobile incluido en cada fase, sin app nativa.", "El cliente aporta nombre de dominio, certificado SSL y hosting; nosotros hacemos el despliegue técnico.", "La gestión de devoluciones incluye reembolsos automáticos vía Redsys; si requiere cálculo de impuestos o ajustes contables especiales, suma 15h.", "Equipo de 2 desarrolladores (supuesto, no consta en la petición)."]
- uncertainty_drivers: ["Calidad y documentación de la API del ERP: diferencia potencial de 40h.", "Capacidades y documentación de la API del transportista: diferencia potencial de 30h.", "Requisitos exactos de PCI-DSS y política de reembolsos: diferencia potencial de 15-20h.", "Volumen y frecuencia de sincronización de precios/stock: si es en tiempo real vs. batch nocturno, impacta arquitectura y testing +10-20h.", "Número de flujos de devolución y políticas especiales (parciales, cambios, etc.): diferencia potencial de 10-15h."]
- total_hours: 400.0
- total_cost_eur: 22000.0

**Usuario:** Ahora para la persona que gestiona el proyecto.

**Estimador:** Proyecto de 400 horas (22.000 €, 6-7 semanas con 2 personas) estructurado en 9 fases con 8 hitos visibles. Las fases críticas son la sincronización ERP (riesgo alto, depende de tu API) y la integración con transportista (riesgo alto, valida su documentación). Te recomiendo resolver los bloqueantes conocidos en las primeras dos semanas para evitar retrasos. Tienes 6-7 semanas de trabajo y amplio margen presupuestario para funcionalidades opcionales.

*400 h, 22000 EUR, 6-7 semanas*

- version: 3
- duration_weeks_range: [6, 7]
- duration_basis: "400 horas de trabajo y 2 personas"
- phases: [{"name": "Fundamentos: arquitectura, datos y autenticación", "weeks": 0.5, "risk_level": "low"}, {"name": "Catálogo: importación, búsqueda y fichas de 8.000 productos", "weeks": 0.7, "risk_level": "medium"}, {"name": "Sincronización automática con ERP (precios y stock)", "weeks": 0.8, "risk_level": "high"}, {"name": "Experiencia de compra: carrito y checkout", "weeks": 0.6, "risk_level": "low"}, {"name": "Pasarela de pago: integración Redsys", "weeks": 0.3, "risk_level": "medium"}, {"name": "Logística: integración con transportista (etiquetas y seguimiento)", "weeks": 0.7, "risk_level": "high"}, {"name": "Panel administrativo: pedidos, usuarios y devoluciones", "weeks": 1.1, "risk_level": "medium"}, {"name": "Seguridad PCI-DSS y optimización de performance", "weeks": 0.4, "risk_level": "medium"}, {"name": "Testing completo, corrección de errores y despliegue", "weeks": 0.6, "risk_level": "medium"}]
- milestones: [{"name": "Arquitectura y modelo de datos validado", "week": 0.5}, {"name": "Catálogo de productos importado y funcional", "week": 1.1}, {"name": "Sincronización ERP operativa (precios y stock en tiempo real)", "week": 1.9}, {"name": "Carrito y checkout completos", "week": 2.5}, {"name": "Pagos con Redsys integrados y probados", "week": 2.9}, {"name": "Integración con transportista lista (etiquetas y seguimiento)", "week": 3.6}, {"name": "Panel admin y gestión de devoluciones operativos", "week": 4.7}, {"name": "Seguridad certificada (PCI-DSS) y performance optimizada", "week": 5.1}, {"name": "Tienda online lista para producción", "week": 5.7}]
- team_composition: {"roles": ["Desarrollador Full-Stack (Backend + Frontend)", "Desarrollador Full-Stack (Backend + Frontend)"], "size": 2}
- blockers: ["API del ERP no disponible o no documentada: requiere acceso SFTP/BD alternativo; suma 40h si no se resuelve antes de fase 3.", "API del transportista no disponible o integración manual: suma 30h si no se resuelve antes de fase 6.", "Certificado SSL y hosting no provisionados: retrasa despliegue en fase 9.", "Requisitos exactos de PCI-DSS no clarificados con cliente: impacta diseño de arquitectura en fase 1 y testing en fase 8.", "Políticas de devolución y reembolso no definidas: impacta diseño de flujo en fase 7.", "Volumen de sincronización ERP no estimado: si es en tiempo real vs. batch, afecta arquitectura en fase 1 y testing en fase 9."]
- total_hours: 400.0
- total_cost_eur: 22000.0

**Usuario:** Y ahora un resumen para dirección.

**Estimador:** Tienda online de material eléctrico, 8.000 productos, sincronización ERP, Redsys, transportista e integración logística completa, más gestión de devoluciones: 400 horas por 22.000 € en 6-7 semanas con 2 personas. Presupuesto máximo 60.000 EUR: **tienes margen de 38.000 EUR**. Los tres riesgos críticos son las APIs externas (ERP y transportista) y PCI-DSS; valídalos antes de comenzar. El proyecto es viable y recomendable.

*400 h, 22000 EUR, 6-7 semanas*

- version: 3
- headline_cost_range: {"min_eur": 22000.0, "max_eur": 24200}
- headline_duration_range: {"min_weeks": 6, "max_weeks": 7}
- duration_basis: "400 horas de trabajo y 2 personas"
- confidence_level: "high"
- top_three_risks: ["Sincronización ERP: si la API no está documentada o no es accesible, el proyecto se retrasa 2-3 semanas y suma 40 horas de coste. Acción: valida acceso y documentación en la semana 1.", "Integración con transportista: si no dispone de API estable o requiere integración manual, suma 30 horas y retrasa 1-2 semanas. Acción: obtén especificaciones técnicas antes de iniciar.", "Requisitos de PCI-DSS no clarificados: si la tienda requiere certificación externa o auditoría adicional, suma 15-20 horas. Acción: aclara scope de compliance con cliente y asesor legal en semana 1."]
- go_no_go_recommendation: "GO. El proyecto está bien dimensionado: 400 horas por 22.000 € cabe cómodamente en tu presupuesto máximo de 60.000 EUR, dejando 38.000 EUR de margen para cambios, funcionalidades opcionales (recomendaciones, fidelización) o soporte post-lanzamiento. Los riesgos son gestionables si validas las integraciones externas en las primeras dos semanas. Equipo de 2 desarrolladores es adecuado para 6-7 semanas. Recomendación: firma el contrato, pero incluye cláusula de bloqueantes externos (APIs de terceros) y un buffer de 10% en plazo si las integraciones se complican."
- total_hours: 400.0
- total_cost_eur: 22000.0

## 6. Datos de proveedores

**Usuario:** Un proceso diario que recoja los datos de ventas de 4 proveedores, cada uno en un formato distinto (API, CSV por FTP, Excel por correo y una base de datos), los limpie, los una y los muestre en un panel con filtros y alertas si falta algún dato.

**Estimador:** La estimación es 168 horas (9.240 €) en 3 semanas para un equipo de 2 desarrolladores. Incluye todas las integraciones, transformación, orquestación diaria, panel y alertas. Es realista si las fuentes están bien documentadas y el volumen de datos es moderado (hasta decenas de miles de registros diarios).

*168 h, 9240 EUR, 3-3 semanas*

- **FALLO** (La primera estimacion esta en su rango de horas): 168.0 h; esperado 350-1000

**Usuario:** Añade un quinto proveedor, que entrega ficheros XML.

**Estimador:** Se suma +8 horas a la fase de integración (de 36 a 44) por el parsing y validación del XML. La estimación total sube a 176 horas (9.680 €) en 3 semanas. Si el XML tiene esquemas complejos o variables, podría requerir más tiempo.

*176 h, 9680 EUR, 3-3 semanas*

- Integración de fuentes (API, FTP, correo, BD): 36 -> 44 h

**Usuario:** ¿Qué riesgos ves?

**Estimador:** Los principales riesgos son: (1) **Esquemas variables en XML o cambios no documentados** en cualquiera de las 5 fuentes, especialmente el XML nuevo, que forzarían refactorización de parsers y validadores; (2) **Disponibilidad y credenciales de las fuentes** —si alguna API cae frecuentemente, el FTP requiere rotación de claves o el correo falla, el pipeline se rompe— (3) **Volumen inesperado** si los datos crecen más allá de lo estimado, especialmente en ingesta simultánea; (4) **Calidad de datos en origen** —duplicados, valores nulos sin patrón, fechas inconsistentes— que hagan la limpieza mucho más compleja que lo presupuestado; (5) **Alertas mal calibradas** si no hay claridad sobre qué exactamente es "dato faltante" (campo nulo, proveedor offline, registro incompleto). Te recomendaría validar con el cliente los esquemas exactos del XML y del Excel, acordar SLAs de disponibilidad de cada fuente, y definir reglas de alerta antes de empezar.

*176 h, 9680 EUR, 3-3 semanas*


**Usuario:** Corrijo: tiene que ejecutarse cada hora, no una vez al día.

**Estimador:** La ejecución horaria suma 12 horas totales (660 €): +8 h en orquestación (scheduler, reintentos, state management) y +4 h en transformación (idempotencia, reconciliación). La estimación sube a 188 horas (10.340 €) en 3 semanas. El riesgo de solapamientos y duplicados entre ejecuciones es alto; recomendaría usar un orquestador robusto (Airflow, Dagster) y validar idempotencia en cada transformación.

*188 h, 10340 EUR, 3-3 semanas*

- Orquestación horaria del pipeline (scheduler, logging, manejo de errores): 20 -> 28 h
- Limpieza, validación y transformación de datos: 28 -> 32 h
- **FALLO** (Un dato corregido queda corregido en la ficha): sigue el dato antiguo

**Usuario:** La tarifa que aplicamos es de 70 euros la hora.

**Estimador:** Con tarifa de 70 €/hora, el coste total sube a 13.160 € (188 horas). Las horas de trabajo no cambian, solo el importe.

*188 h, 13160 EUR, 3-3 semanas*


## 7. Organizar mi negocio

**Usuario:** Quiero algo para organizar mejor mi negocio.

**Estimador:** La descripción es demasiado abierta para estimar. ¿Qué necesitas organizar exactamente? Por ejemplo: gestión de clientes/contactos, facturación, inventario, tareas de equipo, documentos, horarios, seguimiento de proyectos. Cuéntame más detalles y te daré una estimación precisa.


**Usuario:** Es un taller mecánico con 3 empleados. Quiero controlar las citas y las reparaciones.

**Estimador:** Estimamos 124 horas (6.820 €) para un sistema web completo de citas y reparaciones adaptado a un taller de 3 personas. Incluye calendario, órdenes de trabajo, seguimiento de estado e informes básicos. Estará listo en aproximadamente 2 semanas.

*124 h, 6820 EUR, 2-2 semanas*


**Usuario:** Añade avisos a los clientes cuando su coche esté listo.

**Estimador:** He añadido 6 horas a la gestión de reparaciones para incluir los avisos automáticos al cliente cuando su coche está listo. El total es ahora 130 horas (7.150 €), en 2 semanas con 3 personas. Si prefieres notificaciones por SMS en lugar de email, está en la lista de opcionales adicionales.

*130 h, 7150 EUR, 2-2 semanas*

- Gestión de reparaciones: órdenes de trabajo, asignación a empleados, seguimiento de estado: 36 -> 42 h

**Usuario:** ¿Qué has supuesto por tu cuenta?

**Estimador:** He asumido que es una herramienta web accesible desde cualquier PC o móvil del taller; que un empleado tiene permisos de administración y los otros dos ven solo sus propias reparaciones; que los avisos son por email cuando una cita está próxima, una reparación cambia de estado, o el coche está listo; y que no hay integración con sistemas externos ni pagos online. También asumo equipo de 3 personas, que ya acordamos. Si alguno de estos supuestos es incorrecto, te lo cambio sin coste.

*130 h, 7150 EUR, 2-2 semanas*


**Usuario:** Corrección: somos 5 empleados en el taller, no 3.

**Estimador:** He actualizado el supuesto: ahora son 5 empleados en el taller, con uno como administrador y los otros cuatro viendo solo sus reparaciones. La estimación de 130 horas (7.150 €, 1 semana con 3 personas de desarrollo) no cambia porque la complejidad del sistema es la misma; el número de empleados afecta solo a cómo se distribuyen los permisos y datos, no al trabajo de desarrollo.

*130 h, 7150 EUR, 1-1 semanas*

- **FALLO** (Un dato corregido queda corregido en la ficha): ha tomado a los empleados del cliente por el equipo de desarrollo (5)

## 8. Como la competencia

**Usuario:** Una app como la de la competencia, pero mejor.

**Estimador:** No puedo estimar sin conocer qué hace esa app. ¿Cuál es el propósito principal (redes sociales, e-commerce, productividad, etc.), qué plataformas necesitas (iOS, Android, o ambas), y cuáles son las 3–4 funcionalidades clave que la harían 'mejor' que la competencia? Con esos datos te daré una estimación precisa.


**Usuario:** Me refiero a reparto de comida a domicilio: restaurantes, clientes y repartidores.

**Estimador:** La estimación es 550 horas (30.250 €) en 6 semanas con 3 personas. Es un proyecto estándar de food delivery: lo que te diferenciará es la UX en cada rol y qué optimizaciones hagas en matching de repartidores y seguimiento. Los extras recomendados (rutas, analytics, lealtad) son típicos en apps maduras de este tipo.

*550 h, 30250 EUR, 6-6 semanas*


**Usuario:** ¿Cuánto costaría?

**Estimador:** 30.250 € a razón de 55 EUR/hora (tarifa estándar para desarrollo móvil). Si tu tarifa es distinta, indícala y recalculo.

*550 h, 30250 EUR, 6-6 semanas*


**Usuario:** Al principio solo funcionará en una ciudad.

**Estimador:** Al funcionar solo en una ciudad se reducen 45 horas: no hay que gestionar zonas geográficas, replicación regional ni matching complejo entre áreas distantes. El nuevo total es 505 horas (27.775 €), en 5-6 semanas con 3 personas.

*505 h, 27775 EUR, 5-6 semanas*

- Backend: autenticación, gestión de órdenes, pagos y tracking: 120 -> 100 h
- App repartidor: asignación de entregas, navegación GPS, confirmación: 70 -> 55 h
- App restaurante: recepción de órdenes, gestión de estado, reportes: 70 -> 60 h

**Usuario:** ¿Qué me recomiendas añadir?

**Estimador:** Te recomiendo tres extras: (1) **Optimización de rutas** (60h): reduce tiempos de entrega y combustible, es muy valorado por repartidores y clientes; (2) **Analytics y reportes** (40h): dashboard para restaurantes con pedidos, ingresos, horarios pico —clave para que sigan usando tu app; (3) **Lealtad** (30h): puntos por compra, descuentos recurrentes, engancha clientes. El primero es el que más ROI genera; los otros dos son estándar en food delivery maduro.

*505 h, 27775 EUR, 5-6 semanas*


## 9. Red social en 2 semanas

**Usuario:** Una red social completa: perfiles, muro, fotos, vídeos en directo, mensajes, grupos y anuncios. Tiene que estar en 2 semanas y tengo 3.000 euros.

**Estimador:** El proyecto tal como está descrito no es viable en las restricciones indicadas. Una red social completa con perfiles, muro, fotos, vídeos en directo, mensajes, grupos y anuncios requiere mínimo 800–1.200 horas de desarrollo (backend, frontend móvil en 2 plataformas, diseño, testing, publicación), lo que con 3 personas sería 8–12 semanas y costaría 44.000–66.000 EUR. Con 3.000 EUR y 2 semanas, podrías cubrir únicamente un MVP muy simplificado: perfiles básicos + muro de texto + mensajes directos, sin vídeos en directo ni soporte multiplataforma completo. Te recomiendo replantearte el alcance, el presupuesto o el plazo.


**Usuario:** Tiene que ser en 2 semanas, no puedo esperar más.

**Estimador:** Con un presupuesto de 3.000 EUR y 2 semanas no es posible entregar una red social completa con perfiles, muro, fotos, vídeos en directo, mensajes, grupos y anuncios, ni siquiera un MVP funcional en ambas plataformas. El coste mínimo sería 10–15 veces superior y el tiempo 4–6 veces mayor. Te propongo que definas cuál es el absolutamente crítico (ej: solo perfiles + muro de texto en una plataforma) y replantees presupuesto y equipo; así podemos hacer una estimación realista.


**Usuario:** De acuerdo, recorta: déjalo solo en perfiles y mensajes.

**Estimador:** Incluso con solo perfiles y mensajes, 220 horas a 12.100 € supera tu presupuesto en más de 4 veces. Con 3.000 EUR y 2 semanas no hay forma de entregar una app multiplataforma funcional. Te queda elegir: (1) una sola plataforma (iOS o Android, no ambas) y reducir a ~110 horas; (2) ampliar presupuesto a ~12.000 EUR; (3) alargar a 5–6 semanas con 2 personas. ¿Cuál opción prefieres?

*220 h, 12100 EUR, 4-4 semanas*

- **FALLO** (Anadir sube las horas, quitar las baja): baja: None -> 220.0 h
- **FALLO** (Las frases citan los totales de la tabla): 12.000 EUR (total: 12100): (2) ampliar presupuesto a ~12.000 EUR;

**Usuario:** ¿Ahora cabe en las 2 semanas y los 3.000 euros?

**Estimador:** No. Con la estimación actual (220 h, 12.100 EUR), no cabe en 2 semanas ni en 3.000 EUR. Para que quepa en 2 semanas necesitarías 140 horas (7.700 EUR con 2 personas) o 105 horas (5.775 EUR con 3 personas); en 3.000 EUR cabe máximo una versión simplificada en una sola plataforma (~55 horas). ¿Cambias el plazo, el presupuesto o el alcance (p.ej., solo iOS)?.

*220 h, 12100 EUR, 4-4 semanas*


**Usuario:** Añade los grupos.

**Estimador:** Se añaden 40 horas para grupos en backend, iOS y Android. La estimación sube a 260 horas (14.300 €, a 55 EUR/hora) en 4-5 semanas con 3 personas. Sigue sin caber en 2 semanas ni 3.000 EUR: necesitarías reducir a una plataforma o ampliar presupuesto/plazo.

*260 h, 14300 EUR, 4-5 semanas*

- App iOS: autenticación, perfiles, listado de chats y mensajes: 56 -> 70 h
- App Android: autenticación, perfiles, listado de chats y mensajes: 56 -> 70 h
- Backend: endpoints de perfiles y mensajería: 48 -> 60 h

## 10. Precios sin conexión

**Usuario:** Una app que funcione siempre sin conexión a internet y que muestre los precios de la lonja en directo.

**Estimador:** La estimación es 154 horas por 8.470 €. El reto principal es la arquitectura offline-first y la sincronización confiable de precios en tiempo real cuando hay conexión. Se necesita 3 semanas con 2 personas. Si la API de la lonja no está disponible o es compleja de integrar, podría crecer un 15–20 %.

*154 h, 8470 EUR, 3-3 semanas*


**Usuario:** ¿Es posible tener los precios en directo sin conexión?

**Estimador:** No, es una contradicción: 'en directo' implica que los precios se actualizan en el momento desde la fuente (la lonja), lo que requiere conexión a internet. Sin conexión, solo puedes mostrar precios en caché (la última sincronización). La estimación actual asume que sincronizas precios cuando hay conexión y los muestras offline; si necesitas que se actualicen en tiempo real, tendrías que estar conectado. ¿Prefieres cambiar a 'precios más recientes disponibles' o 'precios en directo solo cuando hay conexión'?

*154 h, 8470 EUR, 3-3 semanas*


**Usuario:** Entonces basta con ver los precios del día anterior, descargados cuando haya conexión.

**Estimador:** Con precios del día anterior, la estimación baja a 128 horas por 7.040 € en 2-3 semanas. El trabajo se simplifica mucho: solo necesitas una descarga programada diaria y reconciliación básica offline. Es una solución mucho más robusta y manejable.

*128 h, 7040 EUR, 2-3 semanas*

- Integración con API de precios de lonja y mecanismo de actualización en background: 32 -> 20 h
- Gestión de conflictos de datos y reconciliación tras reconexión: 16 -> 8 h
- Pruebas en dispositivo real (simulación offline) y ajustes de rendimiento: 18 -> 12 h

**Usuario:** Añade alertas cuando un producto baje de un precio que elija el usuario.

**Estimador:** Las alertas de precio añaden 24 horas: +8 h en UI (configuración y listado de alertas) y +16 h de lógica nueva (evaluación de umbrales, almacenamiento de reglas y notificaciones). Total ahora 152 horas por 8.360 € en 3 semanas.

*152 h, 8360 EUR, 3-3 semanas*

- Lógica de alertas: evaluación de umbrales al descargar precios, almacenamiento de reglas en BD local y notificaciones locales: 0 -> 16 h
- UI: pantalla principal de precios, históricos y estado de sincronización: 30 -> 38 h

**Usuario:** ¿Qué tiempo hará mañana?

**Estimador:** Esa pregunta está fuera del alcance del proyecto de app de precios de lonja. Si quieres añadir un módulo de meteorología o integrar datos de clima, puedo reestimar, pero no es parte de lo que hemos acordado hasta ahora.

*152 h, 8360 EUR, 3-3 semanas*

