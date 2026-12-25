"""Control de acceso y limite de peticiones de la API.

Una unica clave compartida, no usuarios: protege el gasto y los datos si el
servicio se expone, pero quien tiene la clave puede continuar cualquier sesion
cuyo id conozca. Separar usuarios exige un sistema de identidad que este
proyecto no tiene.
"""

import secrets
import threading
import time
from collections import deque

from fastapi import Header, HTTPException, Request

from app.config import get_settings

_VENTANA_SEGUNDOS = 60
_peticiones: dict[str, deque[float]] = {}
_lock = threading.Lock()


def exigir_acceso(x_api_key: str | None = Header(None)) -> None:
    esperada = get_settings().API_ACCESS_KEY
    if esperada and not secrets.compare_digest((x_api_key or "").encode(), esperada.encode()):
        raise HTTPException(status_code=401, detail="Falta la cabecera X-API-Key o no es valida")


def limitar_ritmo(request: Request) -> None:
    """Ventana deslizante por IP, en memoria: con varios procesos, cada uno cuenta por separado."""
    maximo = get_settings().RATE_LIMIT_PER_MINUTE
    if maximo <= 0:
        return
    cliente = request.client.host if request.client else "desconocido"
    ahora = time.monotonic()
    with _lock:
        for ip in [ip for ip, marcas in _peticiones.items() if marcas[-1] <= ahora - _VENTANA_SEGUNDOS]:
            del _peticiones[ip]
        marcas = _peticiones.setdefault(cliente, deque())
        while marcas and marcas[0] <= ahora - _VENTANA_SEGUNDOS:
            marcas.popleft()
        if len(marcas) >= maximo:
            espera = int(marcas[0] + _VENTANA_SEGUNDOS - ahora) + 1
            raise HTTPException(
                status_code=429, detail="Demasiadas peticiones, espera un momento", headers={"Retry-After": str(espera)}
            )
        marcas.append(ahora)
