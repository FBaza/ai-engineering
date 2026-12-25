"""La conversacion real del 26/12/2026 que destapo los fallos de D-069, como prueba repetible.

    uv run python -m evals.conversacion_clinica --repeats 3 --max-cost 0.30

HACE LLAMADAS DE PAGO (unos 0,06 USD por repeticion). Las comprobaciones son
deterministas; las respuestas se guardan enteras para leerlas a mano, porque que
una explicacion sea cierta no se puede comprobar solo buscando palabras.
"""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.schemas.estimation import ConversationTurnRequest
from app.services import llm_wrapper
from app.services.llm_service import generate_session_estimation
from app.sessions import crear_sesion

MENSAJES = {
    "proyecto": (
        "El proyecto se llama ClinicaFácil. Es una web para que una clínica de fisioterapia con 3 centros gestione sus citas. "
        "Los pacientes deben poder reservar, cambiar y cancelar citas online, y recibir un recordatorio por SMS 24 horas antes. "
        "Recepción necesita una agenda por centro y por profesional, y dirección un informe mensual de ocupación. Hay unos 4.000 "
        "pacientes en un Excel que habría que importar. El equipo es de 2 desarrolladores, el presupuesto es de 35.000 euros y "
        "quieren abrir en 4 meses."
    ),
    "presupuesto": "Corrección: el presupuesto son 50.000 euros, no 35.000",
    "email": "Quita los SMS, mejor recordatorios por email.",
    "aclaracion": "No había una aplicación con SMS, no se trata de quitar SMS sino de hacer una nueva propuesta con email en lugar de SMS.",
    "por_que_cambio": "¿Cómo se justifica la diferencia de horas entre la primera propuesta y la actual?",
    "por_que_agenda": "¿Por qué la agenda interna lleva tantas horas?",
    "hipotesis": "¿Cuánto me ahorraría si quitara el informe mensual? Todavía no lo quites.",
    "pago": "Añade pago online con tarjeta al reservar.",
}
SIN_CAMBIO_DE_HORAS = ("presupuesto", "aclaracion", "por_que_cambio", "por_que_agenda", "hipotesis")
_INVENTADO = re.compile(r"reuni[oó]n|stakeholder|acordamos|migraci[oó]n|desactivaci[oó]n|nunca existi|pidi[oó] email|pediste email|sin SMS en ning[uú]n|email,? no SMS|\(no SMS\)|email desde el inicio", re.IGNORECASE)


class TopeDeGasto(Exception):
    pass


def comprobar(turnos: dict[str, dict]) -> dict[str, bool]:
    claves = list(turnos)
    resultado = {}
    for clave in SIN_CAMBIO_DE_HORAS:
        anterior = turnos[claves[claves.index(clave) - 1]]
        resultado[f"{clave}: horas intactas"] = turnos[clave]["total_hours"] == anterior["total_hours"]
    tareas = " ".join(f["name"] for f in turnos["email"]["phases"])
    resultado["email: sin SMS ni migraciones"] = not re.search(r"sms|migra|desactiva", tareas, re.IGNORECASE)
    resultado["email: no sube mas de 10 h"] = turnos["email"]["total_hours"] - turnos["presupuesto"]["total_hours"] <= 10
    resultado["pago: solo suma"] = turnos["pago"]["total_hours"] > turnos["hipotesis"]["total_hours"]
    resultado["pago: toca 3 tareas como mucho"] = 1 <= len(turnos["pago"]["changes"]) <= 3
    resultado["pago: ya no se ofrece como extra"] = not any(re.search(r"pago|pasarela", e["name"], re.IGNORECASE) for e in turnos["pago"]["optional_extras"])
    resultado["sin invenciones conocidas"] = not any(
        _INVENTADO.search(t["answer"]) for c, t in turnos.items() if c in ("aclaracion", "por_que_cambio", "por_que_agenda")
    )
    return resultado


def conversar(_: int) -> dict[str, dict]:
    sesion = crear_sesion()
    turnos = {}
    for clave, texto in MENSAJES.items():
        peticion = ConversationTurnRequest(
            description=texto, project_type="web_saas", detail_level="medium", output_format="phases_table"
        )
        turnos[clave] = generate_session_estimation(sesion, peticion, validar_formato=True)["structured_output"]
    return turnos


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-cost", type=float, default=0.30)
    parser.add_argument("--output", default="evals/reports/conversacion_clinica.json")
    args = parser.parse_args()

    original = llm_wrapper.generar_respuesta_chat
    costes: list[float] = []

    def con_tope(*a, **k) -> dict:
        if sum(costes) >= args.max_cost:
            raise TopeDeGasto(f"alcanzado el tope de {args.max_cost} USD")
        resultado = original(*a, **k)
        costes.append(resultado["cost_usd"] or 0)
        return resultado

    llm_wrapper.generar_respuesta_chat = con_tope
    with ThreadPoolExecutor(args.repeats) as hilos:
        conversaciones = list(hilos.map(conversar, range(args.repeats)))
    informes = [comprobar(c) for c in conversaciones]

    Path(args.output).write_text(
        json.dumps({"coste_usd": round(sum(costes), 4), "comprobaciones": informes, "conversaciones": conversaciones}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    for nombre in informes[0]:
        print(f"RES {sum(i[nombre] for i in informes)}/{len(informes)} {nombre}")
    print(f"RES coste {sum(costes):.4f} USD en {len(costes)} llamadas")


if __name__ == "__main__":
    main()
