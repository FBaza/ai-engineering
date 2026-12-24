"""Genera los PDFs sinteticos de tamanos calibrados del Bloque 3 (Sesion 6, D-059).

No se anade `reportlab` ni `fpdf2` como dependencia nueva: `pymupdf` (ya
dependencia del proyecto, usada para EXTRAER texto en app/services/attachments.py)
tambien puede CREAR paginas con texto, asi que se reutiliza aqui.

Deterministico: mismo contenido Lorem Ipsum repetido, se crece en numero de
paginas hasta superar el tamano objetivo en disco. No se comitean los
ficheros .pdf resultantes (ver DECISIONS.md D-059): este script los
regenera bajo demanda, los corre evals/stress/run.py antes de cada ejecucion.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

_PARRAFO = (
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor "
    "incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud "
    "exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. Duis aute "
    "irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla "
    "pariatur. Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia "
    "deserunt mollit anim id est laborum.\n\n"
)

# Tamanos de fichero objetivo, en KB (0 KB = ausencia de adjunto, no genera
# fichero - se maneja aparte en evals/stress/run.py).
TAMANOS_OBJETIVO_KB: dict[str, int] = {
    "attach_5kb.pdf": 5,
    "attach_20kb.pdf": 20,
    "attach_50kb.pdf": 50,
    "attach_100kb.pdf": 100,
}

_DIR_FIXTURES = Path(__file__).parent
_PARRAFOS_POR_PAGINA = 6  # cabe comodo en una pagina A4 a fontsize 10
_MAX_PAGINAS = 300  # tope de seguridad: nunca debería hacer falta para 100 KB


def _generar_pdf(nombre: str, tamano_objetivo_kb: int) -> Path:
    ruta = _DIR_FIXTURES / nombre
    texto_pagina = _PARRAFO * _PARRAFOS_POR_PAGINA
    paginas = 1

    while True:
        documento = pymupdf.open()
        for _ in range(paginas):
            pagina = documento.new_page()
            margen = 36
            rect = pymupdf.Rect(margen, margen, pagina.rect.width - margen, pagina.rect.height - margen)
            pagina.insert_textbox(rect, texto_pagina, fontsize=10, fontname="helv")
        documento.save(ruta)
        documento.close()

        tamano_actual_kb = ruta.stat().st_size / 1024
        if tamano_actual_kb >= tamano_objetivo_kb or paginas >= _MAX_PAGINAS:
            break
        paginas += 1

    return ruta


def generar_todos() -> list[Path]:
    """Genera (o regenera) los 4 PDFs sinteticos. Devuelve las rutas creadas."""
    return [_generar_pdf(nombre, kb) for nombre, kb in TAMANOS_OBJETIVO_KB.items()]


if __name__ == "__main__":
    for ruta in generar_todos():
        print(f"{ruta.name}: {ruta.stat().st_size / 1024:.1f} KB")
