"""Códigos de error y manejo de fallos técnicos (RNT07).

Código = letra E + número del módulo + posición del RF dentro del módulo (2 dígitos).
Ejemplos: RF03 -> E103 y RF14 -> E203.  E999 es el error no controlado.
"""
import functools
import json
import logging
import os
import re
import traceback
from typing import Any, Callable

import web

# (módulo, primer RF, último RF)
MODULOS: tuple[tuple[int, int, int], ...] = (
    (1, 1, 11),    # Cuenta, sesión y preferencias
    (2, 12, 18),   # Carga y conversión de canciones
    (3, 19, 26),   # Repertorio
    (4, 27, 40),   # Visor de partitura y reproducción
    (5, 41, 55),   # Práctica
    (6, 56, 61),   # Estadísticas e historial
)

CODIGO_GENERAL = "E999"
MENSAJE_FALLO = "No pudimos completar la operación. Código: {codigo}. Inténtalo de nuevo."


def codigo_rf(rf: int | str) -> str:
    """Convierte 'RF24' (o 24) en su código de error, por ejemplo 'E306'."""
    numero = int(str(rf).upper().replace("RF", ""))
    for modulo, primero, ultimo in MODULOS:
        if primero <= numero <= ultimo:
            return f"E{modulo}{numero - primero + 1:02d}"
    return CODIGO_GENERAL


def mensaje_fallo(codigo: str) -> str:
    return MENSAJE_FALLO.format(codigo=codigo)


_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _sanear(texto: str) -> str:
    """Quita correos del texto antes de escribirlo en el log (RNT07: no se registran correos)."""
    return _CORREO.sub("[correo]", texto)


def _ubicacion(error: BaseException) -> str:
    """«archivo.py:123 en funcion» del último punto del código donde ocurrió el fallo (ayuda a depurar
    sin escribir la traza completa, que podría traer datos del usuario)."""
    try:
        marcos = traceback.extract_tb(error.__traceback__)
        if marcos:
            ultimo = marcos[-1]
            return f"{os.path.basename(ultimo.filename)}:{ultimo.lineno} en {ultimo.name}"
    except Exception:  # noqa: BLE001
        pass
    return "-"


def pista(error: BaseException) -> str:
    """Una pista en español para quien instala el proyecto cuando el fallo viene de la conexión con Supabase
    (URL equivocada, tablas sin crear, llave inválida). Regresa '' si el fallo no es de ese tipo."""
    texto = str(error).lower()
    codigo = str(getattr(error, "code", "") or "")
    if type(error).__name__ in ("ConnectError", "ConnectTimeout", "gaierror") or "getaddrinfo" in texto:
        return "no se pudo llegar a Supabase: revisa SUPABASE_URL en .env y tu conexión a internet"
    if codigo in ("PGRST205", "42P01") or "schema cache" in texto or "does not exist" in texto:
        return "la tabla no existe todavía: pega sql/chordvault.sql en el SQL Editor de Supabase y presiona Run"
    if codigo == "42501" or "permission denied" in texto:
        return "Supabase no deja usar la tabla: ejecuta de nuevo sql/chordvault.sql (incluye los permisos para anon)"
    if "invalid api key" in texto or codigo.startswith("PGRST30"):
        return "la llave no es válida: copia otra vez la anon/publishable key en SUPABASE_KEY"
    return ""


def registrar(logger: logging.Logger, codigo: str, error: BaseException, id_usuario: int | None = None) -> None:
    """Escribe el detalle técnico en logs/chordvault.log (fecha y nivel los pone el formato del log)."""
    ayuda = pista(error)
    logger.error(
        "%s | usuario=%s | %s: %s | %s%s",
        codigo,
        id_usuario if id_usuario is not None else "-",
        type(error).__name__,
        _sanear(str(error)),
        _ubicacion(error),
        f" | pista: {ayuda}" if ayuda else "",
    )


def _id_usuario_actual() -> int | None:
    try:
        from mvc.services import sesion  # import local: evita una importación circular
        return sesion.id_usuario()
    except Exception:
        return None


def respuesta_error(codigo: str, como_json: bool = False) -> str:
    """Arma la respuesta de error: el usuario solo ve el mensaje con su código."""
    web.ctx.status = "500 Internal Server Error"
    texto = mensaje_fallo(codigo)
    if como_json:
        web.header("Content-Type", "application/json; charset=utf-8", unique=True)
        return json.dumps({"ok": False, "mensaje": texto, "codigo": codigo}, ensure_ascii=False)
    from mvc.services.plantillas import render  # import local: evita una importación circular
    web.header("Content-Type", "text/html; charset=utf-8", unique=True)
    return str(render.error(texto, codigo))


def capturar(rf: int | str, como_json: bool = False) -> Callable[..., Any]:
    """Decorador de GET/POST: envuelve la lógica en try/except con el código del RF (RNT07).

    Las redirecciones y los 404 (web.HTTPError) pasan sin tocarse.
    """
    codigo = codigo_rf(rf)

    def decorador(funcion: Callable[..., Any]) -> Callable[..., Any]:
        logger = logging.getLogger(funcion.__module__)

        @functools.wraps(funcion)
        def envoltura(*args: Any, **kwargs: Any) -> Any:
            try:
                return funcion(*args, **kwargs)
            except web.HTTPError:
                raise
            except Exception as error:  # noqa: BLE001 - es justamente la red de seguridad del controlador
                registrar(logger, codigo, error, _id_usuario_actual())
                return respuesta_error(codigo, como_json)

        return envoltura

    return decorador
