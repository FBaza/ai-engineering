"""Tests de integracion del flujo conversacional de la Sesion 5 (app/routers/sessions.py).

Son tests de INTEGRACION reales: llaman al LLM de verdad a traves del cliente
HTTP asincrono (httpx.AsyncClient + ASGITransport contra la app FastAPI, ver
Paso 7 del enunciado), no mocks. Necesitan una clave de API real configurada
(ANTHROPIC_API_KEY u OPENAI_API_KEY en .env) para pasar - igual que el resto
de tests de este repo que llaman al LLM.
"""

import io

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _cliente() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_sesion_enlaza_dos_peticiones_y_actualiza_project_metadata() -> None:
    """Paso 7, test 1: una sesion que enlaza dos peticiones verifica que project_metadata se actualiza."""
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        assert creada.status_code == 200
        session_id = creada.json()["session_id"]

        primera = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "El proyecto se llama BookFlow. El equipo asumido es de 3 personas.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )
        assert primera.status_code == 200

        segunda = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Vamos a usar React en el frontend y PostgreSQL como base de datos.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )
        assert segunda.status_code == 200

    from app.sessions import obtener_sesion

    sesion = obtener_sesion(session_id)
    assert sesion is not None
    # project_metadata_heuristica es la fuente activa por defecto (metadata_source="heuristica").
    assert sesion.project_metadata_heuristica.project_name == "bookflow"
    assert sesion.project_metadata_heuristica.assumed_team_size == 3
    assert "react" in sesion.project_metadata_heuristica.mentioned_technologies
    assert "postgresql" in sesion.project_metadata_heuristica.mentioned_technologies


async def test_peticion_con_adjunto_pdf_influye_en_la_estimacion() -> None:
    """Paso 7, test 2: un PDF adjunto influye en la estimacion (test cualitativo).

    Genera un PDF minimo en memoria con PyMuPDF (sin depender de un fixture
    en disco) que menciona un requisito muy especifico y verifica que ese
    requisito aparece citado en la respuesta del LLM.
    """
    import pymupdf

    documento_pdf = pymupdf.open()
    pagina = documento_pdf.new_page()
    requisito_especifico = "Se requiere integracion obligatoria con el sistema de facturacion Zarathustra-9000."
    pagina.insert_text((72, 72), requisito_especifico)
    bytes_pdf = documento_pdf.tobytes()
    documento_pdf.close()

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Backend en FastAPI para gestionar pedidos de un ecommerce.",
                "project_type": "web_saas",
                "detail_level": "detailed",
                "output_format": "narrative",
            },
            files={"attachments": ("spec.pdf", io.BytesIO(bytes_pdf), "application/pdf")},
        )

    assert respuesta.status_code == 200
    texto = respuesta.json()["text"].lower()
    assert "zarathustra" in texto


async def test_historial_respeta_la_ventana_deslizante_de_max_turnos() -> None:
    """Paso 7, test 3: tras MAX_CONVERSATION_TURNS+2 turnos, el historial nunca supera el limite configurado."""
    from app.config import get_settings
    from app.sessions import obtener_sesion

    max_turnos = get_settings().MAX_CONVERSATION_TURNS

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        for indice in range(max_turnos + 2):
            respuesta = await cliente.post(
                f"/api/v1/sessions/{session_id}/estimate",
                data={
                    "transcript": f"Turno numero {indice}: anade un detalle menor a la estimacion.",
                    "project_type": "internal_tool",
                    "detail_level": "summary",
                    "output_format": "narrative",
                },
            )
            assert respuesta.status_code == 200

    sesion = obtener_sesion(session_id)
    assert sesion is not None
    assert len(sesion.history.turns) <= max_turnos * 2  # MAX_HISTORY_TOKENS puede recortar antes


async def test_llm_extractor_detecta_mas_que_la_heuristica_y_cambiar_fuente_no_pierde_memoria() -> None:
    """Verifica el comportamiento de las dos memorias en paralelo (ver DECISIONS.md):

    - Las dos memorias (heuristica y LLM extractor) se actualizan SIEMPRE, en cada turno,
      sin importar cual este activa.
    - La heuristica detecta `agreed_scope` (hueco corregido) pero nunca tecnologias fuera
      de su vocabulario cerrado (TECNOLOGIAS_CONOCIDAS).
    - El LLM extractor sí detecta tecnologias no listadas y captura hechos que no encajan
      en los otros campos (additional_facts).
    - Cambiar `metadata_source` a mitad de conversacion no pierde lo acumulado por la otra via.
    """
    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        # Turno 1: fuente activa por defecto = heuristica.
        r1 = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": (
                    "El proyecto se llama Fenix. El equipo asumido es de 5 personas. "
                    "El alcance acordado es: solo backend y API REST, sin frontend. "
                    "Vamos a usar Svelte para un panel interno, presupuesto maximo 5000 euros, "
                    "y el cliente no quiere microservicios."
                ),
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )
        assert r1.status_code == 200

        # Turno 2: cambiamos la fuente activa a llm_extractor.
        r2 = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Tambien usaremos Rust para un microservicio de calculo intensivo.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
                "metadata_source": "llm_extractor",
            },
        )
        assert r2.status_code == 200

    from app.sessions import obtener_sesion

    sesion = obtener_sesion(session_id)
    assert sesion is not None
    assert sesion.metadata_source == "llm_extractor"

    # Heuristica: arreglo de agreed_scope, y nunca detecta tecnologias fuera de su vocabulario.
    assert sesion.project_metadata_heuristica.agreed_scope is not None
    assert "backend" in sesion.project_metadata_heuristica.agreed_scope.lower()
    tecnologias_heuristica = {t.lower() for t in sesion.project_metadata_heuristica.mentioned_technologies}
    assert "svelte" not in tecnologias_heuristica
    assert "rust" not in tecnologias_heuristica

    # LLM extractor: detecta ambas tecnologias (acumuladas de los dos turnos, aunque solo
    # el turno 2 fue "activo" - confirma que se actualiza SIEMPRE, no solo cuando esta activa).
    tecnologias_llm = {t.lower() for t in sesion.project_metadata_llm.mentioned_technologies}
    assert "svelte" in tecnologias_llm
    assert "rust" in tecnologias_llm
    # additional_facts: algo del presupuesto/microservicios que no encaja en los otros campos.
    hechos_extra = " ".join(sesion.project_metadata_llm.additional_facts).lower()
    assert "5000" in hechos_extra or "presupuesto" in hechos_extra or "microservicio" in hechos_extra


async def test_sesion_archivada_por_ttl_devuelve_410_sin_llamar_al_llm() -> None:
    """Politica 2 ('cuando olvidar'): una sesion archivada se niega a continuar, en vez de seguir en silencio.

    No hace falta ninguna llamada real al LLM: generate_session_estimation()
    comprueba `session.archivada` ANTES de renderizar el prompt o llamar al
    wrapper (ver app/services/llm_service.py).
    """
    from datetime import datetime, timedelta

    from app.sessions import obtener_sesion

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id = creada.json()["session_id"]

        sesion = obtener_sesion(session_id)
        assert sesion is not None
        sesion.updated_at = datetime.utcnow() - timedelta(hours=48)

        respuesta = await cliente.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Este turno no deberia procesarse, la sesion esta archivada.",
                "project_type": "web_saas",
                "detail_level": "summary",
                "output_format": "narrative",
            },
        )

    assert respuesta.status_code == 410
    assert "archivada" in respuesta.json()["detail"].lower()
    assert sesion.archivada is True


async def test_crear_sesion_heredando_memoria_de_una_archivada() -> None:
    """POST /sessions?heredar_de=<id> copia la memoria sin arrastrar el historial."""
    from datetime import datetime, timedelta

    from app.sessions import ProjectMetadata, obtener_sesion

    async with await _cliente() as cliente:
        creada = await cliente.post("/api/v1/sessions")
        session_id_vieja = creada.json()["session_id"]

        vieja = obtener_sesion(session_id_vieja)
        assert vieja is not None
        vieja.project_metadata_heuristica = ProjectMetadata(project_name="legado")
        vieja.updated_at = datetime.utcnow() - timedelta(hours=48)

        heredada = await cliente.post(f"/api/v1/sessions?heredar_de={session_id_vieja}")

    assert heredada.status_code == 200
    session_id_nueva = heredada.json()["session_id"]
    assert session_id_nueva != session_id_vieja

    nueva = obtener_sesion(session_id_nueva)
    assert nueva is not None
    assert nueva.project_metadata_heuristica.project_name == "legado"
    assert len(nueva.history.turns) == 0
