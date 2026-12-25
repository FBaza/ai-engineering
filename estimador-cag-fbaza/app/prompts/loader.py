"""Carga y renderiza las plantillas Jinja2 de prompts, versionadas por carpeta.

QUE PROBLEMA RESUELVE
Antes (Sesion 2-3), el system prompt era un f-string dentro de
llm_service.py: cualquier cambio de redaccion obligaba a tocar codigo y
desplegar, y no habia forma de comparar dos redacciones a la vez. Aqui el
prompt vive en archivos `.j2` versionados (`estimation/v1/`,
`estimation/v2/`...), y este modulo solo sabe "coger la version X y
rellenarla con los datos de esta peticion". Cambiar de v1 a v2 es cambiar
un parametro, no tocar codigo.

Ver la leccion de plantillas de prompts de la Sesion 4
(material-lidr/plataforma/sesion-04/02-que-son-las-plantillas-de-prompts-apunte.md).
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.logging_config import get_logger
from app.schemas.estimation import EstimationRequest
from app.sessions import ProjectMetadata

logger = get_logger(componente="prompt_loader")

_PROMPTS_DIR = Path(__file__).parent / "estimation"
_TIER_PROMPTS_DIR = Path(__file__).parent / "tier"
_TIER_SHARED_DIR = _PROMPTS_DIR / "v1"  # reutiliza examples.j2 y user.j2 de v1 (ver _entorno_tier())


def versiones_disponibles() -> list[str]:
    return sorted(p.name for p in _PROMPTS_DIR.iterdir() if p.is_dir())


@lru_cache
def _entorno(version: str) -> Environment:
    """Un Environment de Jinja2 por version de prompt, creado una sola vez.

    FileSystemLoader busca los `.j2` SOLO dentro de la carpeta de esa
    version: asi `{% include "examples.j2" %}` en `system.j2` siempre
    encuentra el `examples.j2` de la MISMA version, nunca el de otra.

    StrictUndefined: si una plantilla referencia una variable que no se le
    paso en el contexto (p. ej. un typo entre el nombre en el `.j2` y el
    nombre real), Jinja2 lanza un error en el momento de renderizar en vez
    de escribir un hueco en blanco en el prompt sin que nadie lo note.
    """
    carpeta_version = _PROMPTS_DIR / version
    # Lista cerrada, no is_dir(): la version llega del cliente y '..' tambien es una carpeta.
    if version not in versiones_disponibles():
        raise ValueError(f"No existe esa version de prompt. Disponibles: {', '.join(versiones_disponibles())}")
    return Environment(
        loader=FileSystemLoader(str(carpeta_version)),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )


def render_estimation_prompt(
    request: EstimationRequest, version: str = "v1", project_metadata: ProjectMetadata | None = None
) -> tuple[str, str]:
    """Renderiza el system y el user prompt de una peticion de estimacion.

    Devuelve `(system, user)`, listos para mandar al wrapper
    (app/services/llm_wrapper.py) como DOS mensajes separados, no
    concatenados en uno. Cambiar la version (`v1` -> `v2`...) es cambiar
    el parametro `version`; el resto del codigo que llama a esta funcion
    no cambia.

    `project_metadata` (Sesion 5, opcional): si se aporta, el system prompt
    incluye un bloque `<project_metadata>` con los hechos conocidos del
    proyecto en curso (ver app/sessions.py). Se regenera en CADA llamada a
    partir del valor actual, nunca se cachea entre turnos: asi, aunque el
    turno donde se mencionó un hecho haya caído fuera de la ventana
    deslizante del historial, el hecho sigue presente en el prompt.
    """
    entorno = _entorno(version)
    contexto = {"request": request, "project_metadata": project_metadata}
    system = entorno.get_template("system.j2").render(**contexto)
    user = entorno.get_template("user.j2").render(**contexto)

    # Hash del contenido RENDERIZADO (no de la plantilla en disco): cambia
    # si cambia cualquier campo de la peticion, lo que permite distinguir en
    # logs/depuracion dos renders de la misma version que dieron prompts
    # distintos (p. ej. por output_format), sin tener que volcar el prompt
    # entero al log en cada llamada.
    huella = hashlib.sha256((system + "\n" + user).encode()).hexdigest()[:12]
    logger.info("prompt_rendered", prompt_version=version, content_hash=huella)

    return system, user


@lru_cache
def _entorno_tier() -> Environment:
    """Entorno Jinja2 de los prompts por tier (Sesion 5, L3, D-047).

    Busca plantillas en DOS carpetas, en este orden: `tier/` primero,
    `estimation/v1/` despues (`FileSystemLoader` acepta una lista de rutas).
    Esto permite que los templates de tier reutilicen `examples.j2` y
    `user.j2` de v1 sin duplicarlos - la propia leccion destaca la
    disciplina de parciales compartidos via `include` como la primera cosa
    que se rompe cuando un equipo se apresura.
    """
    return Environment(
        loader=FileSystemLoader([str(_TIER_PROMPTS_DIR), str(_TIER_SHARED_DIR)]),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )


def render_tier_prompt(tier: str, request, project_metadata: ProjectMetadata | None = None) -> tuple[str, str]:
    """Renderiza el system (especifico del tier) y el user (reusa v1/user.j2) de una peticion tiered.

    `tier`: "developer" | "pm" | "executive" (ver app/schemas/tier.py,
    TIER_CONFIG). `request` es un TieredEstimationRequest (mismos nombres de
    atributo que EstimationRequest - description, project_type,
    reference_projects - que es todo lo que necesita v1/user.j2; se tipa de
    forma laxa aqui para no crear un import circular con app.schemas.tier).
    """
    from app.schemas.tier import TIER_CONFIG  # import diferido: evita ciclo con app.schemas.tier

    config = TIER_CONFIG.get(tier)
    if config is None:
        raise ValueError(f"Tier desconocido: '{tier}'")

    entorno = _entorno_tier()
    contexto = {"request": request, "project_metadata": project_metadata}
    system = entorno.get_template(config["template"]).render(**contexto)
    user = entorno.get_template("user.j2").render(**contexto)

    huella = hashlib.sha256((system + "\n" + user).encode()).hexdigest()[:12]
    logger.info("tier_prompt_rendered", tier=tier, content_hash=huella)

    return system, user
