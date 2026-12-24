"""Framework de evals propio (Fase 0, D-055/D-056): golden dataset + metricas
deterministas + juez LLM opcional (DeepEval/GEval), integrado en pytest.

Ver DECISIONS.md D-055/D-056/D-057 para el razonamiento completo. Este
paquete NO es un CLI aparte (a diferencia de evals/run.py del profesor,
ver D-056): los casos del golden dataset se consumen como tests
parametrizados en tests/test_golden_dataset.py, bajo @pytest.mark.eval.
"""
