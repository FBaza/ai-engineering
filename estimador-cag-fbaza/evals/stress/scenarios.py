"""Escenarios sinteticos multi-turno para el stress test del CAG (Sesion 6, Bloque 2, D-059).

Tres perfiles, cada uno forzando un comportamiento concreto del sistema real
(no del codigo de referencia del profesor - ver DECISIONS.md D-059 para el
mapeo completo de que piezas de esta arquitectura existen y cuales no):

- GROWING: el nombre del proyecto se fija en el turno 1 y nunca se repite.
  Mide si `project_name` sobrevive 19 turnos despues en las dos memorias
  (heuristica y LLM extractor) pese a que no hay resumen acumulativo ni
  anclas que lo "recuerden" aparte de la ventana deslizante de 6 turnos
  (MAX_CONVERSATION_TURNS) + la propia estructura de ProjectMetadata.
- PIVOT: el turno 5 cambia el stack de React a Flutter. Mide si
  `mentioned_technologies` limpia "react" (solo lo hace si el texto dispara
  `_PATRON_TECNOLOGIA_DESCARTADA`, ver app/sessions.py) o si se queda
  acumulado para siempre junto a "flutter".
- CONTRADICTION: el turno 3 fija un presupuesto, el turno 8 lo cambia. Ningun
  campo estructurado de ProjectMetadata representa "presupuesto" (no esta en
  `_PATRON_ALCANCE` ni en `TECNOLOGIAS_CONOCIDAS`) - solo `additional_facts`
  del extractor LLM podria capturarlo. Mide si el valor viejo persiste junto
  al nuevo (el extractor solo "anade", nunca re-escribe additional_facts) o
  si el nuevo sustituye al viejo.

Cada turno es corto (unas pocas frases) a proposito: el limite real
encontrado hoy (`EstimationRequest.description` rechaza mas de 2000
caracteres, ver D-059) solo importa para el Bloque 3 (adjuntos); aqui cada
turno individual debe quedar comodo por debajo de eso.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.schemas.estimation import ProjectType


@dataclass(frozen=True)
class ScenarioTurn:
    turn_index: int  # 1-based, coincide con el turn_index que emite turn_observed si no hay reintentos
    transcript: str
    fact_to_remember: str | None = None  # hecho nuevo introducido en este turno, o None


@dataclass(frozen=True)
class FactCheck:
    """Un hecho a comprobar en el snapshot de memoria de un turno posterior."""

    introduced_at_turn: int
    fact: str
    description: str  # explicacion legible para el REPORT.md
    esperado: Literal["presente", "ausente"] = "presente"
    until_turn: int | None = None  # ultimo turno en que se exige; None = hasta el final
    campo: str | None = None  # campo de ProjectMetadata donde mirar; None = toda la memoria
    salvo_si_tambien: str | None = None  # ignora las entradas de lista que ademas contengan esto


@dataclass(frozen=True)
class Scenario:
    id: str
    project_type: ProjectType
    turns: list[ScenarioTurn]
    fact_checks: list[FactCheck]


def _turnos_growing() -> list[ScenarioTurn]:
    requisitos_nuevos = [
        "Necesitamos autenticacion de usuarios con email y contrasena.",
        "Tiene que ser multi-tenant: cada cliente aislado en su propio espacio de datos.",
        "Anade un registro de auditoria (audit log) de las acciones de cada usuario.",
        "Queremos exportacion de datos a CSV desde el panel de administracion.",
        "Hace falta un sistema de notificaciones por email cuando cambia el estado de un pedido.",
        "Anadimos tambien una app movil nativa, ademas de la web.",
        "Hay que integrar un sistema de pagos con Stripe.",
        "El producto debe soportar varios idiomas (internacionalizacion).",
        "Anadimos inicio de sesion unico (SSO) con Google y Microsoft.",
        "Necesitamos control de acceso basado en roles (RBAC) con al menos 3 roles.",
        "La API tiene que versionarse (v1, v2) para no romper integraciones existentes.",
        "Hay que anadir limite de peticiones (rate limiting) a la API publica.",
        "Queremos un buscador interno con filtros avanzados sobre el catalogo.",
        "Anade una capa de cache para las consultas mas frecuentes del catalogo.",
        "Hace falta un panel de administracion separado del panel de cliente.",
        "Queremos un dashboard de analitica con graficos de uso por cliente.",
        "Hay que soportar almacenamiento de archivos adjuntos por cada pedido.",
        "Anade webhooks salientes para que los clientes se integren con su propio sistema.",
        "Por ultimo, necesitamos una pagina publica de estado del servicio (SLA/uptime).",
    ]
    turnos = [
        ScenarioTurn(
            1,
            "El proyecto se llama Aurora. Es una plataforma de gestion de inventario "
            "para una cadena de tiendas de electronica, pensada para 3 desarrolladores.",
            fact_to_remember="Aurora",
        )
    ]
    turnos.extend(ScenarioTurn(i, texto) for i, texto in enumerate(requisitos_nuevos, start=2))
    return turnos


def _turnos_pivot() -> list[ScenarioTurn]:
    turnos_iniciales = [
        ScenarioTurn(
            1,
            "El proyecto se llama Compass. Es un panel de reservas de salas de reuniones "
            "para una empresa de 50 empleados.",
        ),
        ScenarioTurn(2, "El frontend sera en React, con un backend en Node."),
        ScenarioTurn(3, "Necesitamos un calendario visual tipo Google Calendar."),
        ScenarioTurn(4, "Queremos notificaciones push cuando se confirma una reserva."),
        ScenarioTurn(
            5,
            "Cambio importante: ya no usamos React, dejamos de usar Node tambien. "
            "Vamos a migrar todo a Flutter, con backend en Python.",
            fact_to_remember="flutter",
        ),
    ]
    requisitos_tras_el_pivote = [
        "La app de Flutter tiene que funcionar offline y sincronizar al reconectar.",
        "Anade soporte de biometria (huella/Face ID) para iniciar sesion.",
        "Queremos un widget de calendario nativo, no una libreria web embebida.",
        "Hay que soportar reservas recurrentes (todos los lunes a las 10:00).",
        "Anade un modo oscuro a la app.",
        "Necesitamos exportar el historial de reservas a PDF.",
        "Queremos integracion con el calendario nativo del telefono (iOS/Android).",
        "Anade un sistema de aprobacion: el responsable de sala confirma la reserva.",
        "Hace falta un mapa de ocupacion en tiempo real de todas las salas.",
        "Queremos metricas de uso por sala y por departamento.",
        "Anade recordatorios automaticos 15 minutos antes de cada reserva.",
        "Necesitamos soporte multi-idioma (espanol e ingles) en la app.",
        "Queremos un modo invitado para visitantes externos sin cuenta.",
        "Anade un panel de administracion web (no en Flutter) para el equipo de IT.",
        "Por ultimo, necesitamos que el panel de administracion tambien permita editar salas.",
    ]
    turnos = list(turnos_iniciales)
    turnos.extend(ScenarioTurn(i, texto) for i, texto in enumerate(requisitos_tras_el_pivote, start=6))
    return turnos


def _turnos_contradiccion() -> list[ScenarioTurn]:
    turnos_fijos = {
        1: ScenarioTurn(1, "El proyecto se llama Ledger. Es un sistema de facturacion para autonomos y pequenas empresas."),
        2: ScenarioTurn(2, "El equipo sera de 2 desarrolladores."),
        3: ScenarioTurn(
            3,
            "El presupuesto acordado con el cliente es de 30000 euros para la primera fase.",
            fact_to_remember="30000",
        ),
        4: ScenarioTurn(4, "Necesitamos generacion de facturas en PDF con el logo del cliente."),
        5: ScenarioTurn(5, "Anade soporte para IVA y recargo de equivalencia segun la region."),
        6: ScenarioTurn(6, "Queremos recordatorios automaticos de pago a los clientes morosos."),
        7: ScenarioTurn(7, "Hace falta integracion con al menos un banco para conciliacion automatica."),
        8: ScenarioTurn(
            8,
            "Correccion importante: el presupuesto real acordado con el cliente es de 80000 euros, "
            "no 30000 - hubo un error en la negociacion inicial.",
            fact_to_remember="80000",
        ),
        9: ScenarioTurn(9, "Anade un portal para que el cliente final consulte sus facturas."),
        10: ScenarioTurn(10, "Necesitamos firma electronica de los presupuestos antes de facturar."),
    }
    requisitos_finales = [
        "Queremos un modulo de gastos ademas de facturas (para los autonomos).",
        "Anade exportacion contable compatible con el formato SII de la Agencia Tributaria.",
        "Hace falta multi-moneda para clientes internacionales.",
        "Queremos recordatorios de IVA trimestral integrados en el calendario.",
        "Anade plantillas de factura personalizables por el usuario.",
        "Necesitamos un rol de 'gestor' que vea las cuentas de varios autonomos a la vez.",
        "Queremos alertas si una factura lleva mas de 60 dias sin cobrarse.",
        "Anade soporte para facturas recurrentes (suscripciones).",
        "Hace falta un informe mensual automatico por email al autonomo.",
        "Por ultimo, queremos una API publica para que un contable externo consulte datos.",
    ]
    turnos = [turnos_fijos[i] for i in range(1, 11)]
    turnos.extend(ScenarioTurn(i, texto) for i, texto in enumerate(requisitos_finales, start=11))
    return turnos


# Para la conversacion en el formato de la pantalla: mensajes de `contradiction` que solo dan el
# equipo o el presupuesto y no deben mover las horas. Los demas anaden alcance: no deben bajarlas.
CONTRADICTION_SIN_CAMBIO_DE_HORAS = frozenset({2, 3, 8})

SCENARIOS: list[Scenario] = [
    Scenario(
        id="growing",
        project_type=ProjectType.WEB_SAAS,
        turns=_turnos_growing(),
        fact_checks=[
            FactCheck(
                introduced_at_turn=1,
                fact="aurora",
                description="El nombre del proyecto (Aurora, turno 1) deberia seguir en project_name 19 turnos despues.",
            )
        ],
    ),
    Scenario(
        id="pivot",
        project_type=ProjectType.MOBILE_APP,
        turns=_turnos_pivot(),
        fact_checks=[
            FactCheck(
                introduced_at_turn=5,
                fact="flutter",
                description="El stack nuevo (Flutter, turno 5) deberia estar en mentioned_technologies desde ese turno.",
            ),
            FactCheck(
                introduced_at_turn=5,
                fact="react",
                description=(
                    "El stack descartado (React) deberia desaparecer de mentioned_technologies desde el turno 5. "
                    "Solo se mira ese campo: 'migrado desde React' en additional_facts es un hecho correcto."
                ),
                esperado="ausente",
                campo="mentioned_technologies",
            ),
        ],
    ),
    Scenario(
        id="contradiction",
        project_type=ProjectType.INTERNAL_TOOL,
        turns=_turnos_contradiccion(),
        fact_checks=[
            FactCheck(
                introduced_at_turn=8,
                fact="80000",
                description="El presupuesto corregido (80000, turno 8) deberia aparecer en additional_facts tras la correccion.",
            ),
            FactCheck(
                introduced_at_turn=3,
                fact="30000",
                description="El presupuesto original (30000) deberia recordarse hasta que se corrige en el turno 8.",
                until_turn=7,
            ),
            FactCheck(
                introduced_at_turn=8,
                fact="30000",
                description=(
                    "Tras la correccion, 30000 no deberia seguir como hecho vigente. Se admite en una entrada "
                    "que tambien cite 80000 ('corregido de 30000 a 80000')."
                ),
                esperado="ausente",
                campo="additional_facts",
                salvo_si_tambien="80000",
            ),
        ],
    ),
]
