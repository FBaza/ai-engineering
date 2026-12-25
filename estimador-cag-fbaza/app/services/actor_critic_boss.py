"""Patron Actor-Critic-Boss (Sesion 5, L5): tres llamadas al LLM con
responsabilidades distintas, para romper el techo de calidad de una sola
pasada en los caminos criticos del `estimator`.

QUE PROBLEMA RESUELVE
Una sola llamada al LLM genera Y se autovalida sobre la marcha. La leccion
(apoyada en Madaan et al., "Self-Refine", 2023) muestra que separar
generacion de verificacion mejora la calidad porque son funciones distintas:
el Actor esta comprometido con su propia narrativa y no es buen autocritico.
Separar en Actor (genera) + Critic (evalua, no genera) + Boss (decide, no
evalua) rompe ademas los dos modos de fallo de un Self-Refine de dos roles:
bucles infinitos por insatisfaccion cronica del critico, y sesgo de
confirmacion temprana si el mismo rol evalua y decide.

OPT-IN, NUNCA POR DEFECTO (ver app/services/llm_service.py)
Triplica como minimo las llamadas al LLM por peticion. La leccion es
explicita: aplicarlo solo a caminos criticos (coste del error alto,
criterios de evaluacion claros, latencia tolerable), no a toda llamada.

INDEPENDIENTE DE TIER (D-049, corrigiendo D-048)
La primera version (D-048) acoplaba este patron al tier: el Actor SIEMPRE
generaba JSON contra un schema, y el Boss corregia con un parche de campos
(`corrected_fields`) que solo tenia sentido con un schema detras. Eso
impedia aplicar Actor-Critic-Boss a una estimacion en texto libre (sin
tier). Aqui `schema_cls` es OPCIONAL: si se aporta, el Actor genera y valida
JSON (con reintento ante fallo, ver app/services/structured_generation.py);
si no, el Actor genera texto libre sin mas. El Boss devuelve siempre el
`corrected_output` como texto completo (no un parche), que quien llama
valida contra el schema si lo hay.

SIMPLIFICACION DELIBERADA FRENTE A LA LECCION (ver DECISIONS.md D-048)
El Critic y el Boss son GENERICOS (un unico prompt cada uno, no uno por
tier ni por formato): evaluan la estimacion como texto con criterios
universales (aritmetica, completitud, coherencia, riesgos), sin necesitar
conocer el schema Pydantic concreto (si lo hay).
"""

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.logging_config import get_logger
from app.schemas.actor_critic_boss import ActorCriticBossTrace, ActorCriticIterationTrace, BossDecision, CriticFeedback
from app.services import llm_wrapper
from app.services.json_utils import extraer_primer_json
from app.services.structured_generation import generar_json_validado

logger = get_logger(componente="actor_critic_boss")

_CRITIC_PROMPT = """Eres un revisor de estimaciones de software. Recibes una estimacion generada por otro modelo (puede venir como JSON estructurado o como texto libre) y tu trabajo es EVALUARLA, no corregirla ni generar una nueva.

Criterios de evaluacion:
- Aritmetica interna: ¿los rangos y totales son coherentes entre si y con las partes (fases/componentes/partidas) que los componen?
- Completitud: ¿la estimacion cubre lo que la transcripcion original pide explicitamente? ¿falta algun componente o fase mencionado en la transcripcion?
- Coherencia con los hechos del proyecto: ¿hay contradicciones con los hechos ya establecidos de la conversacion (nombre, equipo, tecnologias, alcance)?
- Riesgos: si la estimacion los incluye, ¿son razonables para el alcance descrito?
- Invenciones: ¿afirma algo (reuniones, decisiones, requisitos, motivos, sistemas previos) que no consta en el contexto? Es un problema "critical".
- Cambios injustificados: si habia una estimacion vigente, ¿cambia tareas u horas que el ultimo mensaje no pide cambiar? Un presupuesto mayor no justifica mas horas. ¿Contradicen sus explicaciones las diferencias calculadas? Es un problema "critical".
- Respuesta: si el usuario ha preguntado algo, ¿se le contesta?

Si la estimacion llega como lista de cambios ("changed", "added", "removed"), lo que no aparece se conserva igual: no lo trates como ausente.

Contexto de la conversacion y mensaje del usuario en este turno:
{context}

Estimacion a evaluar:
{candidate_text}

Devuelve EXCLUSIVAMENTE un JSON valido con este formato exacto (sin texto adicional). Si no encuentras ningun problema material, devuelve "issues": []:
{{"issues": [{{"category": "arithmetic_error"|"missing_component"|"inconsistency_with_metadata"|"incomplete"|"other", "severity": "critical"|"major"|"minor", "field": string o null, "detail": string}}]}}
"""

_BOSS_PROMPT = """Eres el responsable de decidir que hacer con una estimacion de software que ha sido revisada por un critico. No generas una nueva estimacion desde cero: decides el siguiente paso.

Contexto de la conversacion y mensaje del usuario:
{context}

Estimacion actual:
{candidate_text}

Feedback del critico (JSON):
{critic_feedback_json}

Decide UNA de estas tres acciones:
- "accept": el feedback no tiene problemas "critical" o "major" que justifiquen otra pasada. Se acepta la estimacion tal cual.
- "iterate": hay problemas corregibles pero la correccion requiere que el actor vuelva a razonar sobre la transcripcion completa (p. ej. falta un componente, hay que recalcular algo). Da instrucciones claras y especificas en "instructions_for_actor".
- "synthesize": el problema es puntual y corregible sin volver a razonar todo (p. ej. un total que no cuadra con sus partes, un dato claramente erroneo). Da en "corrected_output" la version COMPLETA corregida (si la estimacion es JSON, el JSON completo con el mismo formato exacto; si es texto libre, el texto completo corregido) — nunca un fragmento ni un parche parcial.

Esta es la iteracion {iteration} de un maximo de {max_iterations}. Si ya es la ultima iteracion disponible y los problemas no son "critical", prefiere "accept" o "synthesize" sobre "iterate": produccion se prefiere a perfeccion.

"reasoning" debe ser UNA frase breve (menos de 25 palabras): aqui no se evalua la calidad del razonamiento, solo la decision.

Devuelve EXCLUSIVAMENTE un JSON valido con este formato exacto (sin texto adicional):
{{"action": "accept"|"iterate"|"synthesize", "reasoning": string, "instructions_for_actor": string o null, "corrected_output": string o null}}
"""

# Margen generoso, verificado con llamadas reales (no de memoria): dos
# intentos anteriores (600/800, luego 1200/1200) se truncaron en la practica
# con `finish_reason=length` - el Critic puede listar varios "issues" con
# detalle, y sobre todo el Boss puede necesitar un "corrected_output" tan
# grande como el propio candidato cuando decide "synthesize" sobre un tier
# con muchos componentes (developer). 2500 llego a truncarse tambien en vivo
# (D-049): subido a 4000 para que el reintento adaptativo de
# generar_json_validado (ver app/services/structured_generation.py) haga
# falta solo en el caso extremo, no en el caso normal de un tier verboso.
_CRITIC_MAX_TOKENS = 1500
_BOSS_MAX_TOKENS = 4000


def _acumular_metadatos(acumulado: dict, resultado: dict) -> None:
    acumulado["tokens_in"] = (acumulado.get("tokens_in") or 0) + (resultado.get("tokens_in") or 0)
    acumulado["tokens_out"] = (acumulado.get("tokens_out") or 0) + (resultado.get("tokens_out") or 0)
    acumulado["cost_usd"] = (acumulado.get("cost_usd") or 0.0) + (resultado.get("cost_usd") or 0.0)
    acumulado["latency_ms"] = (acumulado.get("latency_ms") or 0.0) + (resultado.get("latency_ms") or 0.0)
    acumulado["fallback_used"] = acumulado.get("fallback_used", False) or resultado.get("fallback_used", False)
    acumulado["model"] = resultado.get("model")
    acumulado["provider"] = resultado.get("provider")


def _run_critic(
    context: str, candidate_text: str, metadatos: dict, proveedor_preferido: str | None = None
) -> CriticFeedback:
    prompt = _CRITIC_PROMPT.format(context=context, candidate_text=candidate_text)
    # generar_json_validado (D-049): el Critic tambien reintenta si devuelve JSON
    # invalido, en vez de romper el turno entero por un fallo de parseo de ESTE
    # paso intermedio - visto en la practica con una llamada real (flaky test).
    feedback, metadatos_critic = generar_json_validado(
        [{"role": "user", "content": prompt}], _CRITIC_MAX_TOKENS, CriticFeedback, proveedor_preferido=proveedor_preferido
    )
    _acumular_metadatos(metadatos, metadatos_critic)
    return feedback


def _run_boss(
    candidate_text: str,
    critica: CriticFeedback,
    iteracion: int,
    max_iteraciones: int,
    metadatos: dict,
    proveedor_preferido: str | None = None,
    context: str = "",
) -> BossDecision:
    prompt = _BOSS_PROMPT.format(
        context=context,
        candidate_text=candidate_text,
        critic_feedback_json=critica.model_dump_json(),
        iteration=iteracion,
        max_iterations=max_iteraciones,
    )
    decision, metadatos_boss = generar_json_validado(
        [{"role": "user", "content": prompt}], _BOSS_MAX_TOKENS, BossDecision, proveedor_preferido=proveedor_preferido
    )
    _acumular_metadatos(metadatos, metadatos_boss)
    return decision


def _generar_candidato(
    messages: list[dict], max_tokens: int, schema_cls: type[BaseModel] | None, proveedor_preferido: str | None = None
) -> tuple[str, dict]:
    """El paso Actor: con schema, JSON validado (con reintento); sin schema, texto libre."""
    if schema_cls is not None:
        instancia, metadatos = generar_json_validado(messages, max_tokens, schema_cls, proveedor_preferido=proveedor_preferido)
        return instancia.model_dump_json(), metadatos
    resultado = llm_wrapper.generar_respuesta_chat(messages, max_tokens=max_tokens, proveedor_preferido=proveedor_preferido)
    return resultado["estimation"], resultado


def run_actor_critic_boss(
    messages: list[dict],
    max_tokens: int,
    user_prompt: str,
    schema_cls: type[BaseModel] | None = None,
    proveedor_preferido: str | None = None,
) -> tuple[str, dict, ActorCriticBossTrace]:
    """Ejecuta el ciclo Actor -> Critic -> Boss, acotado a ACTOR_CRITIC_MAX_ITERATIONS.

    `schema_cls` (opcional): si se aporta, el Actor genera y valida JSON contra
    ese schema (Tier, o un formato de `app/schemas/structured_output.py`); si
    es `None`, el Actor genera texto libre sin ninguna validacion. En ambos
    casos Critic y Boss funcionan igual (ven el candidato como texto).

    `user_prompt`: todo lo que el Critic y el Boss necesitan para juzgar. Con solo el
    mensaje del turno no podian detectar datos inventados ni cambios sin motivo.

    `proveedor_preferido`: se respeta en LAS TRES llamadas (Actor, Critic,
    Boss) y en todos los reintentos - no solo en la primera. Sin esto, elegir
    un proveedor en el panel lateral dejaba el resto del ciclo en el
    proveedor por defecto del `.env`, una inconsistencia mas sutil que no
    tener el selector en absoluto (hallado el 2026-12-20 al auditar las dos
    pestañas de la app).

    Devuelve `(texto_final, metadatos_acumulados, traza)`. `texto_final` es
    SIEMPRE una cadena: el JSON serializado (si hay schema) o el texto libre
    (si no) — quien llama lo valida contra el schema si corresponde.
    `metadatos_acumulados` suma tokens/coste/latencia de TODAS las llamadas
    hechas (actor + posibles reintentos + critic + boss); `model`/`provider`/
    `fallback_used` reflejan la ULTIMA llamada al actor que produjo el
    candidato final.
    """
    settings = get_settings()
    max_iteraciones = settings.ACTOR_CRITIC_MAX_ITERATIONS

    metadatos: dict = {}

    candidato_texto, resultado_actor = _generar_candidato(messages, max_tokens, schema_cls, proveedor_preferido)
    _acumular_metadatos(metadatos, resultado_actor)

    trace: list[ActorCriticIterationTrace] = []

    for iteracion in range(1, max_iteraciones + 1):
        critica = _run_critic(user_prompt, candidato_texto, metadatos, proveedor_preferido)

        if not critica.issues:
            trace.append(ActorCriticIterationTrace(iteration=iteracion, critic_issues=[], boss_action="accept"))
            logger.info("actor_critic_boss_resuelto", accepted_by="critic_clean", iteraciones=iteracion)
            return candidato_texto, metadatos, ActorCriticBossTrace(
                applied=True, iterations_used=iteracion, accepted_by="critic_clean", trace=trace
            )

        decision = _run_boss(candidato_texto, critica, iteracion, max_iteraciones, metadatos, proveedor_preferido, context=user_prompt)
        trace.append(
            ActorCriticIterationTrace(
                iteration=iteracion, critic_issues=[issue.detail for issue in critica.issues], boss_action=decision.action
            )
        )

        if decision.action == "accept":
            logger.info("actor_critic_boss_resuelto", accepted_by="boss_accept", iteraciones=iteracion)
            return candidato_texto, metadatos, ActorCriticBossTrace(
                applied=True, iterations_used=iteracion, accepted_by="boss_accept", trace=trace
            )

        if decision.action == "synthesize":
            if decision.corrected_output:
                if schema_cls is not None:
                    try:
                        candidato_texto = schema_cls.model_validate_json(extraer_primer_json(decision.corrected_output)).model_dump_json()
                    except (ValidationError, ValueError) as exc:
                        # El Boss no produjo JSON valido: nos quedamos con el candidato
                        # anterior en vez de romper el turno por un fallo del propio Boss.
                        logger.warning("boss_synthesize_invalido_se_mantiene_candidato_anterior", error=str(exc))
                else:
                    candidato_texto = decision.corrected_output
            logger.info("actor_critic_boss_resuelto", accepted_by="boss_synthesize", iteraciones=iteracion)
            return candidato_texto, metadatos, ActorCriticBossTrace(
                applied=True, iterations_used=iteracion, accepted_by="boss_synthesize", trace=trace
            )

        # decision.action == "iterate"
        if iteracion >= max_iteraciones:
            # Anti-patron 3 de la leccion ("iteraciones sin limite"): al agotar
            # el presupuesto, se acepta la mejor version disponible en vez de
            # seguir iterando - produccion se prefiere a perfeccion.
            logger.info("actor_critic_boss_presupuesto_agotado", iteraciones=iteracion)
            return candidato_texto, metadatos, ActorCriticBossTrace(
                applied=True, iterations_used=iteracion, accepted_by="max_iterations_reached", trace=trace
            )

        mensajes_retry = [
            *messages,
            {"role": "assistant", "content": candidato_texto},
            {
                "role": "user",
                "content": (
                    f"Corrige la estimacion segun este feedback: {decision.instructions_for_actor}. "
                    "Devuelve la version completa de nuevo, en el mismo formato."
                ),
            },
        ]
        candidato_texto, resultado_actor = _generar_candidato(mensajes_retry, max_tokens, schema_cls, proveedor_preferido)
        _acumular_metadatos(metadatos, resultado_actor)

    # Inalcanzable en la practica (el bucle siempre retorna dentro de si mismo
    # salvo iterate en la ultima vuelta, ya cubierto arriba).
    return candidato_texto, metadatos, ActorCriticBossTrace(
        applied=True, iterations_used=max_iteraciones, accepted_by="max_iterations_reached", trace=trace
    )
