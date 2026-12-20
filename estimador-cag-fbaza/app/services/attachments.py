"""Extraccion de texto de adjuntos (PDF/Word) - Sesion 5, Camino B.

CAMINO B, NO CAMINO A (ver DECISIONS.md D-043)
El enunciado ofrece dos caminos: subir el archivo directamente al LLM
multimodal (Camino A) o extraer el texto en este servicio y mandarlo como
parte del prompt (Camino B). Se elige B porque el wrapper de proveedores
(llm_wrapper.py) tiene fallback real entre Anthropic/OpenAI desde la Sesion
3: un `file_id` subido a la Files API de un proveedor no sirve para el otro,
asi que A complicaria esa logica de fallback ya construida. B extrae el
texto una sola vez y ese texto viaja igual a cualquier proveedor.

LIMITACION ACEPTADA (documentada tambien en el README)
Los diagramas y graficos del documento NO se capturan por este camino: solo
se extrae texto (y, para PDF, tablas via PyMuPDF). Si en el futuro hace
falta soporte real de contenido visual, valorar Docling/MarkItDown (ver
BACKLOG.md) - no se hace hoy por el plazo de entrega y por no anadir una
dependencia de un servicio externo nuevo.

POR QUE PyMuPDF Y NO pypdf
`pypdf` extrae solo texto plano por posicion: las tablas pierden la
estructura de filas/columnas. `PyMuPDF` (paquete `pymupdf`, antes importado
como `fitz` - ver el aviso de deprecacion del propio paquete) trae un
extractor de tablas dedicado (`page.find_tables()`) que reconstruye
filas/columnas de forma razonable, volcadas aqui a una tabla Markdown.
"""

from io import BytesIO

import pymupdf
from docx import Document

EXTENSIONES_SOPORTADAS = (".pdf", ".docx")


def extraer_texto(filename: str, contenido: bytes) -> str:
    """Extrae el texto (y tablas, si las hay) de un adjunto PDF o Word.

    Lanza ValueError si la extension no esta soportada - quien llama decide
    si eso es un error fatal (lo es en el endpoint FastAPI) o se ignora el
    archivo (Streamlit podria, pero aqui tambien se propaga para no fallar
    en silencio: ver docstring de build_attachments_block()).
    """
    nombre_normalizado = filename.lower()
    if nombre_normalizado.endswith(".pdf"):
        return _extraer_pdf(contenido)
    if nombre_normalizado.endswith(".docx"):
        return _extraer_docx(contenido)
    raise ValueError(f"Tipo de adjunto no soportado: '{filename}' (solo {', '.join(EXTENSIONES_SOPORTADAS)})")


def _extraer_pdf(contenido: bytes) -> str:
    partes: list[str] = []
    with pymupdf.open(stream=contenido, filetype="pdf") as documento:
        for numero_pagina, pagina in enumerate(documento, start=1):
            texto = pagina.get_text().strip()
            bloque_pagina = [f"--- Page {numero_pagina} ---"]
            if texto:
                bloque_pagina.append(texto)

            # Tablas detectadas en la pagina (si las hay), volcadas a Markdown.
            # find_tables() puede no encontrar nada (pagina sin tablas): en
            # ese caso simplemente no se anade nada extra.
            for tabla in pagina.find_tables().tables:
                filas = tabla.extract()
                if not filas:
                    continue
                bloque_pagina.append(_tabla_a_markdown(filas))

            partes.append("\n".join(bloque_pagina))
    return "\n\n".join(partes)


def _tabla_a_markdown(filas: list[list[str | None]]) -> str:
    def _fila_md(celdas: list[str | None]) -> str:
        return "| " + " | ".join((celda or "").strip().replace("\n", " ") for celda in celdas) + " |"

    cabecera = filas[0]
    lineas = [_fila_md(cabecera), "| " + " | ".join("---" for _ in cabecera) + " |"]
    lineas.extend(_fila_md(fila) for fila in filas[1:])
    return "\n".join(lineas)


def _extraer_docx(contenido: bytes) -> str:
    documento = Document(BytesIO(contenido))
    partes = [parrafo.text for parrafo in documento.paragraphs if parrafo.text.strip()]
    for tabla in documento.tables:
        filas = [[celda.text for celda in fila.cells] for fila in tabla.rows]
        if filas:
            partes.append(_tabla_a_markdown(filas))
    return "\n".join(partes)


async def construir_bloque_adjuntos(adjuntos: list[tuple[str, bytes]]) -> str:
    """Construye el bloque `<attachments>` a partir de (filename, bytes) ya leidos.

    Formato con delimitador explicito por archivo (regla 1 de la leccion:
    el contenido externo nunca se trata como instrucciones, siempre
    delimitado con claridad en el prompt).
    """
    if not adjuntos:
        return ""
    bloques = [f"<attachment filename='{nombre}'>\n{extraer_texto(nombre, contenido)}\n</attachment>" for nombre, contenido in adjuntos]
    return "<attachments>\n" + "\n\n".join(bloques) + "\n</attachments>"
