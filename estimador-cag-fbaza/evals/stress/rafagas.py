"""Rafagas: varios usuarios escriben a la vez (trabajo adicional de la Sesion 6).

Cada usuario abre su sesion y todos envian el primer mensaje de `growing` en el mismo
instante. La espera se cuenta desde ese instante, asi que incluye la cola.

    uv run python -m evals.stress.rafagas --simulado 3 --output rafagas_simulado.csv   # sin coste
    uv run python -m evals.stress.rafagas --max-cost 0.30 --output rafagas_real.csv    # de pago

Sirve tambien para la version `stress-test-v1`: basta con copiar este archivo en ella.
El limite de peticiones por minuto se desactiva; con el, el servidor rechaza el resto.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import threading
import time
from contextvars import ContextVar
from pathlib import Path

if __name__ == "__main__":  # antes de importar la aplicacion, que lee la configuracion al arrancar
    os.environ["RATE_LIMIT_PER_MINUTE"] = "0"

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import llm_wrapper  # noqa: E402
from evals.stress.scenarios import SCENARIOS  # noqa: E402

_CAMPOS = ["usuarios", "usuario", "http_status", "espera_s", "modelo_s", "proveedores", "llamadas", "tokens_out", "coste_usd", "error"]
# Lo que se aparta por cada llamada en curso: con 20 a la vez, mirar solo lo ya gastado llegaria tarde.
_RESERVA_USD = {"principal": 0.007, "memoria": 0.003}

_llamadas: ContextVar[list[dict]] = ContextVar("llamadas")


class Gasto:
    def __init__(self, tope_usd: float) -> None:
        self.tope, self.gastado, self.reservado, self.agotado = tope_usd, 0.0, 0.0, False
        self._lock = threading.Lock()

    def reservar(self, usd: float) -> None:
        with self._lock:
            if self.gastado + self.reservado + usd > self.tope:
                self.agotado = True
                raise RuntimeError(f"tope de gasto: {self.gastado:.3f} USD de {self.tope:.2f}")
            self.reservado += usd

    def liberar(self, reservado: float, real: float) -> None:
        with self._lock:
            self.reservado -= reservado
            self.gastado += real


def _simulado(segundos: float):
    def responder(mensajes, *_args, **_kwargs) -> dict:
        memoria = mensajes[0]["role"] != "system"
        if not memoria:
            time.sleep(segundos)
        return {
            "estimation": "{}" if memoria else "Unas 100 horas.", "model": "simulado", "provider": "simulado", "tokens_in": 10, "tokens_out": 5,
            "cost_usd": 0.0, "latency_ms": 0.0 if memoria else segundos * 1000, "finish_reason": "stop", "fallback_used": False,
        }

    return responder


def instalar_espia(gasto: Gasto, simulado_s: float | None) -> None:
    original = llm_wrapper.generar_respuesta_chat if simulado_s is None else _simulado(simulado_s)

    def espia(mensajes, *args, **kwargs) -> dict:
        reserva = _RESERVA_USD["principal" if mensajes[0]["role"] == "system" else "memoria"]
        gasto.reservar(reserva)
        real = 0.0
        try:
            resultado = original(mensajes, *args, **kwargs)
            real = resultado["cost_usd"] or 0.0
            _llamadas.get().append(resultado)
            return resultado
        finally:
            gasto.liberar(reserva, real)

    llm_wrapper.generar_respuesta_chat = espia


async def _rafaga(cliente: AsyncClient, usuarios: int) -> list[dict]:
    escenario = next(e for e in SCENARIOS if e.id == "growing")
    sesiones = [(await cliente.post("/api/v1/sessions")).json()["session_id"] for _ in range(usuarios)]
    datos = {
        "transcript": escenario.turns[0].transcript, "project_type": escenario.project_type.value,
        "detail_level": "summary", "output_format": "narrative", "metadata_source": "heuristica",
    }
    inicio = time.perf_counter()

    async def un_usuario(numero: int, sesion: str) -> dict:
        llamadas: list[dict] = []
        _llamadas.set(llamadas)
        estado, error = None, ""
        try:
            respuesta = await cliente.post(f"/api/v1/sessions/{sesion}/estimate", data=datos)
            estado = respuesta.status_code
            error = "" if estado == 200 else respuesta.text[:300]
        except Exception as exc:  # un fallo es un resultado: se anota y no tumba la rafaga
            error = f"{type(exc).__name__}: {exc}"[:300]
        return {
            "usuarios": usuarios, "usuario": numero, "http_status": estado, "espera_s": round(time.perf_counter() - inicio, 2),
            "modelo_s": round(sum(ll["latency_ms"] for ll in llamadas) / 1000, 2),
            "proveedores": "+".join(ll["provider"] for ll in llamadas), "llamadas": len(llamadas),
            "tokens_out": sum(ll["tokens_out"] or 0 for ll in llamadas),
            "coste_usd": round(sum(ll["cost_usd"] or 0 for ll in llamadas), 6), "error": error,
        }

    return await asyncio.gather(*(un_usuario(i, s) for i, s in enumerate(sesiones, 1)))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--usuarios", default="1,5,10,20", help="Tamanos de rafaga, separados por comas")
    parser.add_argument("--simulado", type=float, default=None, metavar="SEGUNDOS", help="Modelo simulado que tarda esto: sin coste")
    parser.add_argument("--max-cost", type=float, default=0.30, help="Tope de gasto en USD")
    parser.add_argument("--output", required=True, help="CSV nuevo: no se sobrescribe una medicion anterior")
    args = parser.parse_args()
    gasto = Gasto(args.max_cost)
    instalar_espia(gasto, args.simulado)

    with Path(args.output).open("x", newline="", encoding="utf-8") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=_CAMPOS)
        escritor.writeheader()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://rafagas", timeout=None) as cliente:
            for usuarios in (int(n) for n in args.usuarios.split(",")):
                filas = await _rafaga(cliente, usuarios)
                escritor.writerows(filas)
                fichero.flush()
                esperas = sorted(f["espera_s"] for f in filas)
                print(
                    f"{usuarios} a la vez: contestados {sum(f['http_status'] == 200 for f in filas)}/{usuarios}, "
                    f"espera del primero {esperas[0]} s, del ultimo {esperas[-1]} s, gastado {gasto.gastado:.4f} USD", flush=True,
                )
                if gasto.agotado:
                    raise SystemExit("PARADO por tope de gasto")


if __name__ == "__main__":
    asyncio.run(main())
