"""La prueba con documentos del segundo stress test, con un modelo simulado: sin coste."""

import asyncio
import csv
import sys
from pathlib import Path

import pytest

from app.services import llm_wrapper
from app.services.attachments import _construir_bloque
from evals.stress import documentos


PAGINAS_QUE_NO_CABEN = 50  # se leen unas 22; las del PDF real de 100 KB tardan mucho en generarse


def _modelo(mensajes, max_tokens, proveedor_preferido=None, response_format=None) -> dict:
    """Repite los programas que ve en el ultimo mensaje; de las versiones solo recuerda una."""
    memoria = mensajes[0]["role"] != "system"
    ultimo = mensajes[-1]["content"]
    texto = "{}" if memoria else "Zafiro usa la 7,4." if "que version" in ultimo else " ".join(p for p in documentos.PROGRAMAS.values() if p in ultimo)
    return {
        "estimation": texto or "Sin datos", "model": "m", "provider": "p", "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.001,
        "latency_ms": 1.0, "finish_reason": "stop", "fallback_used": False,
    }


def test_el_pdf_lleva_los_datos_y_el_recorte_deja_fuera_los_ultimos() -> None:
    corto = _construir_bloque([("a.pdf", documentos.pdf_con_datos(3))])
    assert documentos.datos_en(corto.texto, documentos.PROGRAMAS) == list(documentos.POSICIONES) == documentos.datos_en(corto.texto, documentos.VERSIONES)
    largo = _construir_bloque([("a.pdf", documentos.pdf_con_datos(PAGINAS_QUE_NO_CABEN))])
    assert largo.recortado and documentos.datos_en(largo.texto, documentos.PROGRAMAS) == ["principio"]


@pytest.mark.parametrize(("tope", "filas_esperadas"), [("1", 9), ("0.008", 4)], ids=["entera", "se para en el tope"])
def test_la_prueba_entera_anota_lo_leido_y_lo_contestado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tope: str, filas_esperadas: int) -> None:
    monkeypatch.setattr(llm_wrapper, "generar_respuesta_chat", _modelo)
    monkeypatch.setattr(documentos, "_paginas", lambda: {5: 3, 20: 5, 100: PAGINAS_QUE_NO_CABEN})
    salida = tmp_path / "r.csv"
    monkeypatch.setattr(sys, "argv", ["documentos", "--output", str(salida), "--repeats", "1", "--max-cost", tope])
    asyncio.run(documentos.main())
    with salida.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == filas_esperadas and {f["http_status"] for f in filas} == {"200"}
    primeros = {f["attachment_size_kb"]: f for f in filas if f["turn_index"] == "1"}
    assert primeros["5"]["facts_read"] == primeros["5"]["facts_in_answer"] == "principio medio final"
    assert primeros["100"]["facts_read"] == primeros["100"]["facts_in_answer"] == "principio" and primeros["100"]["attachments_truncated"] == "True"
    assert float(primeros["5"]["total_cost_usd"]) == pytest.approx(0.002)  # con la llamada de memoria
    assert all(f["facts_in_answer"] == "principio" for f in filas if f["turn_index"] == "3")
