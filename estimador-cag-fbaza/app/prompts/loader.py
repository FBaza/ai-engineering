"""Unico punto donde el codigo toca las plantillas de prompts (norma P3 de NORMAS.md).

    app/prompts/<caso de uso>/<version>/<plantilla>.j2

Un caso de uso solo tiene carpeta para las versiones en las que cambio: al pedir
v3, cada caso usa su version mas alta que no pase de v3. Asi una mejora en v4
nunca altera lo que recibe el modelo con v3.

Las versiones cerradas no se editan: tests/test_normas.py comprueba su huella
(evals/versiones_prompt.json). Un cambio va siempre en una version nueva.
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.estimaciones import REGLA_DURACION
from app.logging_config import get_logger
from app.schemas.estimation import EstimationRequest
from app.sessions import ProjectMetadata

logger = get_logger(componente="prompt_loader")

DEFAULT_PROMPT_VERSION = "v3"

_PROMPTS_DIR = Path(__file__).parent
_COMPARTIDAS = "shared"


def _versiones(caso: str) -> list[str]:
    return sorted((p.name for p in (_PROMPTS_DIR / caso).iterdir() if p.is_dir()), key=lambda v: int(v[1:]))


def versiones_disponibles() -> list[str]:
    return _versiones("estimation")


def _hasta(caso: str, version: str) -> list[str]:
    """Versiones de `caso` que no pasan de `version`, de la mas alta a la mas baja."""
    # Lista cerrada: la version llega del cliente y podria ser '..'.
    if version not in versiones_disponibles():
        raise ValueError(f"No existe esa version de prompt. Disponibles: {', '.join(versiones_disponibles())}")
    return [v for v in reversed(_versiones(caso)) if int(v[1:]) <= int(version[1:])]


@lru_cache
def _entorno(caso: str, version: str) -> Environment:
    propia = _hasta(caso, version)[0]
    carpetas = [_PROMPTS_DIR / caso / propia]
    if caso == "tier":  # comparte examples.j2 y user.j2 con la estimacion de su misma version
        carpetas.append(_PROMPTS_DIR / "estimation" / propia)
    carpetas += [_PROMPTS_DIR / _COMPARTIDAS / v for v in _hasta(_COMPARTIDAS, version)]
    entorno = Environment(
        loader=FileSystemLoader([str(c) for c in carpetas]),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,  # una variable que falta da error, no un hueco en blanco
    )
    entorno.globals["regla"] = REGLA_DURACION
    return entorno


def existe(caso: str, plantilla: str, version: str) -> bool:
    return (_PROMPTS_DIR / caso / _hasta(caso, version)[0] / plantilla).exists()


def render(caso: str, plantilla: str, version: str, **contexto: object) -> str:
    return _entorno(caso, version).get_template(plantilla).render(**contexto)


@lru_cache
def _admite_adjuntos(caso: str, version: str) -> bool:
    entorno = _entorno(caso, version)
    return "attachments_text" in entorno.loader.get_source(entorno, "user.j2")[0]


def _render_par(caso: str, plantilla_system: str, version: str, request, **contexto: object) -> tuple[str, str]:
    if request.attachments_text and not _admite_adjuntos(caso, version):
        # v1 y v2 se cerraron cuando los adjuntos se unian a la descripcion antes de llegar aqui.
        request = request.model_copy(update={"description": f"{request.description}\n\n{request.attachments_text}"})
    system = render(caso, plantilla_system, version, request=request, **contexto)
    user = render(caso, "user.j2", version, request=request, **contexto)
    # Huella del texto ya renderizado: distingue dos prompts en el log sin volcarlos.
    huella = hashlib.sha256((system + "\n" + user).encode()).hexdigest()[:12]
    logger.info("prompt_rendered", caso=caso, plantilla=plantilla_system, prompt_version=version, content_hash=huella)
    return system, user


def render_estimation_prompt(
    request: EstimationRequest, version: str = DEFAULT_PROMPT_VERSION, project_metadata: ProjectMetadata | None = None
) -> tuple[str, str]:
    """(system, user) de una estimacion. Van en mensajes separados, nunca concatenados.

    `project_metadata` se vuelve a renderizar en cada turno: un hecho sigue presente
    aunque el mensaje donde se dijo haya salido de la ventana del historial.
    """
    return _render_par("estimation", "system.j2", version, request, project_metadata=project_metadata)


def render_tier_prompt(
    tier: str,
    request,
    version: str = DEFAULT_PROMPT_VERSION,
    project_metadata: ProjectMetadata | None = None,
    versiones: dict | None = None,
) -> tuple[str, str]:
    """(system, user) de una vista por perfil. `versiones`: la estimacion vigente (solo la usa v4)."""
    from app.schemas.tier import TIER_CONFIG  # import diferido: evita ciclo con app.schemas.tier

    if tier not in TIER_CONFIG:
        raise ValueError(f"Tier desconocido: '{tier}'")
    return _render_par("tier", TIER_CONFIG[tier]["template"], version, request, project_metadata=project_metadata, versiones=versiones)
