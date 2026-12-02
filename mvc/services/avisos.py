"""Avisos que se muestran en la pantalla siguiente a una redirección (RNT08.4).

El texto viaja en una cookie corta (`cv_aviso`) que el diseño lee y borra al mostrarla.
Tipos: 'exito' (role="status"), 'info' (role="status") y 'error' (role="alert").
"""
import json

import web

import config

NOMBRE_COOKIE = "cv_aviso"


def poner(texto: str, tipo: str = "exito") -> None:
    """Guarda un aviso para la siguiente pantalla (se llama antes de `raise web.seeother(...)`)."""
    valor = json.dumps({"t": texto, "k": tipo}, ensure_ascii=False)
    web.setcookie(NOMBRE_COOKIE, valor, expires=120, path="/", httponly=True,
                  secure=config.COOKIE_SEGURA, samesite="Lax")


def tomar() -> dict | None:
    """Lee el aviso pendiente (una sola vez por petición) y pide al navegador que lo borre."""
    if "cv_aviso" in web.ctx:
        return web.ctx.cv_aviso
    aviso = None
    crudo = web.cookies().get(NOMBRE_COOKIE)
    if crudo:
        try:
            datos = json.loads(crudo)
            if isinstance(datos, dict) and isinstance(datos.get("t"), str):
                tipo = datos.get("k") if datos.get("k") in ("exito", "info", "error") else "info"
                aviso = {"texto": datos["t"][:300], "tipo": tipo}
        except ValueError:
            aviso = None
        web.setcookie(NOMBRE_COOKIE, "", expires=-1, path="/", httponly=True,
                      secure=config.COOKIE_SEGURA, samesite="Lax")
    web.ctx.cv_aviso = aviso
    return aviso
