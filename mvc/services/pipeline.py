"""Procesador de peticiones: lo que ocurre ANTES y DESPUÉS de cada controlador.

Antes:  cargar la cookie de sesión, revisar el tamaño del cuerpo, controlar el acceso a rutas
        privadas (RNT01) y validar el token CSRF de todo POST (RNT06).
Después: cabeceras de seguridad, Cache-Control: no-store y envío de la cookie de sesión.
"""
import json
import logging

import web

import config
from mvc.services import archivos, avisos, sesion, seguridad

logger = logging.getLogger(__name__)

# RNT01.1: solo estas rutas (y /static) son públicas; cualquier otra es privada.
RUTAS_PUBLICAS: tuple[str, ...] = ("/login", "/registro", "/aviso_privacidad")

# RNT06 (defensa en profundidad contra XSS): solo se ejecutan scripts de este mismo servidor.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; font-src 'self'; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")

MSG_CSRF = "La solicitud no es válida. Recarga la página e inténtalo de nuevo"
MSG_DEMASIADO_GRANDE = "La solicitud es demasiado grande"
LIMITE_DESCARTE = 200 * 1024 * 1024  # más que esto: se cierra la conexión sin leer el cuerpo


def es_publica(ruta: str) -> bool:
    return ruta in RUTAS_PUBLICAS or ruta.startswith("/static/")


def _es_ajax() -> bool:
    return web.ctx.env.get("HTTP_X_REQUESTED_WITH") == "XMLHttpRequest"


def _responder_error(estado: str, mensaje: str) -> web.HTTPError:
    """Error de la capa de seguridad: JSON para JavaScript y página sencilla para formularios."""
    from mvc.services.plantillas import render  # import local: evita una importación circular
    if _es_ajax():
        cuerpo = json.dumps({"ok": False, "mensaje": mensaje}, ensure_ascii=False)
        tipo = "application/json; charset=utf-8"
    else:
        cuerpo = str(render.aviso_simple(mensaje))
        tipo = "text/html; charset=utf-8"
    return web.HTTPError(estado, {"Content-Type": tipo}, cuerpo)


def _descartar_cuerpo(largo: int) -> None:
    """Lee y tira el cuerpo de una solicitud rechazada, para que el navegador reciba la respuesta
    en lugar de un 'conexión reiniciada' mientras sigue enviando el archivo."""
    if largo > LIMITE_DESCARTE:
        web.header("Connection", "close")
        return
    restante = largo
    entrada = web.ctx.env["wsgi.input"]
    while restante > 0:
        trozo = entrada.read(min(restante, 1024 * 1024))
        if not trozo:
            break
        restante -= len(trozo)


def _revisar_tamano() -> None:
    """RNT05.6 y RF14.2: si el cuerpo supera MAX_CONTENT_LENGTH se rechaza la solicitud completa."""
    try:
        largo = int(web.ctx.env.get("CONTENT_LENGTH") or 0)
    except ValueError:
        largo = 0
    if largo <= config.MAX_CONTENT_LENGTH:
        return
    _descartar_cuerpo(largo)
    if web.ctx.path == "/subir_cancion" and not _es_ajax():
        from mvc.controllers.subir_cancion import formulario_con_errores  # import local
        raise web.HTTPError("413 Request Entity Too Large", {"Content-Type": "text/html; charset=utf-8"},
                            formulario_con_errores({"archivo": archivos.MSG_TAMANO}))
    raise _responder_error("413 Request Entity Too Large", MSG_DEMASIADO_GRANDE)


def _revisar_csrf() -> None:
    """RNT06.1: todo POST debe traer el campo `csrf` igual al token de la sesión."""
    from mvc.controllers.comun import formulario  # import local: evita una importación circular
    if not seguridad.tokens_iguales(sesion.token_csrf(), formulario().get("csrf")):
        raise _responder_error("400 Bad Request", MSG_CSRF)


def procesador(handler):  # type: ignore[no-untyped-def]
    ruta = web.ctx.path
    privada = not es_publica(ruta)
    try:
        sesion.cargar()
        id_usuario = sesion.id_usuario()

        if web.ctx.method == "POST":
            _revisar_tamano()

        # RNT01: control de acceso
        if privada and id_usuario is None:
            if ruta == "/cerrar_sesion" and web.ctx.method == "POST":
                raise web.seeother("/login")  # RF05.1: sesión ya vencida, sin ningún mensaje
            avisos.poner("Inicia sesión para continuar", "info")
            raise web.seeother("/login")
        if ruta in ("/login", "/registro") and id_usuario is not None:
            raise web.seeother("/index")

        if web.ctx.method == "POST":
            _revisar_csrf()

        return handler()
    except web.HTTPError as error:
        if str(web.ctx.get("status", "")).startswith("405"):  # RF05.2: «Método no permitido»
            from mvc.services.plantillas import render  # import local
            error.data = str(render.aviso_simple("Método no permitido"))
            web.header("Content-Type", "text/html; charset=utf-8", unique=True)
        raise
    finally:
        web.header("X-Content-Type-Options", "nosniff", unique=True)
        web.header("X-Frame-Options", "SAMEORIGIN", unique=True)
        web.header("Referrer-Policy", "same-origin", unique=True)
        web.header("Content-Security-Policy", CSP, unique=True)
        # RNT01.6: que «Atrás» no muestre datos después de cerrar sesión. También en las
        # pantallas con formulario público, para que no queden tokens CSRF viejos.
        if ruta != "/aviso_privacidad":
            web.header("Cache-Control", "no-store", unique=True)
        try:
            sesion.escribir_cookie()
        except Exception as error_cookie:  # noqa: BLE001
            logger.error("No se pudo escribir la cookie de sesión: %s", type(error_cookie).__name__)
