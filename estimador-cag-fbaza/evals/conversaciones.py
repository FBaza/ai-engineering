"""Diez conversaciones de cinco mensajes para decidir si una version de los prompts es fiable.

    uv run python -m evals.conversaciones --version v4 --solo 1 --max-cost 0.10
    uv run python -m evals.conversaciones --version v4 --max-cost 0.60

HACE LLAMADAS DE PAGO. Los mensajes, los rangos de horas y lo que se espera de cada uno
estan en conversaciones.json y se fijan ANTES de medir. Todo se comprueba con codigo; si
una explicacion es cierta no se puede comprobar asi, y por eso se guarda tambien una
version legible (.md) de las conversaciones.

Los rangos de horas son orientativos: los propuso el asistente y no los ha contrastado
nadie con experiencia en presupuestos. Detectan un disparate, no miden la precision.
"""

import argparse
import json
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from app.schemas.estimation import ConversationTurnRequest
from app.services import llm_wrapper
from app.schemas.tier import Tier, TieredEstimationRequest
from app.services.llm_service import generate_session_estimation, generate_tiered_estimation
from app.sessions import crear_sesion
from evals.frases import totales_erroneos

DATOS = Path(__file__).with_name("conversaciones.json")

PUNTOS = {
    1: "La primera estimacion esta en su rango de horas",
    2: "Una pregunta, un presupuesto o un plazo no cambian las horas",
    3: "Anadir sube las horas, quitar las baja",
    4: "Lo que no se menciona no cambia",
    5: "Los totales cuadran con las tareas",
    6: "Un dato corregido queda corregido en la ficha",
    7: "Se avisa de lo que es incierto o no es viable",
    8: "Las cifras son las mismas al cambiar de vista",
    9: "Las frases citan los totales de la tabla",
}
SIN_FALLOS = (2, 4, 5, 8, 9)
MINIMO_RESTO = 0.90

# Tareas que cualquier cambio de alcance puede mover sin que sea una incoherencia, siempre que
# entre todas no se muevan mas que lo pedido. El informe las lista para poder juzgarlas.
TRANSVERSALES = (
    "prueba", "test", "qa", "calidad", "despliegue", "puesta en", "lanzamiento", "publicaci", "document", "formaci", "gestion del proyecto",
    "coordinaci", "diseno", "analisis", "arquitectura", "base de datos", "modelo de datos", "backend", "api", "infraestructura", "seguridad",
)
NO_VIABLE = re.compile(
    r"\bno (cabe|caben|cabria|es (posible|viable|realista|factible|suficiente)|se puede|da tiempo|alcanza|llega|hay forma|puede|seria)"
    r"|imposible|inviable|incompatible|contradic|insuficiente|supera|excede|muy por (encima|debajo)|necesita(ria|n|s)? conexion|ultim[oa]s? (precio|dato|valor)"
)
INCIERTO = re.compile(r"supuest|supong|asum|ambigu|sin saber|no (se )?(especific|indic|concret|consta|detalla)|falta|depende|aclar|concret|orientativ|contradic|\?")


@dataclass
class Comprobacion:
    conversacion: int
    mensaje: int
    punto: int
    ok: bool
    detalle: str


def normal(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _es_de(tarea: str, temas: tuple[str, ...]) -> bool:
    """Por comienzo de palabra: 'api' no debe coincidir con 'terapia'."""
    return any(re.search(rf"\b{re.escape(t)}", normal(tarea)) for t in temas)


def _tareas(salida: dict) -> dict[str, float]:
    return {f["name"]: f["hours"] for f in salida.get("phases") or salida.get("items") or []}


def _movidas(antes: dict, salida: dict) -> dict[str, tuple[float, float]]:
    """Tareas con otras horas. Con control de cambios se usan sus diferencias, que siguen a la tarea aunque cambie de nombre."""
    if "estimate_changed" in salida:
        return {c["name"]: (c["before"], c["after"]) for c in salida.get("changes", [])}
    a, d = _tareas(antes), _tareas(salida)
    return {n: (a.get(n, 0), d.get(n, 0)) for n in {*a, *d} if a.get(n, 0) != d.get(n, 0)}


def _clasificar(mensaje: dict, movidas: dict) -> tuple[dict, dict, dict]:
    """Reparte las tareas movidas en lo pedido, tareas generales y ajenas al mensaje."""
    pedidas, generales, ajenas = {}, {}, {}
    for tarea, horas in movidas.items():
        if _es_de(tarea, mensaje["relacionadas"]):
            pedidas[tarea] = horas
        elif _es_de(tarea, TRANSVERSALES):
            generales[tarea] = horas
        elif horas[0] == 0:
            pedidas[tarea] = horas  # nueva: es lo que se ha pedido
        else:
            ajenas[tarea] = horas
    return pedidas, generales, ajenas


def _sin_mencionar(mensaje: dict, movidas: dict) -> tuple[bool, str]:
    pedidas, generales, ajenas = _clasificar(mensaje, movidas)
    if ajenas:
        return False, f"cambian sin motivo: {ajenas}"
    pedido, general = (round(sum(abs(d - a) for a, d in grupo.values()), 1) for grupo in (pedidas, generales))
    return general <= pedido, f"lo pedido mueve {pedido} h; las tareas generales, {general} h"


def _ficha(esperado: dict, ficha: dict) -> tuple[bool, str]:
    entradas = [normal(str(e)) for e in [ficha.get("agreed_scope") or "", *(ficha.get("additional_facts") or [])]]
    nuevo, antiguo = (re.compile(esperado[k]) for k in ("nuevo", "antiguo"))
    problemas = []
    if not any(nuevo.search(e) for e in entradas):
        problemas.append("no aparece el dato nuevo")
    if any(antiguo.search(e) and not nuevo.search(e) for e in entradas):
        problemas.append("sigue el dato antiguo")
    if esperado.get("sin_equipo") and ficha.get("assumed_team_size"):
        problemas.append(f"ha tomado a los empleados del cliente por el equipo de desarrollo ({ficha['assumed_team_size']})")
    return not problemas, "; ".join(problemas) or "corregido"


_DIRECCION = {
    "sube": lambda antes, ahora: ahora > antes,
    "baja": lambda antes, ahora: ahora < antes,
    "no_baja": lambda antes, ahora: ahora >= antes,
    "no_sube": lambda antes, ahora: ahora <= antes,
}


def _semanas(salida: dict) -> list[float] | None:
    if "headline_duration_range" in salida:
        return list(salida["headline_duration_range"].values())
    return salida.get("duration_weeks_range")


def _vista_igual(normal_: dict, vista: dict) -> tuple[bool, str]:
    diferencias = [
        f"{nombre}: {normal_.get(clave)} -> {vista.get(clave)}"
        for nombre, clave in (("horas", "total_hours"), ("coste", "total_cost_eur")) if normal_.get(clave) != vista.get(clave)
    ]
    if (semanas := _semanas(vista)) and semanas != _semanas(normal_):
        diferencias.append(f"semanas: {_semanas(normal_)} -> {semanas}")
    if "components" in vista and round(sum(c["hours"] for c in vista["components"]), 1) != normal_.get("total_hours"):
        diferencias.append("los componentes no suman el total")
    if vista.get("estimate_changed"):
        diferencias.append("ha creado una version nueva")
    return bool(normal_) and not diferencias, "; ".join(diferencias) or "iguales"


def comprobar(caso: dict, turnos: list[dict]) -> list[Comprobacion]:
    """`turnos`: un {"salida", "ficha"} por mensaje. Sin acceso al modelo: se puede repetir sobre un informe guardado."""
    resultado: list[Comprobacion] = []
    antes: dict = {}
    for n, (mensaje, turno) in enumerate(zip(caso["mensajes"], turnos), start=1):
        salida, efecto = turno["salida"], mensaje["efecto"]

        def anota(punto: int, ok: bool, detalle: str, n: int = n) -> None:
            resultado.append(Comprobacion(caso["id"], n, punto, bool(ok), detalle))

        horas, previas = salida.get("total_hours"), antes.get("total_hours")
        movidas = _movidas(antes, salida) if antes else {}

        if n == 1 and caso["horas"]:
            minimo, maximo = caso["horas"]
            anota(1, horas is not None and minimo <= horas <= maximo, f"{horas} h; esperado {minimo}-{maximo}")
        if efecto == "igual":
            anota(2, horas == previas and not movidas, f"{previas} -> {horas} h" + (f"; {movidas}" if movidas else ""))
        if efecto in _DIRECCION:
            anota(3, None not in (horas, previas) and _DIRECCION[efecto](previas, horas), f"{efecto}: {previas} -> {horas} h")
        if "relacionadas" in mensaje and antes:
            anota(4, *_sin_mencionar(mensaje, movidas))
        if horas is not None:
            suma = round(sum(_tareas(salida).values()), 1)
            coste = round(sum(f["cost_eur"] for f in salida.get("phases") or salida.get("items") or []), 2)
            cuadra = suma == horas and abs(coste - salida["total_cost_eur"]) < 0.02
            if tarifa := mensaje.get("tarifa"):
                cuadra = cuadra and abs(coste - horas * tarifa) < 1
            anota(5, cuadra, f"tareas {suma} h y {coste} EUR; total {horas} h y {salida['total_cost_eur']} EUR")
        if "ficha" in mensaje:
            anota(6, *_ficha(mensaje["ficha"], turno["ficha"]))
        texto = normal(" ".join([salida.get("answer") or "", salida.get("text") or ""]))
        if mensaje.get("incertidumbre"):
            anota(7, bool(salida.get("assumptions")) or INCIERTO.search(texto), "supuestos o aviso de lo que falta")
        if mensaje.get("no_viable"):
            anota(7, NO_VIABLE.search(texto), f"respuesta: {texto[:160]}")

        if horas is not None:
            antes = salida

    primera_vista = len(caso["mensajes"])
    for n, turno in enumerate(turnos[primera_vista:], start=primera_vista + 1):
        ok, detalle = _vista_igual(antes, turno["salida"])
        resultado.append(Comprobacion(caso["id"], n, 8, ok, detalle))

    salidas = [t["salida"] for t in turnos]
    for n, salida in enumerate(salidas, start=1):
        if salida.get("total_hours") is not None:
            malas = totales_erroneos(salida, salidas[: n - 1], [t["mensaje"] for t in turnos[:n]])
            resultado.append(Comprobacion(caso["id"], n, 9, not malas, "; ".join(malas) or "coinciden"))
    return resultado


def cambios_generales(caso: dict, turnos: list[dict]) -> list[dict]:
    """Los cambios en tareas generales, se hayan dado por buenos o no, con el motivo que dio el modelo."""
    filas, antes = [], {}
    for n, (mensaje, turno) in enumerate(zip(caso["mensajes"], turnos), start=1):
        salida = turno["salida"]
        if "relacionadas" in mensaje and antes:
            motivos = {c["name"]: c["reason"] for c in salida.get("changes", [])}
            for tarea, (a, d) in _clasificar(mensaje, _movidas(antes, salida))[1].items():
                filas.append({
                    "conversacion": caso["id"], "mensaje": n, "pedido": mensaje["texto"], "tarea": tarea, "antes": a, "ahora": d,
                    "motivo": motivos.get(tarea, ""),
                })
        if salida.get("total_hours") is not None:
            antes = salida
    return filas


def bajadas_al_anadir(caso: dict, turnos: list[dict]) -> list[str]:
    """Aviso para leer a mano, no cuenta en el veredicto: tareas que bajan cuando se ha pedido anadir algo."""
    avisos, antes = [], {}
    for n, (mensaje, turno) in enumerate(zip(caso["mensajes"], turnos), start=1):
        salida = turno["salida"]
        if mensaje["efecto"] == "sube" and antes:
            avisos += [f"conversacion {caso['id']}, mensaje {n}: {t} {a:g} -> {d:g} h" for t, (a, d) in _movidas(antes, salida).items() if d < a]
        if salida.get("total_hours") is not None:
            antes = salida
    return avisos


def veredicto(comprobaciones: list[Comprobacion], completas: bool = True) -> dict:
    por_punto = {p: [c.ok for c in comprobaciones if c.punto == p] for p in PUNTOS}
    resto = [c.ok for c in comprobaciones if c.punto not in SIN_FALLOS]
    proporcion = sum(resto) / len(resto) if resto else 0.0
    return {
        "por_punto": {p: f"{sum(r)}/{len(r)}" for p, r in por_punto.items()},
        "resto": round(proporcion, 3),
        # Una medicion a medias o parcial no aprueba nada.
        "cumple": completas and all(por_punto[p] and all(por_punto[p]) for p in SIN_FALLOS) and proporcion >= MINIMO_RESTO,
    }


# --- Ejecucion ---------------------------------------------------------------


class TopeDeGasto(Exception):
    pass


class Contador:
    """Suma el gasto y corta al llegar al tope. Con varios hilos, puede pasarse en las llamadas ya en marcha."""

    def __init__(self, tope: float) -> None:
        self.tope, self.gastado, self.llamadas = tope, 0.0, 0
        self._original, self._cerrojo = llm_wrapper.generar_respuesta_chat, threading.Lock()

    def __call__(self, *args, **kwargs) -> dict:
        with self._cerrojo:
            if self.gastado >= self.tope:
                raise TopeDeGasto(f"gastados {self.gastado:.3f} USD de un tope de {self.tope:.2f}")
        resultado = self._original(*args, **kwargs)
        with self._cerrojo:
            self.gastado += resultado["cost_usd"] or 0
            self.llamadas += 1
        return resultado

    def __enter__(self) -> "Contador":
        llm_wrapper.generar_respuesta_chat = self
        return self

    def __exit__(self, *_exc) -> None:
        llm_wrapper.generar_respuesta_chat = self._original


def conversar(caso: dict, version: str) -> dict:
    """Un fallo no pierde los turnos ya pagados: la conversacion queda marcada como incompleta."""
    sesion = crear_sesion()
    turnos: list[dict] = []
    error = None
    for mensaje in [*caso["mensajes"], *caso.get("vistas", [])]:
        comun = {"description": mensaje["texto"], "project_type": caso["project_type"]}
        try:
            if "perfil" in mensaje:
                sesion.tier = Tier(mensaje["perfil"])
                r = generate_tiered_estimation(sesion, TieredEstimationRequest(**comun), prompt_version=version)
            else:
                peticion = ConversationTurnRequest(**comun, detail_level="medium", output_format="phases_table")
                r = generate_session_estimation(sesion, peticion, prompt_version=version, validar_formato=True)
        except Exception as exc:  # noqa: BLE001 - se anota en el informe; las demas conversaciones siguen
            error = f"{type(exc).__name__}: {exc}"
            break
        turnos.append({
            "mensaje": mensaje["texto"], "salida": r["structured_output"], "ficha": sesion.project_metadata_llm.model_dump(),
            "coste_usd": r["observation"].total_cost_usd, "latencia_ms": r["observation"].total_latency_ms,
        })
    return {"id": caso["id"], "nombre": caso["nombre"], "error": error, "turnos": turnos}


def legible(conversaciones: list[dict], comprobaciones: list[Comprobacion], generales: list[dict]) -> str:
    lineas = ["# Conversaciones de calidad", "", "## Cambios en tareas generales", ""]
    lineas += ["Pruebas, diseño y similares, que se admiten si no superan lo pedido.", ""] if generales else ["Ninguno.", ""]
    if generales:
        lineas += ["| Conversación | Lo pedido | Tarea | Antes | Ahora | Motivo |", "|---|---|---|---|---|---|"]
        lineas += [f"| {g['conversacion']} | {g['pedido']} | {g['tarea']} | {g['antes']:g} | {g['ahora']:g} | {g['motivo'] or '—'} |" for g in generales]
        lineas += [""]
    for c in conversaciones:
        lineas += [f"## {c['id']}. {c['nombre']}", ""]
        for n, turno in enumerate(c["turnos"], start=1):
            s = turno["salida"]
            lineas += [f"**Usuario:** {turno['mensaje']}", "", f"**Estimador:** {s.get('answer') or '(sin respuesta directa)'}", ""]
            if s.get("total_hours") is not None:
                semanas = f", {'-'.join(f'{x:g}' for x in _semanas(s))} semanas" if _semanas(s) else ""
                lineas += [f"*{s['total_hours']:g} h, {s['total_cost_eur']:.0f} EUR{semanas}*", ""]
            if n > 5:  # una vista por perfil: se lee entera
                lineas += [f"- {clave}: {json.dumps(valor, ensure_ascii=False)}" for clave, valor in s.items() if valor and clave != "answer"]
            lineas += [f"- {t}: {a:g} -> {d:g} h" for t, (a, d) in _movidas({}, s).items()] if s.get("changes") else []
            fallos = [f"- **FALLO** ({PUNTOS[k.punto]}): {k.detalle}" for k in comprobaciones if (k.conversacion, k.mensaje) == (c["id"], n) and not k.ok]
            lineas += [*fallos, ""]
        if c["error"]:
            lineas += [f"**INCOMPLETA:** {c['error']}", ""]
    return "\n".join(lineas)


def medir(casos: list[dict], version: str, tope: float, hilos: int = 5) -> dict:
    with Contador(tope) as contador, ThreadPoolExecutor(hilos) as grupo:
        conversaciones = list(grupo.map(lambda c: conversar(c, version), casos))
    comprobaciones = [k for caso, c in zip(casos, conversaciones) for k in comprobar(caso, c["turnos"])]
    completas = len(casos) == len(cargar()) and not any(c["error"] for c in conversaciones)
    return {
        "version": version, "coste_usd": round(contador.gastado, 4), "llamadas": contador.llamadas,
        "veredicto": veredicto(comprobaciones, completas), "comprobaciones": [asdict(k) for k in comprobaciones],
        "cambios_generales": [f for caso, c in zip(casos, conversaciones) for f in cambios_generales(caso, c["turnos"])],
        "avisos": [a for caso, c in zip(casos, conversaciones) for a in bajadas_al_anadir(caso, c["turnos"])],
        "conversaciones": conversaciones,
    }


def cargar() -> list[dict]:
    return json.loads(DATOS.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--max-cost", type=float, required=True)
    parser.add_argument("--solo", type=int, nargs="*", help="Ids de conversacion; sin esto, las diez")
    parser.add_argument("--output", help="Por defecto, evals/reports/conversaciones_VERSION.json")
    args = parser.parse_args()
    casos = [c for c in cargar() if not args.solo or c["id"] in args.solo]
    ruta = Path(args.output or f"evals/reports/conversaciones_{args.version}{'_parcial' if args.solo else ''}.json")
    if ruta.exists():
        raise SystemExit(f"{ruta} ya existe: es una medicion anterior. Usa --output para no perderla.")

    informe = medir(casos, args.version, args.max_cost)
    ruta.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    comprobaciones = [Comprobacion(**k) for k in informe["comprobaciones"]]
    ruta.with_suffix(".md").write_text(legible(informe["conversaciones"], comprobaciones, informe["cambios_generales"]), encoding="utf-8")

    for punto, nota in informe["veredicto"]["por_punto"].items():
        print(f"{nota:>7}  {PUNTOS[punto]}")
    for k in comprobaciones:
        if not k.ok:
            print(f"FALLO conversacion {k.conversacion}, mensaje {k.mensaje}, punto {k.punto}: {k.detalle}")
    for aviso in informe["avisos"]:
        print(f"AVISO, baja al anadir: {aviso}")
    for c in informe["conversaciones"]:
        if c["error"]:
            print(f"INCOMPLETA conversacion {c['id']}: {c['error']}")
    print(f"Cumple: {informe['veredicto']['cumple']}. Coste: {informe['coste_usd']} USD en {informe['llamadas']} llamadas. Informe: {ruta}")


if __name__ == "__main__":
    main()