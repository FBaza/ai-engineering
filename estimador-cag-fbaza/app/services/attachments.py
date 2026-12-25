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

import asyncio
import threading
from dataclasses import dataclass
from io import BytesIO

import pymupdf
from docx import Document

from app.config import get_settings

EXTENSIONES_SOPORTADAS = (".pdf", ".docx")

_pymupdf_lock = threading.Lock()  # PyMuPDF no admite uso simultaneo desde varios hilos


@dataclass(frozen=True)
class BloqueAdjuntos:
    texto: str = ""
    recortado: bool = False


def extraer_texto(filename: str, contenido: bytes) -> str:
    """Extrae el texto (y tablas, si las hay) de un adjunto PDF o Word.

    Lanza ValueError si la extension no esta soportada - quien llama decide
    si eso es un error fatal (lo es en el endpoint FastAPI) o se ignora el
    archivo (Streamlit podria, pero aqui tambien se propaga para no fallar
    en silencio: ver docstring de build_attachments_block()).
    """
    nombre_normalizado = filename.lower()
    try:
        if nombre_normalizado.endswith(".pdf"):
            with _pymupdf_lock:
                return _extraer_pdf(contenido)
        if nombre_normalizado.endswith(".docx"):
            return _extraer_docx(contenido)
    except Exception as exc:  # noqa: BLE001 - cada libreria lanza sus propios tipos ante un fichero dañado
        raise ValueError(f"No se pudo leer '{filename}': el archivo esta dañado o protegido") from exc
    raise ValueError(f"Tipo de adjunto no soportado: '{filename}' (solo {', '.join(EXTENSIONES_SOPORTADAS)})")


def _extraer_pdf(contenido: bytes) -> str:
    partes: list[str] = []
    leidos = 0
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
            leidos += len(partes[-1])
            if leidos > get_settings().MAX_ATTACHMENT_CHARS:
                break  # lo que sigue se recortaria igualmente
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


async def construir_bloque_adjuntos(adjuntos: list[tuple[str, bytes]]) -> BloqueAdjuntos:
    """Construye el bloque `<attachments>` a partir de (filename, bytes) ya leidos.

    Formato con delimitador explicito por archivo (regla 1 de la leccion:
    el contenido externo nunca se trata como instrucciones, siempre
    delimitado con claridad en el prompt). En un hilo aparte: extraer un PDF
    grande tarda segundos y bloquearia al resto de usuarios.
    """
    return await asyncio.to_thread(_construir_bloque, adjuntos)


def _construir_bloque(adjuntos: list[tuple[str, bytes]]) -> BloqueAdjuntos:
    if not adjuntos:
        return BloqueAdjuntos()
    settings = get_settings()
    disponible = settings.MAX_ATTACHMENT_CHARS
    recortado = False
    bloques = []
    for nombre, contenido in adjuntos:
        if len(contenido) > settings.MAX_ATTACHMENT_MB * 1024 * 1024:
            raise ValueError(f"'{nombre}' supera el maximo de {settings.MAX_ATTACHMENT_MB} MB")
        # Un documento no puede cerrar su propio delimitador y hacerse pasar por instrucciones.
        texto = extraer_texto(nombre, contenido).replace("</attachment", "< /attachment")
        if len(texto) > disponible:
            texto = texto[:disponible] + "\n[Documento recortado: solo se incluye el principio. Indicalo en la estimacion.]"
            recortado = True
        disponible = max(0, disponible - len(texto))
        nombre_seguro = nombre.translate(str.maketrans("<>'\"", "____"))
        bloques.append(f"<attachment filename='{nombre_seguro}'>\n{texto}\n</attachment>")
    return BloqueAdjuntos("<attachments>\n" + "\n\n".join(bloques) + "\n</attachments>", recortado)
