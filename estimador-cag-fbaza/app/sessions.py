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
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, PrivateAttr, field_validator

from app.config import get_settings
from app.estimaciones import Version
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

MAX_HECHOS = 25
_MAX_CARACTERES_HECHO = 200


def _tecnologias_en(texto: str) -> set[str]:
    """Palabra completa: 'rediseño' no es Redis, ni 'vuelve' es Vue."""
    return {t for t in TECNOLOGIAS_CONOCIDAS if re.search(rf"(?<!\w){t}(?!\w)", texto)}


def estimar_tokens(texto: str) -> int:
    """Aproximacion por exceso (unos 3 caracteres por token en español), sin depender de un tokenizador."""
    return len(texto) // 3 + 1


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
    discarded_technologies: list[str] = Field(default_factory=list)
    """Descartadas por el usuario: impide que una mencion posterior del asistente las reintroduzca."""

    def esta_vacio(self) -> bool:
        return (
            self.project_name is None
            and self.assumed_team_size is None
            and not self.mentioned_technologies
            and self.agreed_scope is None
            and not self.additional_facts
            and not self.discarded_technologies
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
            "discarded_technologies_count": len(self.discarded_technologies),
        }


class FactCorrection(BaseModel):
    """Cambia o anula un hecho ya guardado. `new_text` va junto al numero a proposito: con
    borrar y anadir por separado, el extractor a veces borraba el dato viejo sin guardar el nuevo."""

    number: int = Field(..., description="Numero del hecho, desde 1")
    new_text: str | None = Field(..., description="El hecho completo ya corregido; null solo si se elimina sin sustituto")


class MemoryUpdate(BaseModel):
    """Cambios de memoria de UN turno, tal como los devuelve el extractor LLM.

    Se piden solo los cambios: pedir la memoria entera hacia crecer la salida
    turno a turno hasta superar el maximo de tokens, y a partir de ahi el JSON
    llegaba cortado y la memoria no volvia a actualizarse (D-064).
    """

    project_name: str | None = None
    assumed_team_size: float | None = None
    development_team_quote: str | None = None
    """Desde v4: donde dice el usuario cuantos van a desarrollarlo. Ver solo_equipo_citado()."""
    agreed_scope: str | None = None
    technologies_added: list[str] = Field(default_factory=list)
    technologies_discarded: list[str] = Field(default_factory=list)
    facts_added: list[str] = Field(default_factory=list)
    facts_corrected: list[FactCorrection] = Field(default_factory=list)

    @field_validator("technologies_added", "technologies_discarded", "facts_added", "facts_corrected", mode="before")
    @classmethod
    def _null_es_lista_vacia(cls, valor: list | None) -> list:
        return [] if valor is None else valor

    def solo_equipo_citado(self, user_turn: str) -> "MemoryUpdate":
        """Descarta un equipo que el usuario no haya dicho: el extractor recogia a veces el que
        proponia el asistente, y con el cambiaban las semanas de la estimacion (D-079)."""
        cita, dicho = (" ".join(t.lower().split()) for t in (self.development_team_quote or "", user_turn))
        return self if cita and cita in dicho else self.model_copy(update={"assumed_team_size": None})

    def aplicar(self, metadata: ProjectMetadata) -> ProjectMetadata:
        descartadas_ahora = {t.lower() for t in self.technologies_discarded}
        anadidas = [t for t in self.technologies_added if t.lower() not in descartadas_ahora]
        vigentes = {t.lower(): t for t in [*metadata.mentioned_technologies, *anadidas] if t.lower() not in descartadas_ahora}
        descartadas = {t.lower(): t for t in [*metadata.discarded_technologies, *self.technologies_discarded] if t.lower() not in vigentes}

        correcciones = {c.number: c.new_text for c in self.facts_corrected}
        hechos = [correcciones.get(i, h) for i, h in enumerate(metadata.additional_facts, start=1)]
        hechos = [h.strip()[:_MAX_CARACTERES_HECHO] for h in [*hechos, *self.facts_added] if h and h.strip()]
        sin_duplicados = list({h.lower(): h for h in hechos}.values())

        return ProjectMetadata(
            project_name=self.project_name or metadata.project_name,
            assumed_team_size=round(self.assumed_team_size) if self.assumed_team_size else metadata.assumed_team_size,
            agreed_scope=self.agreed_scope or metadata.agreed_scope,
            mentioned_technologies=list(vigentes.values()),
            discarded_technologies=list(descartadas.values()),
            additional_facts=sin_duplicados[-MAX_HECHOS:],
        )


class ConversationHistory(BaseModel):
    """Historial bruto de mensajes, con ventana deslizante.

    El system prompt NO vive aqui (ver docstring del modulo: se regenera en
    cada turno a partir de ProjectMetadata, en app/services/llm_service.py).
    `to_messages_list()` devuelve solo los turnos user/assistant dentro de
    la ventana actual, listos para anteponerles el system prompt del turno.
    """

    turns: list[Message] = Field(default_factory=list)
    turnos_descartados: int = 0
    """Turnos que ya no se envian al modelo. La pantalla lo avisa: olvidar en silencio confunde al usuario."""

    def add_turn(self, user_content: str, assistant_content: str) -> None:
        self.turns.append(Message(role="user", content=user_content))
        self.turns.append(Message(role="assistant", content=assistant_content))
        antes = len(self.turns)
        self._truncar()
        self.turnos_descartados += (antes - len(self.turns)) // 2

    def _truncar(self) -> None:
        max_turnos = get_settings().MAX_CONVERSATION_TURNS
        max_mensajes = max_turnos * 2  # un turno = un par user+assistant
        if len(self.turns) > max_mensajes:
            # Descarta los pares mas antiguos, conservando siempre los mas
            # recientes (la logica de "ultimos N turnos" del enunciado).
            self.turns = self.turns[-max_mensajes:]
        # El ultimo turno se conserva siempre, aunque el solo supere el presupuesto:
        # sin el, "cambia lo que acabas de decir" no tendria sentido.
        while len(self.turns) > 2 and self.tokens_estimados() > get_settings().MAX_HISTORY_TOKENS:
            self.turns = self.turns[2:]

    def tokens_estimados(self) -> int:
        return sum(estimar_tokens(turno.content) for turno in self.turns)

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
    metadata_source: MetadataSource = "llm_extractor"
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
    """Turnos completados (evento turn_observed), en cualquier vista. No se resetea con
    la ventana deslizante, a diferencia de `len(history.turns)`."""

    versiones: list[Version] = Field(default_factory=list)
    """Historial de la estimacion (ver app/estimaciones.py). Solo lo usa la respuesta
    estructurada por formato; las vistas por perfil lo reciben como referencia."""

    memoria_llm_al_dia: bool = True
    """False si el extractor fallo en el ultimo turno: la memoria LLM sigue siendo
    valida, pero no recoge ese turno. Se muestra al usuario; antes fallaba en silencio."""

    _turno_en_curso: threading.Lock = PrivateAttr(default_factory=threading.Lock)

    @contextmanager
    def turno_exclusivo(self) -> Iterator[None]:
        """Un turno a la vez por sesion. Rechaza en vez de esperar: un doble clic no debe pagarse dos veces."""
        if not self._turno_en_curso.acquire(blocking=False):
            raise SessionBusyError(self.session_id)
        try:
            yield
        finally:
            self._turno_en_curso.release()

    def editar_memoria(
        self,
        project_name: str,
        assumed_team_size: int | None,
        agreed_scope: str,
        mentioned_technologies: list[str],
        additional_facts: list[str],
    ) -> None:
        """Lo que el usuario corrige a mano en la ficha. Sin llamada al LLM."""
        with self.turno_exclusivo():
            self.project_metadata_llm = ProjectMetadata(
                project_name=project_name.strip() or None,
                assumed_team_size=assumed_team_size or None,
                agreed_scope=agreed_scope.strip() or None,
                mentioned_technologies=[t.strip() for t in mentioned_technologies if t.strip()],
                additional_facts=[h.strip()[:_MAX_CARACTERES_HECHO] for h in additional_facts if h.strip()][:MAX_HECHOS],
                discarded_technologies=self.project_metadata_llm.discarded_technologies,
            )

    def metadata_activa(self) -> ProjectMetadata:
        """La memoria que de verdad alimenta el prompt, segun `metadata_source`."""
        if self.metadata_source == "llm_extractor":
            return self.project_metadata_llm
        return self.project_metadata_heuristica


class SessionBusyError(Exception):
    """La sesion ya esta procesando otro turno."""

    def __init__(self, session_id: str):
        super().__init__(f"La sesion '{session_id}' todavia esta procesando el turno anterior")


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


def _purgar_sesiones_antiguas() -> None:
    limite = datetime.utcnow() - timedelta(hours=get_settings().SESSION_RETENTION_HOURS)
    for session_id in [i for i, s in list(_sesiones.items()) if s.updated_at < limite]:
        _sesiones.pop(session_id, None)


def borrar_sesion(session_id: str) -> bool:
    """Elimina historial y memoria (derecho de supresion). False si no existia."""
    return _sesiones.pop(session_id, None) is not None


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
    _purgar_sesiones_antiguas()
    sesion = Session()
    if heredar_metadata_de is not None:
        sesion.project_metadata_heuristica = heredar_metadata_de.project_metadata_heuristica.model_copy()
        sesion.project_metadata_llm = heredar_metadata_de.project_metadata_llm.model_copy()
        sesion.versiones = list(heredar_metadata_de.versiones)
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
    r"(\d+)\s*(?:personas?|desarrollador(?:es|as?)?|programador(?:es|as?)?|developers?|ingenier[oa]s?|engineers?)\b",
    re.IGNORECASE,
)
# Mas estricto que el anterior: para CORREGIR un equipo ya fijado, el usuario tiene
# que hablar del equipo ("50 personas usaran la app" no lo es).
_PATRON_EQUIPO_EXPLICITO = re.compile(r"\b(?:equipo|team)\b[^.\n]{0,40}?" + _PATRON_EQUIPO.pattern, re.IGNORECASE)
_PATRON_ALCANCE = re.compile(
    r"\b(?:alcance (?:acordado|es|acotado a)|scope (?:is|agreed))\b\s*:?\s*([^\.\n]{10,200})[\.\n]",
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

    PRIORIDAD DEL USUARIO (D-065): se escanean los dos turnos, pero lo que dice
    el usuario prevalece y puede corregir un valor ya fijado; lo que dice el
    asistente solo rellena huecos. Antes, "equipo de 2" perdia frente al "3"
    que el asistente habia propuesto en un turno anterior. Una tecnologia
    descartada por el usuario solo vuelve si la menciona el propio usuario.
    """
    usuario, asistente = user_turn.lower() + "\n", assistant_turn.lower() + "\n"
    actualizaciones: dict = {}

    nombre = _PATRON_NOMBRE_PROYECTO.search(usuario)
    if nombre is None and metadata.project_name is None:
        nombre = _PATRON_NOMBRE_PROYECTO.search(asistente)
    if nombre:
        actualizaciones["project_name"] = nombre.group(1).strip()

    equipo = _PATRON_EQUIPO_EXPLICITO.search(usuario)
    if equipo is None and metadata.assumed_team_size is None:
        equipo = _PATRON_EQUIPO.search(usuario) or _PATRON_EQUIPO.search(asistente)
    if equipo:
        actualizaciones["assumed_team_size"] = int(equipo.group(1))

    alcance = _PATRON_ALCANCE.search(usuario)
    if alcance is None and metadata.agreed_scope is None:
        alcance = _PATRON_ALCANCE.search(asistente)
    if alcance:
        actualizaciones["agreed_scope"] = alcance.group(1).strip()

    descartadas_ahora: set[str] = set()
    for coincidencia in _PATRON_TECNOLOGIA_DESCARTADA.finditer(usuario):
        descartadas_ahora |= _tecnologias_en(coincidencia.group(1))
    del_usuario = _tecnologias_en(usuario) - descartadas_ahora
    descartadas = (set(metadata.discarded_technologies) | descartadas_ahora) - del_usuario
    vigentes = (set(metadata.mentioned_technologies) | del_usuario | _tecnologias_en(asistente)) - descartadas
    if vigentes != set(metadata.mentioned_technologies):
        actualizaciones["mentioned_technologies"] = sorted(vigentes)
    if descartadas != set(metadata.discarded_technologies):
        actualizaciones["discarded_technologies"] = sorted(descartadas)

    if not actualizaciones:
        return metadata
    return metadata.model_copy(update=actualizaciones)
