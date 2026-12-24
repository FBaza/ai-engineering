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
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas.tier import Tier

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
    tecnologias mencionadas, alcance acordado"), mas `additional_facts`:
    hechos relevantes que no encajan en ninguno de los cuatro campos
    anteriores. La heuristica (actualizar_metadata_heuristica(), mas abajo)
    NUNCA rellena `additional_facts` - por diseno, no por descuido: una
    heuristica de regex/vocabulario solo puede detectar lo que ya sabe
    buscar, nunca una categoria de hecho que no se le ha programado. Solo
    el extractor LLM (actualizar_metadata_llm_extractor(), en
    app/services/llm_service.py, porque necesita llamar al LLM) puede
    poblarlo, al entender el lenguaje en vez de emparejar patrones fijos.

    Se inyectan en el system prompt en cada turno (ver app/prompts/loader.py)
    y se actualizan tras cada respuesta del LLM.
    """

    project_name: str | None = None
    assumed_team_size: int | None = None
    mentioned_technologies: list[str] = Field(default_factory=list)
    agreed_scope: str | None = None
    additional_facts: list[str] = Field(default_factory=list)

    def esta_vacio(self) -> bool:
        return (
            self.project_name is None
            and self.assumed_team_size is None
            and not self.mentioned_technologies
            and self.agreed_scope is None
            and not self.additional_facts
        )

    def resumen_sin_pii(self) -> dict:
        """Resumen apto para logs: solo booleanos/conteos, nunca el valor real.

        Gap de seguridad (auditoria de codigo, 2026-12-24): loguear este
        modelo entero (`model_dump()`) expone en texto plano nombre de
        cliente, tamano de equipo, tecnologias y `additional_facts` (que
        puede incluir presupuesto o condiciones contractuales). Este resumen
        basta para depurar si una actualizacion de memoria tuvo efecto (hay
        dato nuevo, crecio una lista) sin exponer CUAL es el dato.
        """
        return {
            "project_name_set": self.project_name is not None,
            "assumed_team_size_set": self.assumed_team_size is not None,
            "mentioned_technologies_count": len(self.mentioned_technologies),
            "agreed_scope_set": self.agreed_scope is not None,
            "additional_facts_count": len(self.additional_facts),
        }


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


MetadataSource = Literal["heuristica", "llm_extractor"]


class Session(BaseModel):
    """Una conversacion en curso: identificador + historial + dos memorias del proyecto en paralelo.

    DOS MEMORIAS, NO UNA
    Se mantienen SIEMPRE las dos (`project_metadata_heuristica` y
    `project_metadata_llm`), actualizadas en cada turno sin importar cual
    este activa - ver generate_session_estimation() en llm_service.py. Esto
    es deliberado: si solo se actualizara la memoria "apagada" cuando el
    usuario la activa, esa memoria aparecería vacía al activarla a mitad de
    conversacion, ignorando lo ya acumulado por la otra via. Mantener las
    dos vivas desde el principio permite cambiar `metadata_source` en
    cualquier turno sin perder continuidad.

    `metadata_source` decide cual de las dos memorias se inyecta de verdad
    en el `<project_metadata>` que ve el LLM al generar la estimacion (ver
    metadata_activa()); la otra sigue calculandose, solo que no influye en
    la conversacion - es la memoria "sombra", puramente informativa/comparativa.
    """

    session_id: str = Field(default_factory=lambda: uuid4().hex)
    history: ConversationHistory = Field(default_factory=ConversationHistory)
    project_metadata_heuristica: ProjectMetadata = Field(default_factory=ProjectMetadata)
    project_metadata_llm: ProjectMetadata = Field(default_factory=ProjectMetadata)
    metadata_source: MetadataSource = "heuristica"
    tier: Tier = Tier.DEVELOPER
    """Patron 'tier' (Sesion 5, L3, D-047): que perfil de salida estructurada
    usa generate_tiered_estimation() (ver app/services/llm_service.py). Vive
    en la sesion, no en cada peticion del cliente, para evitar el Anti-patron
    1 de la leccion ('el tier vive en el frontend y cualquiera puede pedir
    tier=executive'). Sigue sin ser una fuente de confianza real porque este
    proyecto no tiene autenticacion ni backend de negocio propio - limitacion
    conocida y documentada (D-047), no el patron completo de la leccion."""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    archivada: bool = False
    """Politica 2 ("TTL por sesion"): True si obtener_sesion() detecto que
    llevaba mas de SESSION_TTL_HOURS sin actividad. Una sesion archivada NO
    se borra (se conserva intacta para auditoria, mismo criterio que la
    Politica 3) pero generate_session_estimation() se niega a seguir
    conversando en ella - ver SessionExpiredError mas abajo."""
    total_turns: int = 0
    """Contador de turnos de PETICION UNICA conversacional (Sesion 6, evento
    turn_observed), 1-based, que NO se resetea con la ventana deslizante -
    a diferencia de `len(history.turns)`, que si se trunca. Solo lo
    incrementa generate_session_estimation() (no generate_tiered_estimation()):
    el stress test de la Sesion 6 solo ejercita /estimate, no /estimate-tiered."""

    def metadata_activa(self) -> ProjectMetadata:
        """La memoria que de verdad alimenta el prompt, segun `metadata_source`."""
        if self.metadata_source == "llm_extractor":
            return self.project_metadata_llm
        return self.project_metadata_heuristica


class SessionExpiredError(Exception):
    """La sesion lleva mas de SESSION_TTL_HOURS sin actividad (Politica 2 de "cuando olvidar").

    Quien la capture (el router o streamlit_app.py) debe ofrecer al usuario
    las dos opciones que describe la leccion: crear una sesion nueva vacia
    (`crear_sesion()`) o crear una nueva heredando la memoria de esta
    (`crear_sesion(heredar_metadata_de=sesion_vieja)`). Nunca se reanuda la
    conversacion archivada en silencio.
    """

    def __init__(self, session_id: str):
        self.session_id = session_id
        super().__init__(f"La sesion '{session_id}' esta archivada por inactividad (> {get_settings().SESSION_TTL_HOURS}h)")


# Diccionario en memoria del proceso (ver docstring del modulo: deliberadamente
# simple, no persiste entre reinicios). Patron "singleton perezoso" igual que
# `_cache` en llm_service.py, pero aqui no hace falta conexion externa.
_sesiones: dict[str, Session] = {}


def crear_sesion(heredar_metadata_de: Session | None = None, tier: Tier | None = None) -> Session:
    """Crea una sesion nueva, vacia de historial.

    `heredar_metadata_de` (Politica 2, reanudacion tras archivado; tambien
    util en general): si se aporta una sesion, la nueva arranca con una
    COPIA de sus dos memorias (heuristica y LLM), la misma `metadata_source`
    y el mismo `tier` - pero el historial de turnos SIEMPRE empieza vacio:
    "sesion nueva" es precisamente no arrastrar el array de mensajes, solo
    los hechos ya destilados.

    `tier` (opcional): fuerza el tier de la sesion nueva, por encima de lo
    heredado si se pasan ambos.
    """
    sesion = Session()
    if heredar_metadata_de is not None:
        sesion.project_metadata_heuristica = heredar_metadata_de.project_metadata_heuristica.model_copy()
        sesion.project_metadata_llm = heredar_metadata_de.project_metadata_llm.model_copy()
        sesion.metadata_source = heredar_metadata_de.metadata_source
        sesion.tier = heredar_metadata_de.tier
    if tier is not None:
        sesion.tier = tier
    _sesiones[sesion.session_id] = sesion
    return sesion


def obtener_sesion(session_id: str) -> Session | None:
    """Recupera una sesion por id, marcandola `archivada` si supera el TTL (Politica 2).

    La comprobacion es PEREZOSA (al acceder), no una tarea en segundo plano:
    no hay scheduler en este servicio. La sesion expirada no se borra ni se
    oculta aqui - se sigue devolviendo, para que quien llama pueda leer sus
    datos (p. ej. para ofrecer heredar memoria), pero con `archivada=True`
    para que generate_session_estimation() se niegue a continuar la
    conversacion en ella.
    """
    sesion = _sesiones.get(session_id)
    if sesion is not None and not sesion.archivada and sesion_expirada(sesion):
        sesion.archivada = True
    return sesion


def sesion_expirada(sesion: Session) -> bool:
    limite = timedelta(hours=get_settings().SESSION_TTL_HOURS)
    return datetime.utcnow() - sesion.updated_at > limite


_PATRON_NOMBRE_PROYECTO = re.compile(
    r"(?:proyecto (?:se llama|es|llamad[oa])|project (?:is )?(?:called|named))\s+['\"]?([\w\sÁÉÍÓÚáéíóúñÑ]+?)['\"]?[\.,;\n]",
    re.IGNORECASE,
)
_PATRON_EQUIPO = re.compile(
    r"(\d+)\s*(?:personas?|developers?|ingenieros?|engineers?)",
    re.IGNORECASE,
)
_PATRON_ALCANCE = re.compile(
    r"(?:alcance (?:acordado|es|acotado a)|scope (?:is|agreed))\s*:?\s*([^\.\n]{10,200})[\.\n]",
    re.IGNORECASE,
)
# Politica 1 ("revision explicita", ver la leccion de memoria): fragmento de
# texto donde el usuario descarta una tecnologia ya mencionada. Se extrae el
# fragmento y LUEGO se comprueba que contenga una de TECNOLOGIAS_CONOCIDAS,
# en vez de capturar el nombre directamente con la regex - mas robusto ante
# variaciones ("Rails", "rails", con mas palabras alrededor...).
_PATRON_TECNOLOGIA_DESCARTADA = re.compile(
    r"(?:ya no (?:usamos|usaremos|vamos a usar)|dejamos de usar|descartamos|abandonamos|no (?:usaremos|vamos a usar))"
    r"\s+([a-z0-9\s\.\-]+?)(?:[,;\n]|$| por | en favor de )",
    re.IGNORECASE,
)


def actualizar_metadata_heuristica(metadata: ProjectMetadata, user_turn: str, assistant_turn: str) -> ProjectMetadata:
    """Heuristica simple (regex + vocabulario) para extraer hechos del ultimo turno.

    POR QUE HEURISTICA Y NO (SOLO) LLM EXTRACTOR
    El enunciado (Paso 4) ofrece dos caminos validos: esta heuristica (coste
    cero, latencia despreciable) o una segunda llamada al LLM (mas robusta,
    con coste y latencia extra). Se mantienen AMBAS a la vez (ver Session
    mas arriba) para poder compararlas en paralelo - no es una u otra.

    USUARIO + ASISTENTE, LITERAL DE LA LECCION (D-052, revierte D-050)
    D-050 habia restringido esta funcion a escanear solo `user_turn`, tras
    ver en vivo que escanear tambien la respuesta del asistente capturaba
    como "hecho" asunciones que el propio LLM se inventaba para completar
    una estimacion (p. ej. "hosting en VPS") sin que el usuario las hubiera
    dicho nunca. Al leer la leccion 2 de la Sesion 5 ("Memoria conversacional
    vs historial") se confirmo que el enunciado pide explicitamente lo
    contrario: tanto la heuristica como el extractor LLM deben escanear "el
    usuario o el modelo" (texto literal de la leccion), y la funcion de
    ejemplo del LLM extractor recibe `user_turn` y `assistant_turn` como
    parametros separados. A peticion expresa del usuario (20/12), se revierte
    a la version literal del enunciado, asumiendo de nuevo el riesgo de falso
    positivo ya conocido (ver D-052 en DECISIONS.md para el razonamiento
    completo).

    LIMITACION ESTRUCTURAL (a proposito, no un bug): esta funcion NUNCA
    rellena `additional_facts`, ni reconoce mas tecnologias que las de
    `TECNOLOGIAS_CONOCIDAS`, ni mas formulaciones de nombre/equipo/alcance
    que las que cubren sus regex. Una heuristica solo encuentra lo que ya
    sabe buscar - es la limitacion que motiva comparar contra el extractor
    LLM (actualizar_metadata_llm_extractor(), en app/services/llm_service.py).

    POLITICA 1 ("revision explicita", ver la leccion): `project_name`,
    `assumed_team_size` y `agreed_scope` solo se rellenan si todavia estan
    vacios - esta heuristica NO puede corregir un valor ya fijado en un
    turno anterior (limitacion conocida, ver README.md). `mentioned_technologies`
    si soporta revision, pero solo para el caso concreto de "tecnologia
    descartada explicitamente" (`_PATRON_TECNOLOGIA_DESCARTADA`): el resto
    de tecnologias detectadas se ACUMULAN, nunca se quitan solas.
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

    if metadata.agreed_scope is None:
        coincidencia = _PATRON_ALCANCE.search(combinado)
        if coincidencia:
            actualizaciones["agreed_scope"] = coincidencia.group(1).strip()

    tecnologias_encontradas = {tecnologia for tecnologia in TECNOLOGIAS_CONOCIDAS if tecnologia in combinado}

    tecnologias_descartadas: set[str] = set()
    for coincidencia in _PATRON_TECNOLOGIA_DESCARTADA.finditer(combinado):
        fragmento = coincidencia.group(1)
        tecnologias_descartadas |= {tecnologia for tecnologia in TECNOLOGIAS_CONOCIDAS if tecnologia in fragmento}

    if tecnologias_encontradas or tecnologias_descartadas:
        # El orden importa: primero se anaden las detectadas en todo el
        # turno (incluye el propio nombre de la que se esta descartando, ya
        # que aparece literalmente en el texto), y LUEGO se quitan las
        # descartadas - asi "ya no usamos Rails, ahora Node" no deja "rails"
        # colgado por haberlo visto en el fragmento de rechazo.
        fusionadas = (set(metadata.mentioned_technologies) | tecnologias_encontradas) - tecnologias_descartadas
        actualizaciones["mentioned_technologies"] = sorted(fusionadas)

    if not actualizaciones:
        return metadata
    return metadata.model_copy(update=actualizaciones)
