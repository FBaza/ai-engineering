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
from pathlib import Path
from typing import Any

import httpx
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.schemas.estimation import DetailLevel, OutputFormat, ProjectType
from evals.stress.fixtures.build_pdfs import TAMANOS_OBJETIVO_KB, generar_todos
from evals.stress.metrics import CostBudgetMetric, LatencyBudgetMetric, MemoryDriftMetric
from evals.stress.scenarios import SCENARIOS, Scenario

# Presupuestos ilustrativos (Bloque 4): no vienen de un SLA real del curso,
# son el "contrato de diseno" de ejemplo que pide el enunciado para poder
# convertir la curva de latencia/coste en un test binario pasa/no-pasa.
_LATENCY_BUDGET_MS = 8000
_COST_BUDGET_USD = 0.02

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
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Runner del stress test del CAG (Sesion 6, Bloque 5, D-059)")
    parser.add_argument("--http", default=None, help="URL de un servidor ya levantado (opcional; sin esto, corre in-process)")
    parser.add_argument("--scenarios", default="growing,pivot,contradiction")
    parser.add_argument("--attachment-sizes", default="0,5,20,50,100")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", default="evals/stress/results.csv")
    return parser.parse_args()


async def _cliente(http_url: str | None) -> AsyncClient:
    if http_url:
        return AsyncClient(base_url=http_url, timeout=60.0)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://stress-test", timeout=60.0)


def _snapshot_memoria(session_id: str) -> dict:
    """Snapshot de memoria REAL de la sesion (solo valido in-process, ver
    docstring del modulo). Nunca se persiste en logs de produccion: vive
    solo en memoria del runner y en results.csv, que contiene unicamente
    los proyectos 100% sinteticos de evals/stress/scenarios.py (Aurora,
    Compass, Ledger - nombres inventados) - no es el mismo gap de PII que
    D-058 ya cerro en el codigo de produccion."""
    from app.sessions import obtener_sesion

    sesion = obtener_sesion(session_id)
    if sesion is None:
        return {"summary": "", "anchors": "", "metadata": "{}"}
    metadata = {
        "heuristica": sesion.project_metadata_heuristica.model_dump(),
        "llm_extractor": sesion.project_metadata_llm.model_dump(),
    }
    return {"summary": "", "anchors": "", "metadata": json.dumps(metadata, ensure_ascii=False)}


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
) -> dict[str, Any]:
    data = {
        "transcript": transcript,
        "project_type": project_type.value,
        "detail_level": DetailLevel.SUMMARY.value,
        "output_format": OutputFormat.NARRATIVE.value,
    }
    try:
        respuesta = await cliente.post(f"/api/v1/sessions/{session_id}/estimate", data=data, files=files or {})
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


async def _ejecutar_experimento_turnos(cliente: AsyncClient, escenarios: list[Scenario], repeats: int, in_process: bool, filas: list[dict]) -> None:
    for escenario in escenarios:
        for repeat_index in range(1, repeats + 1):
            session_id = await _crear_sesion(cliente)
            print(f"[turnos] escenario={escenario.id} repeat={repeat_index}/{repeats} session={session_id}", flush=True)
            for turno in escenario.turns:
                resultado = await _un_turno(cliente, session_id, turno.transcript, escenario.project_type)
                fila = _fila_base(escenario.id, repeat_index, 0, turno.turn_index, resultado)
                if resultado["status_code"] == 200:
                    observation = resultado["body"].get("observation") or {}
                    _rellenar_desde_observation(fila, observation)
                    if in_process:
                        snapshot = _snapshot_memoria(session_id)
                        drift = {}
                        for fc in escenario.fact_checks:
                            if fc.introduced_at_turn > turno.turn_index:
                                continue
                            resultado_metrica = MemoryDriftMetric(fc.fact).evaluate(snapshot)
                            drift[fc.fact] = {"passed": resultado_metrica.passed, "details": resultado_metrica.details}
                        fila["memory_drift_json"] = json.dumps(drift, ensure_ascii=False)
                filas.append(fila)
                print(f"    turno {turno.turn_index}/20 -> status={resultado['status_code']}", flush=True)


async def _ejecutar_experimento_adjuntos(cliente: AsyncClient, tamanos_kb: list[int], repeats: int, filas: list[dict]) -> None:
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
            resultado = await _un_turno(cliente, session_id, _TRANSCRIPT_ADJUNTOS, ProjectType.WEB_SAAS, files=files)
            fila = _fila_base(_ESCENARIO_ADJUNTOS_ID, repeat_index, tamano_kb, 1, resultado)
            if resultado["status_code"] == 200:
                _rellenar_desde_observation(fila, resultado["body"].get("observation") or {})
            filas.append(fila)
            print(f"[adjuntos] size={tamano_kb}KB repeat={repeat_index}/{repeats} -> status={resultado['status_code']}", flush=True)


async def main() -> None:
    args = _parse_args()
    ids_escenarios = args.scenarios.split(",")
    escenarios = [e for e in SCENARIOS if e.id in ids_escenarios]
    tamanos_kb = [int(t) for t in args.attachment_sizes.split(",")]

    filas: list[dict] = []
    inicio = time.monotonic()
    async with await _cliente(args.http) as cliente:
        await _ejecutar_experimento_turnos(cliente, escenarios, args.repeats, in_process=args.http is None, filas=filas)
        await _ejecutar_experimento_adjuntos(cliente, tamanos_kb, args.repeats, filas=filas)
    duracion_s = time.monotonic() - inicio

    ruta_salida = Path(args.output)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with ruta_salida.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=_CSV_FIELDNAMES)
        writer.writeheader()
        writer.writerows(filas)

    print(f"\n{len(filas)} filas escritas en {ruta_salida} ({duracion_s:.0f}s totales)")


if __name__ == "__main__":
    asyncio.run(main())
