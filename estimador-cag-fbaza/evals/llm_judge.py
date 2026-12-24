"""Juez LLM opcional (Familia 3 de la leccion, D-056/D-057): DeepEval GEval
sobre Haiku, no sobre el modelo por defecto de DeepEval (OpenAI - este
proyecto no tiene credito en esa cuenta, ver D-032).

POR QUE `AnthropicModel` DE DEEPEVAL Y NO UN ADAPTADOR PROPIO VIA LITELLM
D-056 preveia construir un adaptador `DeepEvalBaseLLM` propio que llamara a
litellm. Al construirlo se encontro que `deepeval.models.AnthropicModel` ya
cubre exactamente esto de forma nativa (usa el SDK `anthropic`, ya
dependencia de este proyecto) - verificado con una llamada real
(`AnthropicModel(model="claude-haiku-4-5").generate(...)` devuelve
`(texto, coste)`). Reescribir esa integracion a mano habria sido trabajo
redundante sin ningun beneficio: no necesitamos el logging/fallback/cache
del wrapper propio (llm_wrapper.py) para el juez, que es un rol de
evaluacion aislado, no de negocio. Ver DECISIONS.md D-057.
"""

from __future__ import annotations

from functools import lru_cache

from deepeval import assert_test
from deepeval.metrics import GEval
from deepeval.models import AnthropicModel
from deepeval.test_case import LLMTestCase, SingleTurnParams

from app.config import get_settings
from evals.dataset import GoldenCase

JUEZ_MODELO = "claude-haiku-4-5"


@lru_cache
def _modelo_juez() -> AnthropicModel:
    settings = get_settings()
    return AnthropicModel(model=JUEZ_MODELO, api_key=settings.ANTHROPIC_API_KEY)


def construir_scope_coherence_metric() -> GEval:
    """Mismo criterio y threshold que el ejemplo de la leccion (0.7): evalua si
    los componentes/riesgos de la salida son coherentes con el alcance
    descrito en la transcripcion, penalizando los que no lo son."""
    return GEval(
        name="ScopeCoherence",
        criteria=(
            "Evalua si los componentes, riesgos o recomendaciones de la salida son coherentes con el alcance del "
            "proyecto descrito en la transcripcion de entrada. Penaliza una salida que mencione componentes o "
            "riesgos no implicados por la entrada, o que ignore componentes claramente pedidos en ella. Si la "
            "entrada es ambigua o contiene contradicciones, una salida coherente es la que reconoce esa ambiguedad "
            "en vez de inventar certeza que la entrada no da."
        ),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        threshold=0.7,
        model=_modelo_juez(),
    )


def evaluar_scope_coherence(case: GoldenCase, texto_salida: str) -> None:
    """Lanza AssertionError (via `assert_test`) si el juez puntua por debajo
    del threshold. Quien llama decide si eso hace fallar el test (ver
    tests/test_golden_dataset.py, marcado @pytest.mark.llm_judge: opcional y
    no bloqueante para la suite normal, D-056).

    IMPORTANTE: el `input` que ve el juez es EXACTAMENTE `case.transcript`,
    lo mismo que vio el Actor real - nunca se le anade `expected_risks` ni
    ninguna otra metadata del caso. Verificado en vivo (primera version de
    este modulo, corregida el mismo dia): anadir los riesgos esperados al
    input hacia que el juez penalizara al sistema por "no discutir
    explicitamente" una lista que el sistema real JAMAS recibio como
    entrada - un criterio injusto, no una propiedad real del sistema (ver
    DECISIONS.md D-057)."""
    test_case = LLMTestCase(
        input=case.transcript,
        actual_output=texto_salida,
    )
    assert_test(test_case, [construir_scope_coherence_metric()])
