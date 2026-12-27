"""Logica de negocio: renderizar el prompt versionado y pedir la estimacion al LLM.

Desde la Sesion 4, el prompt ya no es un f-string en este archivo (ver
`build_system_prompt()` de la Sesion 2-3, eliminado): vive en plantillas
Jinja2 versionadas (`app/prompts/estimation/v1/`) y este modulo solo las
renderiza con `render_estimation_prompt()` y llama al LLM con el resultado.

La llamada real al LLM sigue sin hacerse aqui: se delega al wrapper de
abstraccion (llm_wrapper.py, sin tocar desde la Sesion 3), que gestiona el
proveedor, el fallback y el logging. Este archivo se encarga de lo propio
del negocio: renderizar el prompt (arriba) y el cache (abajo, delante del
wrapper).
"""

import json
import uuid
from collections.abc import Callable, Generator
from datetime import datetime

import structlog

from app.config import Settings, get_settings
from app.estimaciones import (
    ajustar_equipo,
    aplicar,
    datos_para_prompt,
    esquema_actualizacion,
    primera_version,
    salida,
)
from app.logging_config import get_logger
from app.prompts.loader import DEFAULT_PROMPT_VERSION, existe, render, render_estimation_prompt, render_tier_prompt
from app.schemas.actor_critic_boss import ActorCriticBossTrace
from app.schemas.estimation import EstimationRequest, TurnObservation
from app.schemas.structured_output import esquema_estimacion_completa, esquema_primer_turno
from app.schemas.tier import TIER_CONFIG, TieredEstimationRequest
from app.services import llm_wrapper
from app.services.cache_service import CacheService
from app.services.json_utils import extraer_primer_json
from app.services.llm_wrapper import LLMServiceError  # re-exportado: quien ya importaba esto desde aqui sigue funcionando
from app.services.structured_generation import generar_json_validado
from app.sessions import MemoryUpdate, ProjectMetadata, Session, SessionExpiredError, actualizar_metadata_heuristica
from app.totales import rellenar, rellenar_version, valores
from app.vistas import esquema_vista, salida_vista

__all__ = [
    "DEFAULT_PROMPT_VERSION",
    "LLMServiceError",
    "generate_estimation",
    "generate_estimation_streaming",
    "generate_session_estimation",
    "generate_tiered_estimation",
    "actualizar_metadata_llm_extractor",
]

logger = get_logger(componente="llm_service")

# 2000-4000 tokens recomendado para estimaciones (ver apunte de arquitectura de
# conversaciones): por debajo de eso la respuesta puede quedar truncada.
MAX_TOKENS = 3000

# El cache (cache_service.py) necesita una conexion a Redis. Se crea una
# sola vez la primera vez que hace falta (patron "singleton perezoso"), en
# vez de conectar en cada peticion.
_cache: CacheService | None = None


def _obtener_cache() -> CacheService:
    global _cache
    if _cache is None:
        settings = get_settings()
        _cache = CacheService(redis_url=settings.REDIS_URL, ttl_segundos=settings.CACHE_TTL_SECONDS)
    return _cache


def _modelo_principal(settings: Settings, proveedor_preferido: str | None = None) -> str:
    """El modelo del proveedor principal: el elegido en LLM_PROVIDER (.env),
    o el que pida `proveedor_preferido` si se indica uno (lo usa el
    selector de proveedor del Nivel 3 en streamlit_app.py).

    Se usa como parte de la clave del cache: si cambia el proveedor
    principal, las entradas de cache antiguas quedan huerfanas
    automaticamente (invalidacion implicita, ver apunte de la leccion de
    cacheo) - con el selector, esto significa que cada proveedor tiene su
    propio cache separado, lo cual es justo lo que se quiere: son
    respuestas de modelos distintos, no deberian mezclarse.
    """
    proveedor = proveedor_preferido or settings.LLM_PROVIDER
    return settings.ANTHROPIC_MODEL if proveedor == "anthropic" else settings.OPENAI_MODEL


def generate_estimation(
    request: EstimationRequest, proveedor_preferido: str | None = None, prompt_version: str = DEFAULT_PROMPT_VERSION
) -> dict:
    """Renderiza el prompt (system + user) y pide la estimacion al LLM (con cache y fallback).

    `proveedor_preferido` ("anthropic"/"openai"/None): fuerza cual se
    intenta primero para esta llamada, sin tocar el .env.

    `prompt_version` ("v1"/"v2"...): que carpeta de app/prompts/estimation/
    usar para renderizar. Cambiar de version no exige tocar este modulo ni
    el wrapper; el endpoint la expone como query param (Nivel 2, bonus).

    HILO DE CORRELACION (request_id)
    Se genera un id corto por peticion y se ata a structlog con
    `bind_contextvars`: todo log que se emita DENTRO de este `with` (el
    render del prompt, el acierto/fallo de cache, la llamada al LLM en
    llm_wrapper.py) lleva automaticamente el mismo `request_id`, sin tener
    que pasarlo a mano por cada funcion. Antes, esas tres lineas de log
    quedaban sueltas, sin nada que las uniera como una misma peticion.
    """
    request_id = uuid.uuid4().hex[:8]
    with structlog.contextvars.bound_contextvars(request_id=request_id):
        system_prompt, user_prompt = render_estimation_prompt(request, version=prompt_version)
        settings = get_settings()
        # MAX_TOKENS entra en la clave: con otro maximo, la respuesta cacheada podria estar cortada.
        modelo = f"{_modelo_principal(settings, proveedor_preferido)}|max_tokens={MAX_TOKENS}"
        cache = _obtener_cache()

        en_cache = cache.buscar(user_prompt, modelo, system_prompt)
        if en_cache is not None:
            logger.info("cache_hit", modelo=modelo)
            return {**en_cache, "cache_hit": True, "request_id": request_id}

        resultado_wrapper = llm_wrapper.generar_estimacion_completa(
            system_prompt, user_prompt, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
        )
        resultado = {
            "text": resultado_wrapper["estimation"],
            "prompt_version": prompt_version,
            "model": resultado_wrapper["model"],
            "provider": resultado_wrapper["provider"],
            "tokens_in": resultado_wrapper["tokens_in"],
            "tokens_out": resultado_wrapper["tokens_out"],
            "cost_usd": resultado_wrapper["cost_usd"],
            "latency_ms": resultado_wrapper["latency_ms"],
            "fallback_used": resultado_wrapper["fallback_used"],
            "truncated": resultado_wrapper["finish_reason"] == "length",
            "cache_hit": False,
            "request_id": request_id,
        }

        # Solo se guarda en cache si NO vino de un fallback: si el proveedor
        # principal estaba caido, la proxima vez puede que ya funcione, y no
        # queremos que esa proxima vez reciba (desde cache) una respuesta que
        # en realidad generó el proveedor de respaldo. Tampoco si llego cortada:
        # se repetiria a medias durante todo el TTL.
        if not resultado["fallback_used"] and not resultado["truncated"]:
            cache.guardar(user_prompt, modelo, system_prompt, resultado)

        return resultado


_EXTRACTION_MAX_TOKENS = 600

# El extractor solo ve el principio de los adjuntos: mandarselos enteros
# duplicaria el coste del turno para sacar unos pocos hechos.
_ADJUNTOS_PARA_MEMORIA_CHARS = 6000


def actualizar_metadata_llm_extractor(
    metadata: ProjectMetadata,
    user_turn: str,
    assistant_turn: str,
    proveedor_preferido: str | None = None,
    prompt_version: str = DEFAULT_PROMPT_VERSION,
) -> tuple[ProjectMetadata, dict]:
    """Segunda llamada al LLM: que cambia en la memoria tras este turno (ver MemoryUpdate en app/sessions.py).

    Alternativa a actualizar_metadata_heuristica(): entiende cualquier
    formulacion, tecnologias fuera del vocabulario cerrado, y es la unica via
    que rellena `additional_facts`.

    Recibe usuario Y asistente, como pide la leccion (D-052), pero el prompt da
    prioridad al usuario y excluye las cifras que propone el asistente (D-065).

    FAIL-OPEN, PERO VISIBLE: un fallo aqui no rompe el turno (la memoria queda
    como estaba), y se devuelve en `info["ok"]` para que la interfaz lo muestre.
    `info` lleva tambien coste y latencia de esta llamada.
    """
    prompt = render(
        "memory", "extraction.j2", prompt_version, memoria=metadata, user_turn=user_turn, assistant_turn=assistant_turn
    )
    info: dict = {"ok": False, "cost_usd": 0.0, "latency_ms": 0.0}
    finish_reason = None
    try:
        resultado = llm_wrapper.generar_respuesta_chat(
            [{"role": "user", "content": prompt}],
            max_tokens=_EXTRACTION_MAX_TOKENS,
            response_format={"type": "json_object"},
            proveedor_preferido=proveedor_preferido,
        )
        info.update(cost_usd=resultado["cost_usd"] or 0.0, latency_ms=resultado["latency_ms"] or 0.0)
        finish_reason = resultado["finish_reason"]
        cambios = MemoryUpdate.model_validate_json(extraer_primer_json(resultado["estimation"]))
        if existe("memory", "_team_rule.j2", prompt_version):
            cambios = cambios.solo_equipo_citado(user_turn)
        return cambios.aplicar(metadata), {**info, "ok": True}
    except (LLMServiceError, ValueError) as exc:
        # Solo el tipo: el mensaje de Pydantic incluye fragmentos del contenido (PII, D-058).
        logger.warning("metadata_llm_extractor_failed", error_type=type(exc).__name__, finish_reason=finish_reason)
        return metadata, info


def _generar_turno_conversacional(
    session: Session,
    system_prompt: str,
    user_prompt: str,
    turno_usuario: str,
    schema_cls: type | None,
    apply_actor_critic_boss: bool,
    proveedor_preferido: str | None = None,
    al_responder: Callable[[str], str] | None = None,
    prompt_version: str = DEFAULT_PROMPT_VERSION,
) -> tuple[str, dict, ActorCriticBossTrace | None, dict]:
    """Paso compartido por generate_session_estimation() y generate_tiered_estimation():
    arma los mensajes (system + historial + turno nuevo), produce el candidato (con o sin
    schema, con o sin Actor-Critic-Boss) y actualiza historial + las dos memorias de la
    sesion. Devuelve `(texto_final, metadatos, traza_acb_o_None, info_memoria)`.

    `al_responder`: convierte la respuesta en el texto que se guarda en el historial y
    lee la memoria. Sin ella, se guarda tal cual.

    `turno_usuario`: lo que escribio el usuario, sin las etiquetas del prompt ni los
    proyectos de referencia (cuyas tecnologias no son las de este proyecto).

    `schema_cls` (opcional): si se aporta, el candidato se genera y valida como JSON
    (con reintento ante fallo de validacion, ver app/services/structured_generation.py);
    si es `None`, el candidato es texto libre, exactamente como antes de D-049.

    `proveedor_preferido`: se respeta en TODAS las llamadas de este turno, incluida
    la extraccion de memoria con LLM (antes solo afectaba a "Peticion unica" - hueco
    real hallado el 2026-12-20 al auditar las dos pestañas de la app).
    """
    mensajes = [{"role": "system", "content": system_prompt}, *session.history.to_messages_list(), {"role": "user", "content": user_prompt}]

    if apply_actor_critic_boss:
        # Import diferido: evita que llm_service y actor_critic_boss se
        # importen mutuamente al cargar el modulo (ver DECISIONS.md D-048).
        from app.services.actor_critic_boss import run_actor_critic_boss

        texto_final, metadatos, acb_trace = run_actor_critic_boss(
            mensajes,
            max_tokens=MAX_TOKENS,
            contexto=_contexto_para_revisar(session, user_prompt),
            schema_cls=schema_cls,
            proveedor_preferido=proveedor_preferido,
            prompt_version=prompt_version,
        )
    elif schema_cls is not None:
        instancia, metadatos = generar_json_validado(
            mensajes, MAX_TOKENS, schema_cls, proveedor_preferido=proveedor_preferido, prompt_version=prompt_version
        )
        texto_final = instancia.model_dump_json()
        acb_trace = None
    else:
        resultado_wrapper = llm_wrapper.generar_respuesta_chat(mensajes, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido)
        texto_final = resultado_wrapper["estimation"]
        metadatos = resultado_wrapper
        acb_trace = None

    texto_historial = al_responder(texto_final) if al_responder else texto_final
    session.history.add_turn(user_prompt, texto_historial)
    # D-052 (revierte D-050): usuario + asistente, literal de la leccion - ver
    # el razonamiento en actualizar_metadata_heuristica() (app/sessions.py) y
    # actualizar_metadata_llm_extractor() (arriba en este archivo).
    session.project_metadata_heuristica = actualizar_metadata_heuristica(
        session.project_metadata_heuristica, turno_usuario, texto_historial
    )
    session.project_metadata_llm, info_memoria = actualizar_metadata_llm_extractor(
        session.project_metadata_llm,
        turno_usuario,
        texto_historial,
        proveedor_preferido=proveedor_preferido,
        prompt_version=prompt_version,
    )
    session.memoria_llm_al_dia = info_memoria["ok"]
    session.updated_at = datetime.utcnow()

    return texto_final, metadatos, acb_trace, info_memoria


def _contexto_para_revisar(session: Session, user_prompt: str) -> dict:
    """Los datos del turno. Que parte ve el revisor lo decide la version de su plantilla."""
    return {
        "user_prompt": user_prompt,
        "memoria": session.metadata_activa(),
        "versiones": datos_para_prompt(session.versiones),
        "mensajes_anteriores": [t.content for t in session.history.turns if t.role == "user"],
    }


def _turno_usuario(request: EstimationRequest | TieredEstimationRequest) -> str:
    return f"{request.description}\n{request.attachments_text[:_ADJUNTOS_PARA_MEMORIA_CHARS]}"


def _observar_turno(
    session: Session, request: EstimationRequest | TieredEstimationRequest, metadatos: dict, info_memoria: dict
) -> TurnObservation:
    """Cuenta el turno y emite su unico resumen. Se llama al final: un turno fallido no cuenta."""
    session.total_turns += 1
    observacion = TurnObservation(
        turn_index=session.total_turns,
        session_id=session.session_id,
        enriched_transcript_chars=len(request.description) + len(request.attachments_text),
        attachments_total_chars=len(request.attachments_text),
        messages_in_window=len(session.history.turns),
        turns_forgotten=session.history.turnos_descartados,
        tokens_in=metadatos["tokens_in"],
        tokens_out=metadatos["tokens_out"],
        cost_usd=metadatos["cost_usd"],
        latency_ms=metadatos["latency_ms"],
        total_cost_usd=(metadatos["cost_usd"] or 0.0) + info_memoria["cost_usd"],
        total_latency_ms=(metadatos["latency_ms"] or 0.0) + info_memoria["latency_ms"],
        memory_updated=info_memoria["ok"],
        last_resolved_tier=session.tier.value,
    )
    logger.info("turn_observed", **observacion.model_dump())
    return observacion


def _guardar_version(session: Session, respuesta, mensaje: str) -> tuple[bool, str]:
    """Aplica los cambios del turno. Devuelve si hay version nueva y el resumen para el historial, con sus marcadores."""
    if session.versiones:
        version = aplicar(session.versiones[-1], respuesta, mensaje)
    else:
        version = primera_version(respuesta.estimate, mensaje) if respuesta.estimate else None
    if version is None:
        return False, respuesta.answer
    session.versiones = [*session.versiones, version]
    tareas = "; ".join(t.name for t in version.tasks)
    return True, f"{respuesta.answer}\n[Estimacion version {version.number}: {version.total_hours:g} h. Tareas: {tareas}]"


def _con_totales(session: Session, resumen: str, cambia: bool) -> str:
    return rellenar(resumen, valores(session.versiones, cambia)) if session.versiones else resumen


def _cerrar_version(session: Session, resumen: str, hay_version_nueva: bool, mensaje: str) -> tuple[bool, dict[str, str]]:
    """Ajusta el equipo con la ficha ya al dia y pone los totales definitivos en lo que se conserva.

    El historial se rellena otra vez: al guardarlo aun no se sabia si el mensaje cambiaba el
    equipo, y con el las semanas. Devuelve si la estimacion cambia y las cifras de los marcadores.
    """
    session.versiones, cambia = ajustar_equipo(session.versiones, session.metadata_activa().assumed_team_size, mensaje, hay_version_nueva)
    if not session.versiones:
        return cambia, {}
    cifras = valores(session.versiones, cambia)
    session.versiones = [*session.versiones[:-1], rellenar_version(session.versiones[-1], cifras)]
    session.history.turns[-1].content = rellenar(resumen, cifras)
    return cambia, cifras


def generate_session_estimation(
    session: Session,
    request: EstimationRequest,
    prompt_version: str = DEFAULT_PROMPT_VERSION,
    validar_formato: bool = False,
    apply_actor_critic_boss: bool = False,
    proveedor_preferido: str | None = None,
) -> dict:
    """Estimacion DENTRO de una sesion conversacional (Sesion 5): con memoria e historial.

    Diferencias deliberadas frente a generate_estimation():

    1. El system prompt se renderiza con la memoria ACTIVA de la sesion
       (`session.metadata_activa()` - heuristica o LLM extractor, segun
       `session.metadata_source`; ver render_estimation_prompt()), asi que
       los hechos ya establecidos del proyecto en curso viajan en CADA
       turno, sobrevivan o no en la ventana deslizante del historial.
    2. Los mensajes que se mandan al LLM son system + historial (ventana
       deslizante, `session.history.to_messages_list()`) + el turno nuevo.
    3. NO pasa por el cache de Redis (cache_service.py): el cache cachea por
       hash de system+user, y aqui el mismo texto de usuario puede repetirse
       en conversaciones distintas con historiales distintos - devolver una
       respuesta cacheada ignoraria el contexto real de ESTA sesion. El
       cache sigue aplicando normalmente al flujo de peticion unica
       (generate_estimation()).
    4. Tras la respuesta, actualiza el historial Y **las dos** memorias de
       la sesion (heuristica y LLM extractor), siempre las dos sin importar
       cual este activa.
    5. Se niega a continuar una sesion `archivada` (Politica 2 de "cuando
       olvidar", ver app/sessions.py): lanza SessionExpiredError.

    Con `validar_formato` y v4, el primer turno crea la estimacion y los siguientes solo
    devuelven cambios que aplica app/estimaciones.py (D-069). Hasta v3, cada turno es una
    estimacion nueva y completa: sus plantillas no piden cambios.

    `validar_formato` (D-049, revive D-041/D-042 - base, sin el pulido
    "wow"): si es True, la respuesta se fuerza y valida contra el schema de
    `app/schemas/structured_output.py` correspondiente a `request.output_format`
    (con reintento ante fallo de validacion), en vez de confiar en que el LLM
    siga la instruccion del prompt por las buenas. Si es False (por defecto),
    el comportamiento es IDENTICO al de antes de D-049: texto libre, sin
    validar.

    `apply_actor_critic_boss` (opt-in, D-048/D-049 - NUNCA por defecto):
    independiente de `validar_formato` - funciona con o sin schema (ver
    app/services/actor_critic_boss.py). Antes de D-049 solo estaba
    disponible para el flujo de tier; ahora tambien aplica a texto libre.

    Los adjuntos llegan en `request.attachments_text`. Un solo turno a la vez
    por sesion: si ya hay otro en curso, lanza SessionBusyError.
    """
    if session.archivada:
        raise SessionExpiredError(session.session_id)

    request_id = uuid.uuid4().hex[:8]
    with session.turno_exclusivo(), structlog.contextvars.bound_contextvars(request_id=request_id, session_id=session.session_id):
        system_prompt, user_prompt = render_estimation_prompt(
            request, version=prompt_version, project_metadata=session.metadata_activa()
        )

        schema_cls = None
        structured_output: dict | None = None
        respuesta, hay_version_nueva, resumen = None, False, ""
        con_versiones = validar_formato and existe("structured_output", "update.j2", prompt_version)
        if validar_formato:
            if not con_versiones:
                plantilla, schema_cls = "format.j2", esquema_estimacion_completa(request.output_format)
            elif session.versiones:
                plantilla, schema_cls = "update.j2", esquema_actualizacion(session.versiones[-1])
            else:
                plantilla, schema_cls = "first_turn.j2", esquema_primer_turno(request.output_format)
            formato = render(
                "structured_output",
                plantilla,
                prompt_version,
                output_format=request.output_format.value,
                versiones=datos_para_prompt(session.versiones),
            )
            system_prompt = f"{system_prompt}\n\n{formato}"

        def registrar(texto_json: str) -> str:
            """Guarda la version nueva y resume el turno para el historial: la estimacion
            completa ya va en cada prompt, repetirla ahi solo gastaria tokens."""
            nonlocal respuesta, hay_version_nueva, resumen
            respuesta = schema_cls.model_validate_json(texto_json)
            hay_version_nueva, resumen = _guardar_version(session, respuesta, request.description)
            return _con_totales(session, resumen, hay_version_nueva)

        texto_final, metadatos, acb_trace, info_memoria = _generar_turno_conversacional(
            session,
            system_prompt,
            user_prompt,
            _turno_usuario(request),
            schema_cls,
            apply_actor_critic_boss,
            proveedor_preferido,
            al_responder=registrar if con_versiones else None,
            prompt_version=prompt_version,
        )

        if con_versiones:
            cambia, cifras = _cerrar_version(session, resumen, hay_version_nueva, request.description)
            structured_output = rellenar(salida(session.versiones, respuesta.answer, cambia, request.output_format), cifras)

        if validar_formato and not con_versiones:
            structured_output = schema_cls.model_validate_json(texto_final).model_dump()
            session.versiones = []  # la estimacion vigente ya es otra: si luego se usa v4, empieza de nuevo

        if schema_cls is not None:
            texto_mostrado = json.dumps(structured_output, indent=2, ensure_ascii=False)
        else:
            texto_mostrado = texto_final

        # Gap de seguridad cerrado (auditoria 2026-12-24): antes se logueaba
        # `model_dump()` completo (nombre de cliente, equipo, tecnologias,
        # additional_facts con posible presupuesto/condiciones) en texto
        # plano. `resumen_sin_pii()` da la misma senal de depuracion (hubo
        # cambio, cuanto crecio) sin exponer el valor real.
        logger.info(
            "session_metadata_updated",
            fuente_activa=session.metadata_source,
            heuristica=session.project_metadata_heuristica.resumen_sin_pii(),
            llm_extractor=session.project_metadata_llm.resumen_sin_pii(),
        )

        observacion = _observar_turno(session, request, metadatos, info_memoria)

        return {
            "text": texto_mostrado,
            "structured_output": structured_output,
            "prompt_version": prompt_version,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "model": metadatos["model"],
            "provider": metadatos["provider"],
            "tokens_in": metadatos["tokens_in"],
            "tokens_out": metadatos["tokens_out"],
            "cost_usd": metadatos["cost_usd"],
            "latency_ms": metadatos["latency_ms"],
            "fallback_used": metadatos["fallback_used"],
            "cache_hit": False,
            "observation": observacion,
            "truncated": metadatos.get("finish_reason") == "length",
            "request_id": request_id,
            "actor_critic_boss": acb_trace,
        }


def generate_tiered_estimation(
    session: Session,
    request: TieredEstimationRequest,
    apply_actor_critic_boss: bool = False,
    proveedor_preferido: str | None = None,
    prompt_version: str = DEFAULT_PROMPT_VERSION,
) -> dict:
    """Estimacion con salida estructurada segun el tier de la sesion (Sesion 5, L3, D-047).

    Diferencias frente a generate_session_estimation():
    1. El system prompt es el especifico del tier de la sesion
       (`render_tier_prompt()`, ver app/prompts/loader.py), no el generico. El
       user prompt es el de la estimacion de su misma version.
    2. La respuesta SIEMPRE se fuerza y valida contra el schema del tier
       (TIER_CONFIG) - el tier no tiene modo "sin validar": elegir un tier
       ES elegir que se valide contra ese schema (con reintento ante fallo,
       D-049).
    3. `apply_actor_critic_boss` (opt-in - NUNCA por defecto: triplica las
       llamadas al LLM): delega en
       app.services.actor_critic_boss.run_actor_critic_boss().
    4. Igual que generate_session_estimation(): actualiza historial y las DOS
       memorias de la sesion, y se niega a continuar una sesion archivada.
    5. Desde v4, la vista muestra la estimacion vigente de la conversacion y los
       cambios que se pidan en ella crean version, igual que en la vista normal
       (app/vistas.py). Hasta v3, cada respuesta es una estimacion aparte.
    """
    if session.archivada:
        raise SessionExpiredError(session.session_id)

    tier = session.tier.value

    request_id = uuid.uuid4().hex[:8]
    with session.turno_exclusivo(), structlog.contextvars.bound_contextvars(request_id=request_id, session_id=session.session_id, tier=tier):
        system_prompt, user_prompt = render_tier_prompt(
            tier,
            request,
            version=prompt_version,
            project_metadata=session.metadata_activa(),
            versiones=datos_para_prompt(session.versiones),
        )

        con_versiones = existe("tier", "_contract.j2", prompt_version)
        schema_cls = TIER_CONFIG[tier]["schema"]
        if con_versiones:
            schema_cls = esquema_vista(tier, session.versiones[-1] if session.versiones else None)
        respuesta, hay_version_nueva, resumen = None, False, ""

        def registrar(texto_json: str) -> str:
            nonlocal respuesta, hay_version_nueva, resumen
            respuesta = schema_cls.model_validate_json(texto_json)
            hay_version_nueva, resumen = _guardar_version(session, respuesta, request.description)
            # La vista tambien va al historial: asi el turno siguiente conserva los mismos grupos.
            if respuesta.view:
                resumen = f"{resumen}\n[Vista {tier}: {respuesta.view.model_dump_json()}]"
            return _con_totales(session, resumen, hay_version_nueva)

        texto_final, metadatos, acb_trace, info_memoria = _generar_turno_conversacional(
            session,
            system_prompt,
            user_prompt,
            _turno_usuario(request),
            schema_cls,
            apply_actor_critic_boss,
            proveedor_preferido,
            al_responder=registrar if con_versiones else None,
            prompt_version=prompt_version,
        )
        if con_versiones:
            cambia, cifras = _cerrar_version(session, resumen, hay_version_nueva, request.description)
            structured_output = rellenar(salida_vista(session.versiones, respuesta, cambia), cifras)
        else:
            structured_output = schema_cls.model_validate_json(texto_final).model_dump()

        logger.info(
            "tiered_estimation_completed",
            tier=tier,
            actor_critic_boss=apply_actor_critic_boss,
            accepted_by=acb_trace.accepted_by if acb_trace else "single_call_validado",
        )
        observacion = _observar_turno(session, request, metadatos, info_memoria)

        return {
            "tier": tier,
            "structured_output": structured_output,
            "request_id": request_id,
            "prompt_version": f"{prompt_version} (tier/{tier})",
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "model": metadatos["model"],
            "provider": metadatos["provider"],
            "tokens_in": metadatos["tokens_in"],
            "tokens_out": metadatos["tokens_out"],
            "cost_usd": metadatos["cost_usd"],
            "latency_ms": metadatos["latency_ms"],
            "fallback_used": metadatos["fallback_used"],
            "cache_hit": False,
            "observation": observacion,
            "actor_critic_boss": acb_trace,
        }


def generate_estimation_streaming(
    request: EstimationRequest, proveedor_preferido: str | None = None, prompt_version: str = DEFAULT_PROMPT_VERSION
) -> tuple[Generator[str, None, None], dict]:
    """Version en streaming de generate_estimation().

    Mismo contrato "generador + diccionario de metadatos" que
    llm_wrapper.generar_estimacion_streaming (ver los comentarios alli): el
    diccionario de metadatos esta vacio al principio y se rellena solo
    cuando el generador se ha consumido ENTERO.

    `proveedor_preferido` ("anthropic"/"openai"/None) y `prompt_version`
    ("v1"/"v2"...): igual que en generate_estimation.

    HILO DE CORRELACION (request_id)
    Mismo `request_id` que en generate_estimation (ver su docstring), con
    una diferencia: aqui el trabajo real (la llamada al LLM) no ocurre al
    invocar esta funcion, sino mas tarde, cuando quien llama CONSUME el
    generador devuelto. Por eso el `request_id` se ata con
    `bind_contextvars` (sin bloque `with`) y solo se desata (`unbind_...`)
    cuando el generador termina de agotarse o si algo falla antes de
    devolverlo - para que siga activo durante todo ese tiempo, no solo
    durante esta llamada.
    """
    request_id = uuid.uuid4().hex[:8]
    structlog.contextvars.bind_contextvars(request_id=request_id)
    try:
        system_prompt, user_prompt = render_estimation_prompt(request, version=prompt_version)
        settings = get_settings()
        # MAX_TOKENS entra en la clave: con otro maximo, la respuesta cacheada podria estar cortada.
        modelo = f"{_modelo_principal(settings, proveedor_preferido)}|max_tokens={MAX_TOKENS}"
        cache = _obtener_cache()
        metadatos: dict = {}

        en_cache = cache.buscar(user_prompt, modelo, system_prompt)
        if en_cache is not None:
            logger.info("cache_hit", modelo=modelo, streaming=True)
            metadatos.update({**en_cache, "cache_hit": True, "request_id": request_id})

            def _generador_desde_cache() -> Generator[str, None, None]:
                # La respuesta ya esta completa en cache: la "simulamos" como
                # streaming entregandola de una vez, para que quien llama
                # (Streamlit, el endpoint SSE) pueda tratar este caso exacto
                # igual que uno que si vino del LLM en tiempo real.
                try:
                    yield en_cache["text"]
                finally:
                    structlog.contextvars.unbind_contextvars("request_id")

            return _generador_desde_cache(), metadatos

        generador_wrapper, metadatos_wrapper = llm_wrapper.generar_estimacion_streaming(
            system_prompt, user_prompt, max_tokens=MAX_TOKENS, proveedor_preferido=proveedor_preferido
        )
        texto_recibido: list[str] = []

        def _generador() -> Generator[str, None, None]:
            try:
                for trozo in generador_wrapper:
                    texto_recibido.append(trozo)
                    yield trozo

                # El generador del wrapper ya se agoto por completo: en este
                # punto metadatos_wrapper ya tiene los datos reales (modelo,
                # tokens, coste, latencia...) rellenados por el wrapper.
                metadatos_wrapper["text"] = "".join(texto_recibido)
                metadatos_wrapper["prompt_version"] = prompt_version
                metadatos_wrapper["cache_hit"] = False
                metadatos_wrapper["request_id"] = request_id
                metadatos_wrapper["truncated"] = metadatos_wrapper.pop("finish_reason", None) == "length"
                if not metadatos_wrapper.get("fallback_used") and not metadatos_wrapper["truncated"]:
                    cache.guardar(user_prompt, modelo, system_prompt, metadatos_wrapper)
                metadatos.update(metadatos_wrapper)
            finally:
                structlog.contextvars.unbind_contextvars("request_id")

        return _generador(), metadatos
    except Exception:
        # Si algo falla antes de llegar a devolver un generador (p. ej.
        # version de prompt inexistente), no queda ningun generador cuyo
        # `finally` lo desate: lo hacemos aqui para no dejarlo colgado.
        structlog.contextvars.unbind_contextvars("request_id")
        raise
