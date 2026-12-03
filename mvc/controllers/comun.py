"""Funciones compartidas por los controladores.

Cada acción de la aplicación vive en su propio archivo (un RF por controlador); aquí solo
está lo que todos reutilizan: leer el formulario, responder JSON, redirigir con aviso y
mostrar «No encontrado» (RNT02).
"""
import json
from pathlib import Path
from typing import Any

import web

from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_rutinas import ModelRutinas
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import archivos, avisos, ejemplos, errores, seguridad, sesion
from mvc.services.errores import capturar  # noqa: F401  (se reexporta para los controladores)
from mvc.services.plantillas import parcial, render  # noqa: F401
from mvc.services.validaciones import limpiar

JSON_UTF8 = "application/json; charset=utf-8"
HTML_UTF8 = "text/html; charset=utf-8"


DUPLICADO = "23505"       # código de Postgres para «ya existe» (índice o restricción única)


def es_duplicado(error: BaseException) -> bool:
    """True si la base rechazó el INSERT o el UPDATE porque el valor ya existe (índice único). Dos envíos casi
    simultáneos pueden pasar la revisión previa del controlador; la base de datos es la que los detiene."""
    return getattr(error, "code", None) == DUPLICADO


def usuario() -> int:
    """id del usuario de la sesión. Las rutas privadas ya pasaron por pipeline.procesador."""
    id_usuario = sesion.id_usuario()
    if id_usuario is None:  # no debería ocurrir; es una segunda barrera
        avisos.poner("Inicia sesión para continuar", "info")
        raise web.seeother("/login")
    return id_usuario


def formulario() -> web.Storage:
    """Lee web.input() una sola vez por petición (un formulario multipart no se puede releer).

    `archivo={}` le pide a web.py que entregue el archivo subido completo (nombre, tipo y contenido);
    sin eso solo entrega sus bytes y se pierde el nombre, que se necesita para revisar la extensión.
    """
    if "cv_form" not in web.ctx:
        web.ctx.cv_form = web.input(archivo={})
    return web.ctx.cv_form


def texto(form: web.Storage, nombre: str) -> str:
    """Campo de texto sin espacios al inicio ni al final (RNT08)."""
    return limpiar(form.get(nombre))


def redirigir(ruta: str, aviso: str | None = None, tipo: str = "exito") -> None:
    """Redirige (303) y, si se indica, deja un aviso para la pantalla siguiente."""
    if aviso:
        avisos.poner(aviso, tipo)
    raise web.seeother(ruta)


# ------------------------------------------------------------------ respuestas JSON
def _poner_tipo(tipo: str) -> None:
    """Fija el Content-Type de la respuesta. Si antes se renderizó una plantilla (por ejemplo la lista de
    canciones que viaja dentro del JSON), web.py ya puso text/html: ese encabezado se reemplaza."""
    web.ctx.headers = [(k, v) for k, v in web.ctx.headers if k.lower() != "content-type"]
    web.header("Content-Type", tipo)


def _tipo_json() -> None:
    _poner_tipo(JSON_UTF8)


def json_ok(**datos: Any) -> str:
    _tipo_json()
    return json.dumps({"ok": True, **datos}, ensure_ascii=False)


def json_error(mensaje: str, estado: str = "400 Bad Request", **datos: Any) -> str:
    web.ctx.status = estado
    _tipo_json()
    return json.dumps({"ok": False, "mensaje": mensaje, **datos}, ensure_ascii=False)


# ------------------------------------------------------------------ 404
class NoEncontrado(web.HTTPError):
    """Pantalla «No encontrado» con código 404. Se usa igual cuando el registro no existe y
    cuando es de otro usuario, para no revelar si existe (RNT02.3)."""

    def __init__(self) -> None:
        cuerpo = str(render.no_encontrado())
        super().__init__("404 Not Found", {"Content-Type": HTML_UTF8}, cuerpo)


class NoEncontradoJson(web.HTTPError):
    """El mismo «No encontrado» (404) para las rutas que consulta JavaScript: responde JSON."""

    def __init__(self) -> None:
        cuerpo = json.dumps({"ok": False, "mensaje": "No encontrado"}, ensure_ascii=False)
        super().__init__("404 Not Found", {"Content-Type": JSON_UTF8}, cuerpo)


def no_encontrado() -> None:
    raise NoEncontrado()


def no_encontrado_json() -> str:
    """Respuesta «No encontrado» para las acciones de JavaScript."""
    return json_error("No encontrado", "404 Not Found")


def id_firmado(token: str | None, como_json: bool = False) -> int:
    """Id numérico de un token firmado de la URL («12:firma»).

    Si el token falta, fue alterado o no se entiende, se responde «No encontrado» igual que cuando
    el registro no existe (RNT02.3): así no se puede adivinar qué ids existen.
    """
    id_registro = seguridad.validar_hash(token)
    if id_registro is None:
        raise (NoEncontradoJson() if como_json else NoEncontrado())
    return id_registro


def cancion_propia(token: str | None, como_json: bool = False) -> dict[str, Any]:
    """Canción del usuario de la sesión, o «No encontrado» si el token no sirve, no existe o es de
    otro usuario (RNT02): la consulta siempre incluye el id del usuario."""
    cancion = ModelListaCanciones().buscarCancion(id_firmado(token, como_json), usuario())
    if cancion is None:
        raise (NoEncontradoJson() if como_json else NoEncontrado())
    ejemplos.restaurar_archivos(cancion)      # pieza de ejemplo sin sus archivos en este equipo: se vuelve a copiar
    return cancion


def rutina_propia(token: str | None, como_json: bool = False) -> dict[str, Any]:
    """Rutina del usuario de la sesión, o «No encontrado» si el token no sirve, no existe o es ajena (RNT02)."""
    rutina = ModelRutinas().buscarRutina(id_firmado(token, como_json), usuario())
    if rutina is None:
        raise (NoEncontradoJson() if como_json else NoEncontrado())
    return rutina


def sesion_propia(token: str | None, como_json: bool = False) -> dict[str, Any]:
    """Sesión de práctica del usuario de la sesión, o «No encontrado» (RNT02)."""
    sesion_practica = ModelSesionesPractica().buscarSesion(id_firmado(token, como_json), usuario())
    if sesion_practica is None:
        raise (NoEncontradoJson() if como_json else NoEncontrado())
    return sesion_practica


# ------------------------------------------------------------------ entrega de archivos protegidos (RNT02, RTT04)
def ruta_de_archivo(cancion: dict[str, Any], campo: str, como_json: bool = False) -> Path:
    """Archivo guardado en almacen/ que la fila de la canción registra en `campo`, o «No encontrado».

    La ruta sale de la base de datos (nunca de lo que escribe el usuario) y se valida para que quede
    dentro de almacen/ (RNT05).
    """
    relativa = cancion.get(campo)
    if not relativa or not archivos.existe(relativa):
        raise (NoEncontradoJson() if como_json else NoEncontrado())
    return archivos.ruta_segura(relativa)


def entregar_archivo(ruta: Path, tipo: str, con_rangos: bool = False, descarga: str | None = None) -> Any:
    """Responde con el contenido de un archivo y su tipo de contenido.

    con_rangos=True atiende «Range: bytes=...» con 206 (el reproductor de audio lo necesita para mover la
    barra de progreso); un rango fuera del archivo se responde 416. El archivo se entrega por partes.
    """
    tamano = ruta.stat().st_size
    _poner_tipo(tipo)
    if descarga:
        web.header("Content-Disposition", f'attachment; filename="{descarga}"')
    rango = None
    if con_rangos:
        web.header("Accept-Ranges", "bytes")
        try:
            rango = archivos.rango_solicitado(web.ctx.env.get("HTTP_RANGE"), tamano)
        except archivos.RangoNoSatisfacible:
            web.ctx.status = "416 Requested Range Not Satisfiable"
            web.header("Content-Range", f"bytes */{tamano}")
            web.header("Content-Length", "0")
            return b""
    if rango is not None:
        primero, ultimo = rango
        web.ctx.status = "206 Partial Content"
        web.header("Content-Range", f"bytes {primero}-{ultimo}/{tamano}")
        web.header("Content-Length", str(ultimo - primero + 1))
        return archivos.leer_en_bloques(ruta, primero, ultimo)
    web.header("Content-Length", str(tamano))
    return archivos.leer_en_bloques(ruta, 0, tamano - 1) if tamano else b""
