"""Usa el estimador lo que lee en los documentos? Prueba adicional del segundo stress test.

Los PDF de `fixtures/build_pdfs.py` son texto de relleno: sirven para medir tiempo y coste, pero no
hay ningun dato que recordar. Aqui se esconden dos datos al principio, en medio y al final:

- el programa con el que hay que conectarse, que se pide en el mensaje que lleva el PDF;
- la version de ese programa, que se pide dos mensajes despues, cuando el PDF ya no esta en el historial.

`leidos` son los datos que caben en lo que el programa lee (MAX_ATTACHMENT_CHARS); el resto no llega
al modelo. Se comprueba con texto exacto, sin otro modelo. Criterios en PROTOCOLO.md.

    uv run python -m evals.stress.documentos --max-cost 0.42 --output evals/stress/results_v2_documentos.csv
"""

from __future__ import annotations

import argparse
import asyncio
import csv
from pathlib import Path

import pymupdf

from app.prompts.loader import DEFAULT_PROMPT_VERSION
from app.schemas.estimation import ProjectType
from app.services.attachments import _construir_bloque
from evals.stress import run
from evals.stress.fixtures.build_pdfs import _PARRAFO, _PARRAFOS_POR_PAGINA, TAMANOS_OBJETIVO_KB, generar_todos

POSICIONES = ("principio", "medio", "final")
PROGRAMAS = {"principio": "Zafiro", "medio": "Turmalina", "final": "Obsidiana"}
VERSIONES = {"principio": "7.4", "medio": "3.9", "final": "5.2"}
TAMANOS_KB = (5, 20, 100)
MENSAJES = {
    1: "Backend para gestionar pedidos de una tienda online. Adjunto la especificacion completa del cliente. "
    "Estimalo y dime con que programas externos hay que conectarse.",
    2: "El equipo sera de 2 desarrolladores.",
    3: "Segun la especificacion, que version de cada programa externo usa el cliente?",
}
CAMPOS = [
    "repeat_index", "attachment_size_kb", "turn_index", "http_status", "error", "attachments_total_chars", "attachments_truncated",
    "tokens_in", "tokens_out", "cost_usd", "latency_ms", "total_cost_usd", "total_latency_ms", "main_finish_reason",
    "facts_read", "facts_in_answer", "prompt_version", "answer",
]


def pdf_con_datos(paginas: int) -> bytes:
    """El mismo relleno que los PDF del test, con un requisito en la primera pagina, la del medio y la ultima."""
    donde = {0: "principio", paginas // 2: "medio", paginas - 1: "final"}
    assert len(donde) == 3, "hacen falta al menos tres paginas"
    documento = pymupdf.open()
    for numero in range(paginas):
        relleno = _PARRAFO * _PARRAFOS_POR_PAGINA
        if posicion := donde.get(numero):
            requisito = (
                f"Requisito del cliente: la aplicacion se conecta con el programa {PROGRAMAS[posicion]}. "
                f"El cliente usa la version {VERSIONES[posicion]} de {PROGRAMAS[posicion]}.\n\n"
            )
            relleno = _PARRAFO * (_PARRAFOS_POR_PAGINA - 1)
            relleno = relleno + requisito if posicion == "final" else requisito + relleno
        pagina = documento.new_page()
        sobra = pagina.insert_textbox(pymupdf.Rect(36, 36, pagina.rect.width - 36, pagina.rect.height - 36), relleno, fontsize=10, fontname="helv")
        assert sobra >= 0, "el texto no cabe en la pagina"
    return documento.tobytes()


def _paginas() -> dict[int, int]:
    """Las mismas paginas que los PDF del test."""
    paginas = {}
    for kb, ruta in zip(TAMANOS_OBJETIVO_KB.values(), generar_todos()):
        with pymupdf.open(ruta) as documento:
            paginas[kb] = len(documento)
    return paginas


def datos_en(texto: str, datos: dict[str, str]) -> list[str]:
    normal = texto.lower().replace(",", ".")
    return [p for p in POSICIONES if datos[p].lower() in normal]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-cost", type=float, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if Path(args.output).exists():
        parser.error(f"{args.output} ya existe: es una medicion anterior")
    paginas = _paginas()
    pdfs = {kb: pdf_con_datos(paginas[kb]) for kb in TAMANOS_KB}
    leidos = {kb: datos_en(_construir_bloque([("especificacion.pdf", pdf)]).texto, PROGRAMAS) for kb, pdf in pdfs.items()}
    run._instalar_espia(args.max_cost)

    with open(args.output, "w", newline="", encoding="utf-8") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=CAMPOS)
        escritor.writeheader()
        async with await run._cliente(None) as cliente:
            try:
                for ronda in range(1, args.repeats + 1):  # por rondas: si se alcanza el tope, todos los tamanos pierden lo mismo
                    sesiones = {kb: await run._crear_sesion(cliente) for kb in TAMANOS_KB}
                    for turno, mensaje in MENSAJES.items():
                        for kb in TAMANOS_KB:
                            archivos = {"attachments": ("especificacion.pdf", pdfs[kb], "application/pdf")} if turno == 1 else None
                            resultado = await run._un_turno(
                                cliente, sesiones[kb], mensaje, ProjectType.WEB_SAAS, files=archivos, memoria="llm_extractor",
                                prompt_version=DEFAULT_PROMPT_VERSION,
                            )
                            cuerpo = resultado["body"]
                            observacion = cuerpo.get("observation") or {}
                            fila = {c: observacion.get(c, "") for c in CAMPOS}
                            run._rellenar_desde_llamadas(llamadas := {})
                            fila |= {c: llamadas.get(c, "") for c in ("total_cost_usd", "total_latency_ms", "main_finish_reason")}
                            respuesta = cuerpo.get("text") or ""
                            fila |= {
                                "repeat_index": ronda, "attachment_size_kb": kb, "turn_index": turno, "http_status": resultado["status_code"],
                                "error": resultado["error"] or "", "attachments_truncated": cuerpo.get("attachments_truncated", ""),
                                "facts_read": " ".join(leidos[kb]), "prompt_version": DEFAULT_PROMPT_VERSION, "answer": respuesta,
                                "facts_in_answer": "" if turno == 2 else " ".join(datos_en(respuesta, PROGRAMAS if turno == 1 else VERSIONES)),
                            }
                            escritor.writerow(fila)
                            fichero.flush()
                            print(f"ronda {ronda} {kb} KB mensaje {turno}: leidos [{fila['facts_read']}] en la respuesta [{fila['facts_in_answer']}]", flush=True)
            except run.TopeDeGastoAlcanzado as exc:
                print(f"PARADO por tope de gasto: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
