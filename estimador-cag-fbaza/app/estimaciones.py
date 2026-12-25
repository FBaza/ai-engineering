"""La estimacion vigente de una conversacion: versiones, cambios y diferencias.

El modelo no reescribe la estimacion en cada turno: propone CAMBIOS sobre tareas
numeradas y este modulo los aplica. Lo que no se menciona no puede moverse, y
las diferencias entre versiones se restan aqui. Antes, cada turno era una
estimacion nueva: un presupuesto mayor sumo 100 horas a las mismas tareas y, al
preguntar por que, el modelo se invento el motivo (D-069).
"""

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.estimation import OutputFormat

TARIFA_POR_DEFECTO_EUR = 55.0  # la de los ejemplos del prompt
_MAX_VERSIONES_EN_PROMPT = 6
_MAX_MENSAJE_EN_PROMPT = 1000  # con 200 se cortaba el dato clave y el modelo negaba que el usuario lo hubiera pedido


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
    duration_weeks_range: tuple[float, float]
    assumptions: list[str]
    optional_extras: list[Extra] = Field(default_factory=list)
    text: str | None = None
    reasons: dict[int, str] = Field(default_factory=dict)

    @property
    def total_hours(self) -> float:
        return round(sum(t.hours for t in self.tasks), 1)

    @property
    def total_cost_eur(self) -> float:
        return round(sum(t.cost_eur for t in self.tasks), 2)


# --- Lo que devuelve el modelo ---------------------------------------------


class TareaCambiada(BaseModel):
    id: int
    hours: float = Field(..., ge=0)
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
    duration_weeks_range: tuple[float, float] | None = None
    assumptions: list[str] | None = None
    optional_extras: list[Extra] | None = None
    text: str | None = None

    @field_validator("changed", "added", "removed", mode="before")
    @classmethod
    def _null_es_lista_vacia(cls, valor: list | None) -> list:
        return [] if valor is None else valor


def esquema_actualizacion(vigente: Version) -> type[ActualizacionEstimacion]:
    """Rechaza tareas que no existen: asi el reintento le devuelve el error al modelo."""
    ids = {t.id for t in vigente.tasks}

    class ActualizacionValidada(ActualizacionEstimacion):
        @model_validator(mode="after")
        def _tareas_existentes(self) -> "ActualizacionValidada":
            desconocidas = {c.id for c in [*self.changed, *self.removed]} - ids
            if desconocidas:
                raise ValueError(f"No existen las tareas {sorted(desconocidas)}. Ids validos: {sorted(ids)}")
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
        duration_weeks_range=estimacion.duration_weeks_range,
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
                update={"name": cambio.name or tarea.name, "hours": cambio.hours, "cost_eur": round(cambio.hours * tarifa, 2)}
            )
            if nueva != tarea:
                motivos[tarea.id] = cambio.reason
            tarea = nueva
        tareas.append(tarea)
    siguiente_id = max((t.id for t in vigente.tasks), default=0) + 1
    for i, nueva in enumerate(cambios.added, start=siguiente_id):
        tareas.append(
            Tarea(id=i, name=nueva.name, hours=nueva.hours, cost_eur=round(nueva.hours * tarifa_media, 2), confidence_pct=nueva.confidence_pct)
        )
        motivos[i] = nueva.reason
    if cambios.hourly_rate_eur is not None:
        tareas = [t.model_copy(update={"cost_eur": round(t.hours * cambios.hourly_rate_eur, 2)}) for t in tareas]

    duracion = cambios.duration_weeks_range
    version = Version(
        number=vigente.number + 1,
        message=mensaje,
        tasks=tareas,
        duration_weeks_range=(min(duracion), max(duracion)) if duracion else vigente.duration_weeks_range,
        assumptions=vigente.assumptions if cambios.assumptions is None else cambios.assumptions,
        optional_extras=vigente.optional_extras if cambios.optional_extras is None else cambios.optional_extras,
        text=cambios.text or vigente.text,
        reasons=motivos,
    )
    contenido = {"tasks", "duration_weeks_range", "assumptions", "optional_extras"}
    return None if version.model_dump(include=contenido) == vigente.model_dump(include=contenido) else version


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


# --- Textos para el modelo --------------------------------------------------


def _h(valor: float) -> str:
    return f"{valor:g} h"


def _cifras(v: Version) -> str:
    return f"{_h(v.total_hours)}, {v.total_cost_eur:.0f} EUR, {v.duration_weeks_range[0]:g}-{v.duration_weeks_range[1]:g} semanas"


def _comparacion(antes: Version, despues: Version) -> str:
    lineas = [f"De la version {antes.number} a la {despues.number}: {despues.total_hours - antes.total_hours:+g} h en total."]
    lineas += [
        f"  - {c.name}: {c.before:g} -> {c.after:g} h ({c.delta:+g})" + (f". Motivo registrado: {c.reason}" if c.reason else "")
        for c in diferencias(antes, despues)
    ]
    return "\n".join(lineas)


def contexto_versiones(versiones: list[Version]) -> str:
    """La estimacion vigente y las diferencias ya restadas, para el modelo y para el revisor."""
    vigente = versiones[-1]
    recientes = versiones[-_MAX_VERSIONES_EN_PROMPT:]
    partes = [f"Estimacion vigente (version {vigente.number}): {_cifras(vigente)}."]
    partes += [f"[{t.id}] {t.name}: {_h(t.hours)}" for t in vigente.tasks]
    partes.append("Supuestos: " + ("; ".join(vigente.assumptions) or "ninguno"))
    if vigente.optional_extras:
        partes.append("Opcional, fuera del total: " + "; ".join(f"{e.name} ({_h(e.hours)})" for e in vigente.optional_extras))
    partes.append("\nHistorial de versiones:")
    partes += [f"Version {v.number}: {_cifras(v)}. La provoco este mensaje del usuario: \"{v.message[:_MAX_MENSAJE_EN_PROMPT]}\"" for v in recientes]
    if len(versiones) > 1:
        partes.append("\nDiferencias calculadas (son exactas, no las recalcules):")
        partes += [_comparacion(a, b) for a, b in zip(recientes, recientes[1:])]
        if len(versiones) > 2:
            partes.append(_comparacion(versiones[0], vigente))
    return "\n".join(partes)


def instruccion_actualizacion(versiones: list[Version], output_format: OutputFormat) -> str:
    texto = (
        "- text: la explicacion en texto corrido de la estimacion resultante, sin cifras de horas ni costes (se muestran aparte), "
        "o null si no cambia nada.\n"
        if output_format is OutputFormat.NARRATIVE
        else "- text: siempre null.\n"
    )
    return f"""

<current_estimate>
{contexto_versiones(versiones)}
</current_estimate>

<turn_instructions>
Ya existe una estimacion. NO la rehagas: responde al ultimo mensaje e indica solo los cambios que ese mensaje provoca.

- answer: respuesta directa a lo que dice o pregunta el usuario, en su idioma, en 1 a 5 frases. Si pregunta por que cambio algo, usa solo las diferencias calculadas y los motivos registrados. Nunca inventes reuniones, requisitos, decisiones ni datos. Si el motivo no consta o no lo sabes, dilo. Si algo se anadio sin que el usuario lo pidiera, reconocelo y ofrece quitarlo.
- Respeta el historial: no niegues lo que el usuario pidio antes ni digas que una version no existio. Si algo cambio, di que cambio.
- changed, added, removed: SOLO tareas afectadas por este mensaje, con un motivo que cite lo que ha pedido el usuario. Lo que no cites se conserva igual.
- Una pregunta no cambia nada: deja las tres listas vacias.
- Un cambio de presupuesto o de plazo no cambia el trabajo necesario: no toques las horas. En answer, di si la estimacion cabe en lo nuevo.
- El proyecto todavia no se ha construido. Si el usuario sustituye una cosa por otra, cambia la tarea (nombre y horas); no anadas migraciones ni desmontajes. Revisa TODAS las tareas: si otra menciona lo sustituido, corrige tambien su nombre.
- Lo que recomiendes sin que lo haya pedido (formacion, soporte prolongado, colchones, manuales...) va en optional_extras, nunca en added.
- hourly_rate_eur: solo si el usuario da otra tarifa. duration_weeks_range: solo si cambia la duracion. assumptions y optional_extras: la lista completa actualizada si cambian. Si anades al total algo que estaba en optional_extras, quitalo de alli; si un supuesto deja de ser cierto, quitalo o corrigelo. En los demas casos, null.
{texto}</turn_instructions>

<output_schema>
Devuelve EXCLUSIVAMENTE un JSON valido con este formato exacto, sin texto adicional antes ni despues:
{{"answer": string, "changed": [{{"id": integer, "name": string o null, "hours": number, "reason": string}}], "added": [{{"name": string, "hours": number, "confidence_pct": number, "reason": string}}], "removed": [{{"id": integer, "reason": string}}], "hourly_rate_eur": number o null, "duration_weeks_range": [number, number] o null, "assumptions": [string] o null, "optional_extras": [{{"name": string, "hours": number}}] o null, "text": string o null}}
</output_schema>"""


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
    anterior = versiones[-2] if cambia and len(versiones) > 1 else None
    return comun | {
        "version": v.number,
        "total_hours": v.total_hours,
        "total_cost_eur": v.total_cost_eur,
        "duration_weeks_range": list(v.duration_weeks_range),
        "phases" if por_fases else "items": filas,
        **({"text": v.text} if output_format is OutputFormat.NARRATIVE and v.text else {}),
        "assumptions": v.assumptions,
        "optional_extras": [e.model_dump() for e in v.optional_extras],
        "changes": [c.model_dump() | {"delta": c.delta} for c in diferencias(anterior, v)] if anterior else [],
        "previous_total_hours": anterior.total_hours if anterior else None,
        "previous_total_cost_eur": anterior.total_cost_eur if anterior else None,
    }
