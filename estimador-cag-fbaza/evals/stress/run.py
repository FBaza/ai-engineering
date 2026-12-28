"""Runner del stress test del CAG (Sesion 6, Bloque 5, D-059).

Orquesta DOS experimentos independientes (diseno fijado con el usuario antes
de construir, mismo criterio que D-056 para la Fase 0):

- Experimento A (deriva de turnos): los 3 escenarios de evals/stress/scenarios.py
  (growing/pivot/contradiction, 20 turnos cada uno), SIN adjunto, con
  --repeats repeticiones. Produce las curvas coste-vs-turno y memoria-vs-turno.
- Experimento B (deriva de adjuntos): un escenario fijo de un turno, en cada
  uno de --attachment-sizes (incluyendo 0 = sin adjunto), con --repeats
  repeticiones. Produce latencia/coste-vs-tamano de adjunto.

POR QUE DOS EXPERIMENTOS, NO UN CRUCE COMPLETO 3x5xrepeats
Un cruce completo (3 escenarios x 5 tamanos x repeticiones x 20 turnos)
confundiria dos variables a la vez (turnos largos Y adjuntos grandes) en
las mismas curvas, y multiplicaria el coste sin necesidad. Separarlos aisla
que variable causa que efecto - mejor diseno experimental, no una
simplificacion perezosa. El enunciado permite "ajustar los floor" del
minimo de 50 filas; con 20 turnos x 3 escenarios x 3 repeticiones (180) +
5 tamanos x 3 repeticiones (15) se supera ampliamente.

POR QUE IN-PROCESS (ASGITransport), NO --http CONTRA UN SERVIDOR SEPARADO
El runner necesita inspeccionar project_metadata_heuristica/project_metadata_llm
de la sesion para MemoryDriftMetric. El enunciado sugiere parsear logs o un
endpoint de debug GET /sessions/{id} - ninguno existe en esta arquitectura
(D-059). TurnObservation (Bloque 1) ya viaja en la respuesta HTTP; corriendo
IN-PROCESS, el runner ademas puede llamar directamente a
app.sessions.obtener_sesion() para leer el snapshot de memoria real sin
inventar un endpoint nuevo. Se mantiene --http como alternativa (contra un
servidor ya levantado), pero entonces MemoryDriftMetric queda deshabilitado
(documentado, no simulado).

CONVERSACION EN EL FORMATO DE LA PANTALLA (--screen, segundo stress test)
Los dos experimentos miden texto libre, pero la pantalla pide siempre la respuesta
estructurada. `--screen` repite el escenario `contradiction` en ese formato y anade
las horas de cada turno y si son coherentes con las del anterior. Con v4 es donde
actua el control de cambios. Son filas aparte (`scenario_id` acabado en `_pantalla`).

422 ES UN RESULTADO VALIDO, NO UNA EXCEPCION
D-059: EstimationRequest.description tiene max_length=2000; los 4 PDFs
sinteticos (5-100 KB) extraen 13.458-288.148 caracteres, muy por encima.
Se espera que casi todo el Experimento B falle con 422 - se registra como
fila con http_status=422, no se oculta ni se reintenta con un adjunto mas
pequeno (eso seria "optimizar", prohibido por el enunciado).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.prompts.loader import DEFAULT_PROMPT_VERSION, versiones_disponibles
from app.services import llm_wrapper
from app.schemas.estimation import DetailLevel, OutputFormat, ProjectType
from evals.frases import totales_erroneos
from evals.stress.fixtures.build_pdfs import TAMANOS_OBJETIVO_KB, generar_todos
from evals.stress.metrics import CostBudgetMetric, LatencyBudgetMetric, evaluar_hechos
from evals.stress.scenarios import CONTRADICTION_SIN_CAMBIO_DE_HORAS, SCENARIOS, Scenario

# Presupuestos ilustrativos (Bloque 4): no vienen de un SLA real del curso,
# son el "contrato de diseno" de ejemplo que pide el enunciado para poder
# convertir la curva de latencia/coste en un test binario pasa/no-pasa.
_LATENCY_BUDGET_MS = 8000
_COST_BUDGET_USD = 0.02

_CARPETA_RESULTADOS = Path(__file__).parent

_ESCENARIO_ADJUNTOS_ID = "attachment_probe"
_TRANSCRIPT_ADJUNTOS = (
    "Backend para gestionar pedidos de una tienda online. Adjunto la especificacion completa del cliente."
)

_CSV_FIELDNAMES = [
    "scenario_id",
    "repeat_index",
    "attachment_size_kb",
    "turn_index",
    "session_id",
    "http_status",
    "crashed",
    "error",
    "enriched_transcript_chars",
    "attachments_total_chars",
    "messages_in_window",
    "anchors_count",
    "summary_chars",
    "tokens_in",
    "tokens_out",
    "cost_usd",
    "latency_ms",
    "cache_hit_kind",
    "last_resolved_tier",
    "latency_budget_passed",
    "cost_budget_passed",
    "memory_drift_json",
    "metadata_source",
    "llm_calls",
    "total_cost_usd",
    "total_latency_ms",
    "main_finish_reason",
    "memory_tokens_out",
    "memory_finish_reason",
    "memory_llm_changed",
    "memory_snapshot_json",
    "prompt_version",
    "estimate_total_hours",
    "estimate_total_cost_eur",
    "estimate_weeks",
    "estimate_changes_json",
    "consistency_passed",
    "consistency_details",
    "wrong_totals_in_text",
]

# Llamadas al LLM del turno en curso. `turn_observed` solo mide la llamada
# principal: la del extractor de memoria queda fuera, y con ella parte del
# coste. Se espia desde el runner para no tocar `app/` y poder medir con el
# MISMO instrumento la version stress-test-v1 y las siguientes.
_llamadas_del_turno: list[dict] = []


class TopeDeGastoAlcanzado(BaseException):
    """BaseException: `_un_turno` captura Exception y seguiria gastando."""


def _instalar_espia(tope_usd: float) -> None:
    original = llm_wrapper.generar_respuesta_chat
    gastado = 0.0

    def espia(mensajes: list[dict], max_tokens: int, proveedor_preferido: str | None = None, response_format: dict | None = None) -> dict:
        nonlocal gastado
        if gastado >= tope_usd:
            raise TopeDeGastoAlcanzado(f"gastado ${gastado:.3f} de un tope de ${tope_usd:.2f}")
        resultado = original(mensajes, max_tokens, proveedor_preferido, response_format)
        gastado += resultado["cost_usd"] or 0
        # La de memoria es la unica que va sin mensaje de sistema.
        _llamadas_del_turno.append({**resultado, "es_memoria": mensajes[0]["role"] != "system"})
        return resultado

    llm_wrapper.generar_respuesta_chat = espia


def _rellenar_desde_llamadas(fila: dict) -> None:
    fila["llm_calls"] = len(_llamadas_del_turno)
    fila["total_cost_usd"] = sum(ll["cost_usd"] or 0 for ll in _llamadas_del_turno)
    fila["total_latency_ms"] = sum(ll["latency_ms"] for ll in _llamadas_del_turno)
    for llamada in _llamadas_del_turno:
        if llamada["es_memoria"]:
            fila["memory_tokens_out"] = llamada["tokens_out"]
            fila["memory_finish_reason"] = llamada["finish_reason"]
        else:
            fila["main_finish_reason"] = llamada["finish_reason"]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Runner del stress test del CAG (Sesion 6, Bloque 5, D-059)")
    parser.add_argument("--http", default=None, help="URL de un servidor ya levantado (opcional; sin esto, corre in-process)")
    parser.add_argument("--scenarios", default="growing,pivot,contradiction")
    parser.add_argument("--attachment-sizes", default="0,5,20,50,100")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--memory", default="heuristica", help="Memorias que alimentan el prompt, separadas por comas: heuristica,llm_extractor")
    parser.add_argument("--max-cost", type=float, default=0.50, help="Tope de gasto en USD (solo in-process): al alcanzarlo se para, conservando las filas")
    parser.add_argument("--prompt-version", default=DEFAULT_PROMPT_VERSION, choices=versiones_disponibles())
    parser.add_argument("--screen", type=int, default=0, help="Repeticiones de `contradiction` en el formato de la pantalla")
    parser.add_argument("--output", default=None, help="CSV nuevo (por defecto, uno con la fecha y la hora): no se sobrescribe una medicion anterior")
    args = parser.parse_args()
    args.output = args.output or str(_CARPETA_RESULTADOS / f"results_{datetime.now():%Y%m%d_%H%M%S}.csv")
    if Path(args.output).exists():
        parser.error(f"{args.output} ya existe: es una medicion anterior")
    return args


class _FilasEnDisco(list):
    """Lista de filas que ademas escribe cada una al CSV en cuanto llega: si la
    corrida se corta (sin credito, sin red), no se pierde lo ya pagado."""

    def __init__(self, ruta: Path) -> None:
        super().__init__()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self._fichero = ruta.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fichero, fieldnames=_CSV_FIELDNAMES)
        self._writer.writeheader()

    def append(self, fila: dict) -> None:
        super().append(fila)
        self._writer.writerow(fila)
        self._fichero.flush()


async def _cliente(http_url: str | None) -> AsyncClient:
    if http_url:
        return AsyncClient(base_url=http_url, timeout=60.0)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://stress-test", timeout=60.0)


def _snapshot_memoria(session_id: str) -> dict[str, dict]:
    """Snapshot de memoria REAL de la sesion (solo valido in-process, ver
    docstring del modulo). Nunca se persiste en logs de produccion: vive
    solo en memoria del runner y en results.csv, que contiene unicamente
    los proyectos 100% sinteticos de evals/stress/scenarios.py (Aurora,
    Compass, Ledger - nombres inventados) - no es el mismo gap de PII que
    D-058 ya cerro en el codigo de produccion."""
    from app.sessions import obtener_sesion

    sesion = obtener_sesion(session_id)
    if sesion is None:
        return {}
    return {
        "heuristica": sesion.project_metadata_heuristica.model_dump(),
        "llm_extractor": sesion.project_metadata_llm.model_dump(),
    }


async def _crear_sesion(cliente: AsyncClient) -> str:
    respuesta = await cliente.post("/api/v1/sessions")
    respuesta.raise_for_status()
    return respuesta.json()["session_id"]


async def _un_turno(
    cliente: AsyncClient,
    session_id: str,
    transcript: str,
    project_type: ProjectType,
    files: dict | None = None,
    memoria: str = "heuristica",
    prompt_version: str = DEFAULT_PROMPT_VERSION,
    pantalla: bool = False,
) -> dict[str, Any]:
    _llamadas_del_turno.clear()
    data = {
        "metadata_source": memoria,
        "transcript": transcript,
        "project_type": project_type.value,
        "detail_level": DetailLevel.SUMMARY.value,
        "output_format": OutputFormat.NARRATIVE.value,
    }
    if pantalla:  # los valores por defecto de streamlit_app.py
        data |= {"detail_level": DetailLevel.MEDIUM.value, "output_format": OutputFormat.PHASES_TABLE.value, "validar_formato": "true"}
    try:
        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate", params={"prompt_version": prompt_version}, data=data, files=files or {}
        )
    except httpx.HTTPError as exc:
        return {"status_code": None, "error": str(exc), "body": {}}
    except Exception as exc:
        # Hallazgo real (Sesion 6, D-059): la construccion de EstimationRequest
        # con transcript+adjuntos (app/routers/sessions.py) vive FUERA de
        # cualquier try/except - un ValidationError de Pydantic (hereda de
        # ValueError) no lo captura nada y, corriendo in-process via
        # ASGITransport, se propaga como excepcion sin convertirse en una
        # respuesta HTTP. Se registra como fila (status_code=None,
        # crashed=True), no se deja tumbar el runner entero por un turno.
        return {"status_code": None, "error": f"{type(exc).__name__}: {exc}", "body": {}, "crashed": True}
    cuerpo: dict = {}
    if respuesta.headers.get("content-type", "").startswith("application/json"):
        cuerpo = respuesta.json()
    return {"status_code": respuesta.status_code, "error": None if respuesta.status_code == 200 else cuerpo.get("detail"), "body": cuerpo}


def _fila_base(scenario_id: str, repeat_index: int, attachment_size_kb: int, turn_index: int, resultado: dict) -> dict:
    fila = {nombre: "" for nombre in _CSV_FIELDNAMES}
    fila.update(
        scenario_id=scenario_id,
        repeat_index=repeat_index,
        attachment_size_kb=attachment_size_kb,
        turn_index=turn_index,
        http_status=resultado.get("status_code"),
        crashed=resultado.get("crashed", False),
        error=resultado.get("error") or "",
    )
    return fila


def _rellenar_desde_observation(fila: dict, observation: dict) -> None:
    for campo in (
        "session_id",
        "enriched_transcript_chars",
        "attachments_total_chars",
        "messages_in_window",
        "anchors_count",
        "summary_chars",
        "tokens_in",
        "tokens_out",
        "cost_usd",
        "latency_ms",
        "cache_hit_kind",
        "last_resolved_tier",
    ):
        fila[campo] = observation.get(campo, "")
    fila["latency_budget_passed"] = LatencyBudgetMetric(_LATENCY_BUDGET_MS).evaluate(observation).passed
    fila["cost_budget_passed"] = CostBudgetMetric(_COST_BUDGET_USD).evaluate(observation).passed


def _rellenar_estimacion(fila: dict, salida: dict, horas_antes: float | None, sin_cambio: bool) -> None:
    """Las horas del turno y si son coherentes con las del anterior y con sus tareas."""
    horas = salida.get("total_hours")
    problemas = []
    if horas is None:
        problemas.append("sin estimacion")
    else:
        if round(sum(f["hours"] for f in salida["phases"]), 1) != horas:
            problemas.append("las tareas no suman el total")
        if horas_antes is not None and sin_cambio and horas != horas_antes:
            problemas.append(f"el mensaje no cambia el alcance y las horas pasan de {horas_antes:g} a {horas:g}")
        if horas_antes is not None and not sin_cambio and horas < horas_antes:
            problemas.append(f"se anade alcance y las horas bajan de {horas_antes:g} a {horas:g}")
    fila.update(
        estimate_total_hours=horas,
        estimate_total_cost_eur=salida.get("total_cost_eur"),
        estimate_weeks=json.dumps(salida.get("duration_weeks_range")),
        estimate_changes_json=json.dumps(salida.get("changes", []), ensure_ascii=False),
        consistency_passed=not problemas,
        consistency_details="; ".join(problemas),
    )


async def _ejecutar_experimento_turnos(
    cliente: AsyncClient, escenarios: list[Scenario], repeats: int, in_process: bool, filas: list[dict], memoria: str,
    prompt_version: str = DEFAULT_PROMPT_VERSION, pantalla: bool = False,
) -> None:
    for escenario in escenarios:
        for repeat_index in range(1, repeats + 1):
            memoria_llm_anterior: dict | None = None
            horas_antes: float | None = None
            salidas: list[dict] = []
            session_id = await _crear_sesion(cliente)
            print(f"[turnos] memoria={memoria} escenario={escenario.id} repeat={repeat_index}/{repeats} session={session_id}", flush=True)
            for turno in escenario.turns:
                resultado = await _un_turno(cliente, session_id, turno.transcript, escenario.project_type, memoria=memoria, prompt_version=prompt_version, pantalla=pantalla)
                fila = _fila_base(f"{escenario.id}_pantalla" if pantalla else escenario.id, repeat_index, 0, turno.turn_index, resultado)
                fila["metadata_source"] = memoria
                fila["prompt_version"] = prompt_version
                if resultado["status_code"] == 200:
                    observation = resultado["body"].get("observation") or {}
                    _rellenar_desde_observation(fila, observation)
                    if pantalla:
                        salida = resultado["body"].get("structured_output") or {}
                        _rellenar_estimacion(fila, salida, horas_antes, turno.turn_index in CONTRADICTION_SIN_CAMBIO_DE_HORAS)
                        horas_antes = salida.get("total_hours", horas_antes)
                        dichos = [t.transcript for t in escenario.turns if t.turn_index <= turno.turn_index]
                        fila["wrong_totals_in_text"] = "; ".join(totales_erroneos(salida, salidas, dichos))
                        salidas.append(salida)
                    if in_process:
                        _rellenar_desde_llamadas(fila)
                        snapshot = _snapshot_memoria(session_id)
                        drift = evaluar_hechos(escenario.fact_checks, turno.turn_index, snapshot)
                        fila["memory_drift_json"] = json.dumps(drift, ensure_ascii=False)
                        fila["memory_snapshot_json"] = json.dumps(snapshot, ensure_ascii=False)
                        fila["memory_llm_changed"] = snapshot["llm_extractor"] != memoria_llm_anterior
                        memoria_llm_anterior = snapshot["llm_extractor"]
                filas.append(fila)
                print(f"    turno {turno.turn_index}/20 -> status={resultado['status_code']}", flush=True)


async def _ejecutar_experimento_adjuntos(cliente: AsyncClient, tamanos_kb: list[int], repeats: int, filas: list[dict], prompt_version: str = DEFAULT_PROMPT_VERSION) -> None:
    rutas_por_tamano: dict[int, Path] = {}
    if any(t > 0 for t in tamanos_kb):
        rutas_generadas = generar_todos()
        rutas_por_tamano = dict(zip(TAMANOS_OBJETIVO_KB.values(), rutas_generadas))

    for tamano_kb in tamanos_kb:
        for repeat_index in range(1, repeats + 1):
            session_id = await _crear_sesion(cliente)
            files: dict = {}
            if tamano_kb > 0:
                ruta = rutas_por_tamano[tamano_kb]
                files = {"attachments": (ruta.name, ruta.read_bytes(), "application/pdf")}
            resultado = await _un_turno(cliente, session_id, _TRANSCRIPT_ADJUNTOS, ProjectType.WEB_SAAS, files=files, prompt_version=prompt_version)
            fila = _fila_base(_ESCENARIO_ADJUNTOS_ID, repeat_index, tamano_kb, 1, resultado)
            fila["prompt_version"] = prompt_version
            if resultado["status_code"] == 200:
                _rellenar_desde_observation(fila, resultado["body"].get("observation") or {})
            filas.append(fila)
            print(f"[adjuntos] size={tamano_kb}KB repeat={repeat_index}/{repeats} -> status={resultado['status_code']}", flush=True)


async def main() -> None:
    args = _parse_args()
    ids_escenarios = args.scenarios.split(",")
    escenarios = [e for e in SCENARIOS if e.id in ids_escenarios]
    tamanos_kb = [int(t) for t in args.attachment_sizes.split(",") if t]

    if args.http is None:
        _instalar_espia(args.max_cost)
    ruta_salida = Path(args.output)
    filas = _FilasEnDisco(ruta_salida)
    inicio = time.monotonic()
    async with await _cliente(args.http) as cliente:
        for memoria in args.memory.split(","):
            await _ejecutar_experimento_turnos(
                cliente, escenarios, args.repeats, in_process=args.http is None, filas=filas, memoria=memoria, prompt_version=args.prompt_version
            )
        await _ejecutar_experimento_adjuntos(cliente, tamanos_kb, args.repeats, filas=filas, prompt_version=args.prompt_version)
        # La pantalla usa la memoria del LLM.
        await _ejecutar_experimento_turnos(
            cliente, [e for e in SCENARIOS if e.id == "contradiction"], args.screen, in_process=args.http is None, filas=filas,
            memoria="llm_extractor", prompt_version=args.prompt_version, pantalla=True,
        )
    duracion_s = time.monotonic() - inicio

    print(f"\n{len(filas)} filas escritas en {ruta_salida} ({duracion_s:.0f}s totales)")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except TopeDeGastoAlcanzado as exc:
        raise SystemExit(f"PARADO por tope de gasto: {exc}") from exc
