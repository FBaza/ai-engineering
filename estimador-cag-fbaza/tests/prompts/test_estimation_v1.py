"""Tests de la plantilla de prompt de estimacion v1 (app/prompts/estimation/v1/).

Son tests del TEMPLATE (Jinja2), no del modelo: no llaman a ningun LLM ni a
la red, corren en milisegundos. Verifican que el render produce el texto
correcto segun los campos de `EstimationRequest` - ver la Parte 4 del
enunciado de la Sesion 4 y su documento de niveles.
"""

import pytest

from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import DetailLevel, EstimationRequest, OutputFormat, ProjectType, ReferenceProject

DESCRIPCION_BASE = "Necesitamos una plataforma para gestionar reservas de salas de reuniones en una oficina."


def _request(detail_level: DetailLevel, output_format: OutputFormat, description: str = DESCRIPCION_BASE) -> EstimationRequest:
    return EstimationRequest(
        description=description,
        project_type=ProjectType.INTERNAL_TOOL,
        detail_level=detail_level,
        output_format=output_format,
    )


def _bloque(texto: str, tag: str) -> str:
    """Extrae el contenido de un bloque <tag>...</tag> del system prompt.

    Los ejemplos few-shot (examples.j2) son estaticos e incluyen uno de
    cada output_format/detail_level a proposito (para dar variedad de
    referencia), asi que buscar la palabra clave en el texto COMPLETO daria
    un falso positivo. Las instrucciones condicionales que de verdad
    cambian segun la peticion viven en su propio bloque <output_format>/
    <detail_level>, antes de los ejemplos - comprobamos solo ahi.
    """
    inicio = texto.index(f"<{tag}>")
    fin = texto.index(f"</{tag}>")
    return texto[inicio:fin]


def test_user_prompt_incluye_la_descripcion_literal_en_project_description() -> None:
    descripcion = "Una descripcion muy concreta y facil de localizar en el render del template."
    request = _request(DetailLevel.MEDIUM, OutputFormat.LINE_ITEMS, description=descripcion)

    _system, user = render_estimation_prompt(request)

    assert "<project_description>" in user
    assert descripcion in user
    # La descripcion debe estar DENTRO del bloque, no solo en algun lugar del texto.
    inicio = user.index("<project_description>")
    fin = user.index("</project_description>")
    assert descripcion in user[inicio:fin]


def test_output_format_phases_table_anade_confidence_pct_y_narrative_no() -> None:
    request_tabla = _request(DetailLevel.MEDIUM, OutputFormat.PHASES_TABLE)
    request_narrativo = _request(DetailLevel.MEDIUM, OutputFormat.NARRATIVE)

    system_tabla, _user = render_estimation_prompt(request_tabla)
    system_narrativo, _user = render_estimation_prompt(request_narrativo)

    assert "confidence_pct" in _bloque(system_tabla, "output_format")
    assert "confidence_pct" not in _bloque(system_narrativo, "output_format")


def test_detail_level_detailed_anade_instruccion_de_asunciones_por_fase_y_summary_no() -> None:
    request_detallado = _request(DetailLevel.DETAILED, OutputFormat.LINE_ITEMS)
    request_resumen = _request(DetailLevel.SUMMARY, OutputFormat.LINE_ITEMS)

    system_detallado, _user = render_estimation_prompt(request_detallado)
    system_resumen, _user = render_estimation_prompt(request_resumen)

    assert "asunciones por fase" in _bloque(system_detallado, "detail_level")
    assert "asunciones por fase" not in _bloque(system_resumen, "detail_level")


def test_reference_projects_opcional_aparece_solo_si_se_aporta() -> None:
    """Bonus Nivel 2: `reference_projects` es opcional; el bloque solo aparece si se aporta."""
    request_sin = _request(DetailLevel.MEDIUM, OutputFormat.LINE_ITEMS)
    request_con = EstimationRequest(
        description=DESCRIPCION_BASE,
        project_type=ProjectType.INTERNAL_TOOL,
        detail_level=DetailLevel.MEDIUM,
        output_format=OutputFormat.LINE_ITEMS,
        reference_projects=[
            ReferenceProject(name="Intranet RRHH", summary="Portal interno de gestion de vacaciones", actual_hours=80),
        ],
    )

    _system, user_sin = render_estimation_prompt(request_sin)
    _system, user_con = render_estimation_prompt(request_con)

    assert "<reference_projects>" not in user_sin
    assert "<reference_projects>" in user_con
    assert "Intranet RRHH" in user_con
    assert "80" in user_con


def test_version_v2_usa_delimitadores_markdown_en_vez_de_xml() -> None:
    """Bonus Nivel 2: v2 es una variacion deliberada del prompt (Markdown en vez de XML)."""
    request = _request(DetailLevel.MEDIUM, OutputFormat.PHASES_TABLE, description="Descripcion de prueba para v2, con mas de veinte caracteres.")

    system_v1, user_v1 = render_estimation_prompt(request, version="v1")
    system_v2, user_v2 = render_estimation_prompt(request, version="v2")

    assert "<project_description>" in user_v1
    assert "## Project description" in user_v2
    assert "<project_description>" not in user_v2
    # El contenido de fondo (la palabra clave del formato) sigue presente en ambas versiones.
    assert "confidence_pct" in system_v1
    assert "confidence_pct" in system_v2


def test_version_inexistente_lanza_value_error() -> None:
    request = _request(DetailLevel.MEDIUM, OutputFormat.NARRATIVE)

    with pytest.raises(ValueError):
        render_estimation_prompt(request, version="v99")


def test_render_es_determinista_para_la_misma_peticion() -> None:
    """Dos renders de la misma peticion deben producir el mismo texto (sin aleatoriedad)."""
    request = _request(DetailLevel.SUMMARY, OutputFormat.NARRATIVE)

    system_1, user_1 = render_estimation_prompt(request)
    system_2, user_2 = render_estimation_prompt(request)

    assert system_1 == system_2
    assert user_1 == user_2
