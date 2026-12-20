"""Tests unitarios (SIN llamadas al LLM) de la heuristica de memoria y la gestion de sesiones.

A diferencia de tests/test_sessions.py (integracion real contra el LLM), estos
tests cubren logica pura: regex de la heuristica, politica de TTL y herencia de
memoria al crear una sesion nueva. Corren en milisegundos, sin necesitar clave
de API - misma filosofia que tests/prompts/test_estimation_v1.py (Familia 1,
"tests deterministas hard", ver la leccion de testing de esta sesion).
"""

from datetime import datetime, timedelta

from app.sessions import (
    ProjectMetadata,
    actualizar_metadata_heuristica,
    crear_sesion,
    obtener_sesion,
    sesion_expirada,
)


def test_heuristica_puede_olvidar_una_tecnologia_descartada_explicitamente() -> None:
    """Politica 1 ('revision explicita'): antes la heuristica solo acumulaba, nunca olvidaba."""
    metadata = ProjectMetadata(mentioned_technologies=["rails"])

    actualizada = actualizar_metadata_heuristica(
        metadata, "Ya no usamos Rails, nos pasamos a Node.", "Entendido, actualizo la estimación."
    )

    assert "rails" not in actualizada.mentioned_technologies
    assert "node" in actualizada.mentioned_technologies


def test_heuristica_no_olvida_tecnologias_sin_rechazo_explicito() -> None:
    """El caso normal (solo añadir) no debe verse afectado por el arreglo."""
    metadata = ProjectMetadata(mentioned_technologies=["rails"])

    actualizada = actualizar_metadata_heuristica(metadata, "También usamos Node para un microservicio.", "Entendido.")

    assert "rails" in actualizada.mentioned_technologies
    assert "node" in actualizada.mentioned_technologies


def test_sesion_se_marca_archivada_tras_superar_el_ttl() -> None:
    """Politica 2 ('TTL por sesion'): comprobacion perezosa al acceder via obtener_sesion()."""
    sesion = crear_sesion()
    assert sesion.archivada is False

    # Simula inactividad mas alla del TTL por defecto (24h) sin esperar de verdad.
    sesion.updated_at = datetime.utcnow() - timedelta(hours=48)

    recuperada = obtener_sesion(sesion.session_id)

    assert recuperada is not None
    assert recuperada.archivada is True
    assert sesion_expirada(recuperada) is True


def test_sesion_reciente_no_se_marca_archivada() -> None:
    sesion = crear_sesion()

    recuperada = obtener_sesion(sesion.session_id)

    assert recuperada is not None
    assert recuperada.archivada is False


def test_crear_sesion_puede_heredar_memoria_de_otra_sin_heredar_el_historial() -> None:
    vieja = crear_sesion()
    vieja.project_metadata_heuristica = ProjectMetadata(project_name="legado", mentioned_technologies=["python"])
    vieja.project_metadata_llm = ProjectMetadata(additional_facts=["presupuesto maximo 5000 euros"])
    vieja.metadata_source = "llm_extractor"
    vieja.history.add_turn("hola", "hola, dime mas")

    nueva = crear_sesion(heredar_metadata_de=vieja)

    assert nueva.session_id != vieja.session_id
    assert nueva.project_metadata_heuristica.project_name == "legado"
    assert "python" in nueva.project_metadata_heuristica.mentioned_technologies
    assert nueva.project_metadata_llm.additional_facts == ["presupuesto maximo 5000 euros"]
    assert nueva.metadata_source == "llm_extractor"
    assert len(nueva.history.turns) == 0  # el historial nunca se hereda

    # Es una copia independiente, no una referencia al mismo objeto.
    nueva.project_metadata_heuristica.project_name = "otro"
    assert vieja.project_metadata_heuristica.project_name == "legado"
