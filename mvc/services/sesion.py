"""Sesión por cookie firmada (RNT01 y RTT07).

La cookie `cv_sesion` es HttpOnly y SameSite=Lax (y Secure si COOKIE_SEGURA=1). Contiene:
    uid   id del usuario (None mientras no ha iniciado sesión)
    tema  'claro' u 'oscuro' (para escribir data-tema antes de enviar el HTML)
    csrf  token CSRF de la sesión (RNT06)
    exp   vencimiento (8 horas después de iniciar la sesión)
Si la cookie falta, fue alterada o venció, se trabaja con una sesión anónima nueva
(solo sirve para el token CSRF de /login y /registro).
"""
import time

import web

import config
from mvc.services import seguridad

NOMBRE_COOKIE = "cv_sesion"


def _nueva(id_usuario: int | None = None, tema: str = "claro") -> dict:
    return {
        "uid": id_usuario,
        "tema": tema if tema in ("claro", "oscuro") else "claro",
        "csrf": seguridad.nuevo_token_csrf(),
        "exp": int(time.time()) + config.SESION_SEGUNDOS,
    }


def cargar() -> None:
    """Lee y valida la cookie al inicio de cada petición."""
    crudo = web.cookies().get(NOMBRE_COOKIE)
    datos = seguridad.leer_datos_firmados(crudo) if crudo else None
    valida = (
        isinstance(datos, dict)
        and isinstance(datos.get("exp"), int)
        and datos["exp"] > time.time()
        and isinstance(datos.get("csrf"), str)
        and (datos.get("uid") is None or isinstance(datos.get("uid"), int))
    )
    if valida:
        web.ctx.cv_sesion = datos
        web.ctx.cv_enviar_cookie = False
    else:
        web.ctx.cv_sesion = _nueva()
        web.ctx.cv_enviar_cookie = True
    web.ctx.cv_borrar_cookie = False


def datos() -> dict:
    if "cv_sesion" not in web.ctx:
        cargar()
    return web.ctx.cv_sesion


def id_usuario() -> int | None:
    """id del usuario con sesión iniciada, o None. Siempre sale de la sesión del servidor (RNT02)."""
    return datos().get("uid")


def token_csrf() -> str:
    return datos()["csrf"]


def tema() -> str:
    return datos().get("tema", "claro")


def iniciar(id_del_usuario: int, tema_usuario: str = "claro") -> None:
    """Abre una sesión nueva (con token CSRF nuevo). Se usa al iniciar sesión y al cambiar la contraseña."""
    web.ctx.cv_sesion = _nueva(id_del_usuario, tema_usuario)
    web.ctx.cv_enviar_cookie = True
    web.ctx.cv_borrar_cookie = False


def cambiar_tema(tema_nuevo: str) -> None:
    """Actualiza el tema dentro de la cookie sin cambiar el vencimiento ni el token CSRF."""
    sesion = dict(datos())
    sesion["tema"] = tema_nuevo if tema_nuevo in ("claro", "oscuro") else "claro"
    web.ctx.cv_sesion = sesion
    web.ctx.cv_enviar_cookie = True


def cerrar() -> None:
    """Borra los datos de la sesión y hace vencer la cookie (RF05)."""
    web.ctx.cv_sesion = _nueva()
    web.ctx.cv_enviar_cookie = False
    web.ctx.cv_borrar_cookie = True


def escribir_cookie() -> None:
    """Agrega la cabecera Set-Cookie correspondiente al final de la petición."""
    if web.ctx.get("cv_borrar_cookie"):
        web.setcookie(NOMBRE_COOKIE, "", expires=-1, path="/", httponly=True,
                      secure=config.COOKIE_SEGURA, samesite="Lax")
    elif web.ctx.get("cv_enviar_cookie"):
        sesion = web.ctx.cv_sesion
        restante = max(60, int(sesion["exp"] - time.time()))
        web.setcookie(NOMBRE_COOKIE, seguridad.firmar_datos(sesion), expires=restante, path="/",
                      httponly=True, secure=config.COOKIE_SEGURA, samesite="Lax")
