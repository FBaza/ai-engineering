"""La estimacion vigente de una conversacion: versiones, cambios y diferencias.

El modelo no reescribe la estimacion en cada turno: propone CAMBIOS sobre tareas
numeradas y este modulo los aplica. Lo que no se menciona no puede moverse, y
las diferencias entre versiones se restan aqui. Antes, cada turno era una
estimacion nueva: un presupuesto mayor sumo 100 horas a las mismas tareas y, al
preguntar por que, el modelo se invento el motivo (D-069).
"""

import math

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.estimation import OutputFormat
from app.totales import DE_LA_ESTIMACION, DEL_CAMBIO, comprobar_marcadores

TARIFA_POR_DEFECTO_EUR = 55.0  # la de los ejemplos del prompt
_MAX_VERSIONES_EN_PROMPT = 6

# Duracion: la calcula el codigo para que siempre encaje con las horas y el equipo (D-075).
# Los prompts v4 reciben estos mismos valores.
REGLA_DURACION = {"horas_semana": 35, "margen_pct": 10, "personas_por_defecto": 2}


def semanas(horas: float, personas: int) -> tuple[int, int]:
    minimo = horas / (personas * REGLA_DURACION["horas_semana"])
    maximo = minimo * (1 + REGLA_DURACION["margen_pct"] / 100)
    # El redondeo previo evita que 11.000000000000002 se convierta en 12.
    return math.ceil(round(minimo, 6)), math.ceil(round(maximo, 6))


class Extra(BaseModel):
    """Algo recomendable que el usuario no ha pedido. Nunca suma en el total."""

    name: str
    hours: float = Field(..., ge=0)


class Tarea(BaseModel):
    id: int
    name: str
    hours: float
    cost_eur: float
    confidence_pct: float | None = None


class Cambio(BaseModel):
    name: str
    before: float
    after: float
    reason: str = ""

    @property
    def delta(self) -> float:
        return round(self.after - self.before, 1)


class Version(BaseModel):
    number: int
    message: str
    tasks: list[Tarea]
    team_size: int | None = None  # None: el usuario no lo ha dicho
    assumptions: list[str]
    optional_extras: list[Extra] = Field(default_factory=list)
    text: str | None = None
    reasons: dict[int, str] = Field(default_factory=dict)
    last_id: int = 0  # el mayor numero usado nunca: el de una tarea quitada no se reutiliza

    @property
    def total_hours(self) -> float:
        return round(sum(t.hours for t in self.tasks), 1)

    @property
    def total_cost_eur(self) -> float:
        return round(sum(t.cost_eur for t in self.tasks), 2)

    @property
    def personas(self) -> int:
        return self.team_size or REGLA_DURACION["personas_por_defecto"]

    @property
    def duration_weeks_range(self) -> tuple[int, int]:
        return semanas(self.total_hours, self.personas)

    @property
    def siguiente_id(self) -> int:
        return max([self.last_id, *(t.id for t in self.tasks)]) + 1


# --- Lo que devuelve el modelo ---------------------------------------------


class TareaCambiada(BaseModel):
    """Con las horas de antes y de despues: con un solo campo, el modelo daba a veces lo que sumaba (D-079)."""

    id: int
    hours_before: float = Field(..., ge=0)
    hours_after: float = Field(..., ge=0)
    name: str | None = None
    reason: str


class TareaNueva(BaseModel):
    name: str
    hours: float = Field(..., ge=0)
    confidence_pct: float | None = Field(None, ge=0, le=100)
    reason: str


class TareaQuitada(BaseModel):
    id: int
    reason: str


class ActualizacionEstimacion(BaseModel):
    answer: str = Field(..., min_length=1)
    changed: list[TareaCambiada] = Field(default_factory=list)
    added: list[TareaNueva] = Field(default_factory=list)
    removed: list[TareaQuitada] = Field(default_factory=list)
    hourly_rate_eur: float | None = Field(None, gt=0)
    assumptions: list[str] | None = None
    optional_extras: list[Extra] | None = None
    text: str | None = None

    @field_validator("changed", "added", "removed", mode="before")
    @classmethod
    def _null_es_lista_vacia(cls, valor: list | None) -> list:
        return [] if valor is None else valor

    @model_validator(mode="after")
    def _marcadores(self) -> "ActualizacionEstimacion":
        comprobar_marcadores(self, DE_LA_ESTIMACION | DEL_CAMBIO)
        return self


def esquema_actualizacion(vigente: Version) -> type[ActualizacionEstimacion]:
    """Rechaza tareas que no existen: asi el reintento le devuelve el error al modelo."""
    horas = {t.id: t.hours for t in vigente.tasks}
    ids = set(horas)

    class ActualizacionValidada(ActualizacionEstimacion):
        @model_validator(mode="after")
        def _tareas_existentes(self) -> "ActualizacionValidada":
            desconocidas = {c.id for c in [*self.changed, *self.removed]} - ids
            if desconocidas:
                raise ValueError(f"No existen las tareas {sorted(desconocidas)}. Ids validos: {sorted(ids)}")
            if otras := {c.id: horas[c.id] for c in self.changed if abs(c.hours_before - horas[c.id]) > 0.05}:
                raise ValueError(f"hours_before no coincide con las horas vigentes de estas tareas: {otras}")
            if {q.id for q in self.removed} >= ids and not self.added:
                raise ValueError("No se pueden quitar todas las tareas sin anadir ninguna")
            return self

    return ActualizacionValidada


# --- Aplicar y comparar -----------------------------------------------------


def primera_version(estimacion: BaseModel, mensaje: str) -> Version:
    filas = getattr(estimacion, "phases", None) or estimacion.items
    return Version(
        number=1,
        message=mensaje,
        tasks=[
            Tarea(id=i, name=f.name, hours=f.hours, cost_eur=f.cost_eur, confidence_pct=getattr(f, "confidence_pct", None))
            for i, f in enumerate(filas, start=1)
        ],
        assumptions=estimacion.assumptions,
        optional_extras=estimacion.optional_extras,
        text=getattr(estimacion, "text", None),
    )


def aplicar(vigente: Version, cambios: ActualizacionEstimacion, mensaje: str) -> Version | None:
    """La version siguiente, o None si el mensaje no cambia la estimacion."""
    tarifa_media = vigente.total_cost_eur / vigente.total_hours if vigente.total_hours else TARIFA_POR_DEFECTO_EUR
    quitadas = {q.id: q.reason for q in cambios.removed}
    cambiadas = {c.id: c for c in cambios.changed}
    motivos = dict(quitadas)
    tareas = []
    for tarea in vigente.tasks:
        if tarea.id in quitadas:
            continue
        cambio = cambiadas.get(tarea.id)
        if cambio is not None:
            tarifa = tarea.cost_eur / tarea.hours if tarea.hours else tarifa_media
            nueva = tarea.model_copy(
                update={"name": cambio.name or tarea.name, "hours": cambio.hours_after, "cost_eur": round(cambio.hours_after * tarifa, 2)}
            )
            if nueva != tarea:
                motivos[tarea.id] = cambio.reason
            tarea = nueva
        tareas.append(tarea)
    for i, nueva in enumerate(cambios.added, start=vigente.siguiente_id):
        tareas.append(
            Tarea(id=i, name=nueva.name, hours=nueva.hours, cost_eur=round(nueva.hours * tarifa_media, 2), confidence_pct=nueva.confidence_pct)
        )
        motivos[i] = nueva.reason
    if cambios.hourly_rate_eur is not None:
        tareas = [t.model_copy(update={"cost_eur": round(t.hours * cambios.hourly_rate_eur, 2)}) for t in tareas]

    version = Version(
        number=vigente.number + 1,
        message=mensaje,
        tasks=tareas,
        team_size=vigente.team_size,
        assumptions=vigente.assumptions if cambios.assumptions is None else cambios.assumptions,
        optional_extras=vigente.optional_extras if cambios.optional_extras is None else cambios.optional_extras,
        # Sin texto nuevo, el anterior solo vale si las tareas son las mismas.
        text=cambios.text or (None if motivos else vigente.text),
        reasons=motivos,
        last_id=vigente.siguiente_id - 1 + len(cambios.added),
    )
    contenido = {"tasks", "assumptions", "optional_extras"}
    return None if version.model_dump(include=contenido) == vigente.model_dump(include=contenido) else version


def ajustar_equipo(versiones: list[Version], equipo: int | None, mensaje: str, es_nueva: bool) -> tuple[list[Version], bool]:
    """Pone en la version vigente las personas de la ficha. Devuelve tambien si la estimacion cambia en este turno.

    Va despues de actualizar la ficha: el equipo puede haberse dicho en este mismo mensaje.
    Si solo cambia el equipo, cambia la duracion y eso es una version mas.
    """
    if not versiones or versiones[-1].team_size == equipo:
        return versiones, es_nueva
    vigente = versiones[-1]
    ajustada = vigente.model_copy(update={"team_size": equipo})
    if es_nueva or ajustada.personas == vigente.personas:
        return [*versiones[:-1], ajustada], es_nueva
    return [*versiones, ajustada.model_copy(update={"number": vigente.number + 1, "message": mensaje, "reasons": {}})], True


def diferencias(antes: Version, despues: Version) -> list[Cambio]:
    """Por id, no por nombre: una tarea renombrada sigue siendo la misma."""
    a, d = {t.id: t for t in antes.tasks}, {t.id: t for t in despues.tasks}
    cambios = [
        Cambio(
            name=(d.get(i) or a[i]).name,
            before=a[i].hours if i in a else 0,
            after=d[i].hours if i in d else 0,
            reason=despues.reasons.get(i, ""),
        )
        for i in sorted(a.keys() | d.keys())
        if i not in a or i not in d or a[i].hours != d[i].hours
    ]
    return sorted(cambios, key=lambda c: -abs(c.delta))


def datos_para_prompt(versiones: list[Version]) -> dict | None:
    """Lo que necesita `shared/v4/current_estimate.j2`: la estimacion vigente y las diferencias ya restadas."""
    if not versiones:
        return None
    recientes = versiones[-_MAX_VERSIONES_EN_PROMPT:]
    pares = list(zip(recientes, recientes[1:]))
    if len(versiones) > 2:
        pares.append((versiones[0], versiones[-1]))
    return {
        "vigente": versiones[-1],
        "recientes": recientes,
        "comparaciones": [
            {"antes": a.number, "despues": b.number, "horas": b.total_hours - a.total_hours, "cambios": diferencias(a, b)} for a, b in pares
        ],
    }


def cambios_del_turno(versiones: list[Version], cambia: bool) -> dict:
    anterior = versiones[-2] if cambia and len(versiones) > 1 else None
    return {
        "changes": [c.model_dump() | {"delta": c.delta} for c in diferencias(anterior, versiones[-1])] if anterior else [],
        "previous_total_hours": anterior.total_hours if anterior else None,
        "previous_total_cost_eur": anterior.total_cost_eur if anterior else None,
    }


def salida(versiones: list[Version], answer: str, cambia: bool, output_format: OutputFormat) -> dict:
    """La respuesta de la API: la estimacion completa vigente mas lo que ha pasado en este turno."""
    comun: dict = {"answer": answer, "estimate_changed": cambia}
    if not versiones:
        return comun
    v = versiones[-1]
    por_fases = output_format is OutputFormat.PHASES_TABLE
    filas = [
        {"name": t.name, "hours": t.hours, "cost_eur": t.cost_eur}
        | ({"confidence_pct": 50.0 if t.confidence_pct is None else t.confidence_pct} if por_fases else {})
        for t in v.tasks
    ]
    supuestos = list(v.assumptions)
    if v.team_size is None:
        supuestos.append(f"Duración calculada con {v.personas} personas, porque no consta el tamaño del equipo.")
    return comun | {
        "version": v.number,
        "total_hours": v.total_hours,
        "total_cost_eur": v.total_cost_eur,
        "duration_weeks_range": list(v.duration_weeks_range),
        "phases" if por_fases else "items": filas,
        **({"text": v.text} if output_format is OutputFormat.NARRATIVE and v.text else {}),
        "assumptions": supuestos,
        "optional_extras": [e.model_dump() for e in v.optional_extras],
        **cambios_del_turno(versiones, cambia),
    }
