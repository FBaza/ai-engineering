"""Estado conversacional de la Sesion 5: historial con ventana deslizante + memoria del proyecto.

QUE PROBLEMA RESUELVE
Hasta la Sesion 4, el `estimator` trataba cada peticion como aislada: una
descripcion entra, una estimacion sale, sin memoria entre llamadas. Esto se
rompe en cuanto el usuario quiere refinar una estimacion en varios turnos
("ahora anade autenticacion", "el equipo es de 3 personas, no 2")  sin tener
que repetir todo el contexto desde cero cada vez.

La leccion de esta sesion (`material-lidr/plataforma/sesion-05/02-memoria...`)
distingue dos estructuras que hay que mantener SEPARADAS:

- `ConversationHistory`: el array bruto de mensajes (user/assistant), con
  ventana deslizante (los turnos mas antiguos se descartan cuando se supera
  `MAX_CONVERSATION_TURNS`).
- `ProjectMetadata`: los hechos destilados del proyecto en curso (nombre,
  equipo, tecnologias, alcance). Sobrevive al truncado del historial porque
  es una estructura aparte, no un resumen del array de mensajes.

Ambas viven en `Session`, indexada por `session_id` en un diccionario en
memoria del proceso (sin BBDD ni Redis): es deliberadamente simple, no
sobrevive a un reinicio del servicio, y es la eleccion razonable para esta
fase del programa (ver la leccion: la persistencia real pertenece al modulo
de despliegue y produccion, no a esta sesion de arquitectura CAG).
"""

import re
from datetime import datetime
from uuid import uuid4

from pydantic import BaseModel, Field

from app.config import get_settings

# Vocabulario cerrado para la heuristica de `actualizar_metadata()` (ver
# docstring de esa funcion). Lista corta a proposito: es mas facil de
# mantener y de testear que una lista exhaustiva, y cubre las tecnologias
# que de verdad aparecen en las transcripciones de este curso.
TECNOLOGIAS_CONOCIDAS = {
    "python", "fastapi", "django", "flask",
    "javascript", "typescript", "react", "vue", "angular", "node",
    "ruby", "rails",
    "postgresql", "mysql", "redis", "mongodb",
    "docker", "kubernetes",
    "aws", "gcp", "azure",
}


class Message(BaseModel):
    """Un turno individual del historial bruto."""

    role: str  # "user" | "assistant"
    content: str


class ProjectMetadata(BaseModel):
    """Hechos destilados sobre el proyecto en curso, independientes del historial.

    Los cuatro campos que pide el enunciado ("nombre, equipo asumido,
    tecnologias mencionadas, alcance acordado"). Se inyectan en el system
    prompt en cada turno (ver app/prompts/loader.py) y se actualizan tras
    cada respuesta del LLM (ver actualizar_metadata() mas abajo).
    """

    project_name: str | None = None
    assumed_team_size: int | None = None
    mentioned_technologies: list[str] = Field(default_factory=list)
    agreed_scope: str | None = None

    def esta_vacio(self) -> bool:
        return (
            self.project_name is None
            and self.assumed_team_size is None
            and not self.mentioned_technologies
            and self.agreed_scope is None
        )


class ConversationHistory(BaseModel):
    """Historial bruto de mensajes, con ventana deslizante.

    El system prompt NO vive aqui (ver docstring del modulo: se regenera en
    cada turno a partir de ProjectMetadata, en app/services/llm_service.py).
    `to_messages_list()` devuelve solo los turnos user/assistant dentro de
    la ventana actual, listos para anteponerles el system prompt del turno.
    """

    turns: list[Message] = Field(default_factory=list)

    def add_turn(self, user_content: str, assistant_content: str) -> None:
        self.turns.append(Message(role="user", content=user_content))
        self.turns.append(Message(role="assistant", content=assistant_content))
        self._truncar()

    def _truncar(self) -> None:
        max_turnos = get_settings().MAX_CONVERSATION_TURNS
        max_mensajes = max_turnos * 2  # un turno = un par user+assistant
        if len(self.turns) > max_mensajes:
            # Descarta los pares mas antiguos, conservando siempre los mas
            # recientes (la logica de "ultimos N turnos" del enunciado).
            self.turns = self.turns[-max_mensajes:]

    def to_messages_list(self) -> list[dict]:
        return [{"role": turno.role, "content": turno.content} for turno in self.turns]


class Session(BaseModel):
    """Una conversacion en curso: identificador + historial + memoria del proyecto."""

    session_id: str = Field(default_factory=lambda: uuid4().hex)
    history: ConversationHistory = Field(default_factory=ConversationHistory)
    project_metadata: ProjectMetadata = Field(default_factory=ProjectMetadata)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# Diccionario en memoria del proceso (ver docstring del modulo: deliberadamente
# simple, no persiste entre reinicios). Patron "singleton perezoso" igual que
# `_cache` en llm_service.py, pero aqui no hace falta conexion externa.
_sesiones: dict[str, Session] = {}


def crear_sesion() -> Session:
    sesion = Session()
    _sesiones[sesion.session_id] = sesion
    return sesion


def obtener_sesion(session_id: str) -> Session | None:
    return _sesiones.get(session_id)


_PATRON_NOMBRE_PROYECTO = re.compile(
    r"(?:proyecto (?:se llama|es|llamad[oa])|project (?:is )?(?:called|named))\s+['\"]?([\w\sÁÉÍÓÚáéíóúñÑ]+?)['\"]?[\.,;\n]",
    re.IGNORECASE,
)
_PATRON_EQUIPO = re.compile(
    r"(\d+)\s*(?:personas?|developers?|ingenieros?|engineers?)",
    re.IGNORECASE,
)


def actualizar_metadata(metadata: ProjectMetadata, user_turn: str, assistant_turn: str) -> ProjectMetadata:
    """Heuristica simple (regex + vocabulario) para extraer hechos del ultimo turno.

    POR QUE HEURISTICA Y NO LLM EXTRACTOR
    El enunciado (Paso 4) ofrece dos caminos validos: una heuristica simple
    (coste cero, latencia despreciable) o una segunda llamada al LLM que
    devuelva el ProjectMetadata actualizado (mas robusta frente a variaciones
    de lenguaje, pero con coste y latencia extra por turno). Se elige la
    heuristica por el mismo motivo que el Camino B de adjuntos (D-043): el
    plazo de hoy no permite el desarrollo y la verificacion con llamadas
    reales que exigiria calibrar un segundo prompt de extraccion. Queda en
    BACKLOG.md como mejora si el dominio real resulta demasiado variado para
    una heuristica.

    Solo rellena un campo si todavia esta vacio (no pisa un hecho ya
    establecido con una deteccion mas debil de un turno posterior) o anade
    tecnologias nuevas a la lista existente, sin duplicar.
    """
    combinado = f"{user_turn}\n{assistant_turn}".lower()
    actualizaciones: dict = {}

    if metadata.project_name is None:
        coincidencia = _PATRON_NOMBRE_PROYECTO.search(combinado)
        if coincidencia:
            actualizaciones["project_name"] = coincidencia.group(1).strip()

    if metadata.assumed_team_size is None:
        coincidencia = _PATRON_EQUIPO.search(combinado)
        if coincidencia:
            actualizaciones["assumed_team_size"] = int(coincidencia.group(1))

    tecnologias_encontradas = {tecnologia for tecnologia in TECNOLOGIAS_CONOCIDAS if tecnologia in combinado}
    if tecnologias_encontradas:
        fusionadas = sorted(set(metadata.mentioned_technologies) | tecnologias_encontradas)
        actualizaciones["mentioned_technologies"] = fusionadas

    if not actualizaciones:
        return metadata
    return metadata.model_copy(update=actualizaciones)
