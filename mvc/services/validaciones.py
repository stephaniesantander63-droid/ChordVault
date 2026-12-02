"""Validaciones del servidor (RNT08). La validación del servidor es la que decide.

Cada función regresa el mensaje de error exacto del requerimiento, o una cadena vacía
si el valor es válido. Antes de validar se quitan los espacios al inicio y al final de
cada campo de texto (con limpiar); las contraseñas NO se recortan.
"""
import re
from typing import Any

from mvc.services import catalogos

MSG_NOMBRE = "El nombre debe tener entre 2 y 60 caracteres"
MSG_CORREO = "Escribe un correo válido, por ejemplo nombre@correo.com"
MSG_PASSWORD = "La contraseña debe tener de 8 a 64 caracteres, con al menos una letra y un número"
MSG_OPCION = "Selecciona una opción de la lista"

_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LETRA = re.compile(r"[^\W\d_]", re.UNICODE)
_DIGITO = re.compile(r"[0-9]")


def limpiar(valor: Any) -> str:
    """Quita los espacios del inicio y del final (RNT08). Un campo que queda vacío cuenta como vacío."""
    return valor.strip() if isinstance(valor, str) else ""


def a_entero(valor: Any) -> int | None:
    """Convierte '12' en 12. Regresa None si no es un entero (rechaza '1.5', '1e3', '', '-', '١٢')."""
    texto = limpiar(valor)
    if texto.startswith("-"):
        cuerpo = texto[1:]
        signo = -1
    else:
        cuerpo = texto
        signo = 1
    if not cuerpo or not cuerpo.isascii() or not cuerpo.isdecimal() or len(cuerpo) > 9:
        return None
    return signo * int(cuerpo)


# ------------------------------------------------------------------ cuenta (RF02, RF07, RF08)
def error_nombre(nombre: str) -> str:
    return "" if 2 <= len(nombre) <= 60 else MSG_NOMBRE


def error_correo(correo: str) -> str:
    return "" if (correo and len(correo) <= 254 and _CORREO.match(correo)) else MSG_CORREO


def error_password(password: str) -> str:
    """De 8 a 64 caracteres, con al menos una letra y un número (RNT03)."""
    if not (8 <= len(password) <= 64):
        return MSG_PASSWORD
    if not _LETRA.search(password) or not _DIGITO.search(password):
        return MSG_PASSWORD
    return ""


def error_opcion(valor: str, catalogo: list[str] | dict[Any, Any]) -> str:
    """Campo opcional que debe pertenecer a un catálogo fijo."""
    return "" if (not valor or valor in catalogo) else MSG_OPCION


# ------------------------------------------------------------------ canciones (RF12, RF25)
def error_titulo(titulo: str) -> str:
    if not titulo:
        return "El título es obligatorio"
    return "" if len(titulo) <= 100 else "El título no puede tener más de 100 caracteres"


def error_artista(artista: str) -> str:
    if not artista:
        return "El artista es obligatorio"
    return "" if len(artista) <= 100 else "El artista no puede tener más de 100 caracteres"


def validar_cancion(titulo: str, artista: str, genero: str, tono: str) -> dict[str, str]:
    """Errores de los datos de una canción (RF12 al subirla y RF25 al editarla), por campo."""
    err: dict[str, str] = {}
    if mensaje := error_titulo(titulo):
        err["titulo"] = mensaje
    if mensaje := error_artista(artista):
        err["artista"] = mensaje
    if mensaje := error_opcion(genero, catalogos.GENEROS):
        err["genero"] = mensaje
    if mensaje := error_opcion(tono, catalogos.TONOS):
        err["tono"] = mensaje
    return err


# ------------------------------------------------------------------ rutinas (RF41, RF44, RF46)
def error_nombre_rutina(nombre: str) -> str:
    if not nombre:
        return "El nombre de la rutina es obligatorio"
    return "" if len(nombre) <= 60 else "El nombre no puede tener más de 60 caracteres"


def error_descripcion_rutina(descripcion: str) -> str:
    return "" if len(descripcion) <= 200 else "La descripción no puede tener más de 200 caracteres"


def error_nombre_bloque(nombre: str) -> str:
    if not nombre:
        return "El nombre del bloque es obligatorio"
    return "" if len(nombre) <= 60 else "El nombre no puede tener más de 60 caracteres"


MSG_DURACION_BLOQUE = "La duración debe ser un número entero de 1 a 120 minutos"


def error_duracion_bloque(valor: Any) -> tuple[int | None, str]:
    numero = a_entero(valor)
    if numero is None or not (1 <= numero <= 120):
        return None, MSG_DURACION_BLOQUE
    return numero, ""


# ------------------------------------------------------------------ práctica (RF51, RF54)
def error_meta(meta: str) -> str:
    if not meta:
        return "Escribe una meta para guardarla"
    return "" if len(meta) <= 150 else "La meta no puede tener más de 150 caracteres"


def error_nota(nota: str) -> str:
    if not nota:
        return "Escribe una nota para guardarla"
    return "" if len(nota) <= 1000 else "La nota no puede tener más de 1000 caracteres"


# ------------------------------------------------------------------ secciones (RF36)
def validar_seccion(tipo: str, inicio_txt: Any, fin_txt: Any, total_compases: int) -> tuple[dict[str, Any], dict[str, str]]:
    """Valida el formulario de una sección. Regresa (datos, errores)."""
    errores: dict[str, str] = {}
    tipo = limpiar(tipo)
    inicio = a_entero(inicio_txt)
    fin = a_entero(fin_txt)

    if tipo not in catalogos.TIPOS_SECCION:
        errores["tipo"] = "Selecciona el tipo de sección"
    if inicio is None or inicio < 1:
        errores["compas_inicio"] = "El compás de inicio debe ser un número entero mayor o igual que 1"
    if fin is None:
        errores["compas_fin"] = "El compás de fin debe ser un número entero"
    elif inicio is not None and inicio >= 1 and fin < inicio:
        errores["compas_fin"] = "El compás de fin debe ser mayor o igual que el compás de inicio"

    if total_compases > 0:
        mensaje_total = f"La canción solo tiene {total_compases} compases"
        if inicio is not None and inicio > total_compases and "compas_inicio" not in errores:
            errores["compas_inicio"] = mensaje_total
        if fin is not None and fin > total_compases and "compas_fin" not in errores:
            errores["compas_fin"] = mensaje_total

    return {"tipo": tipo, "compas_inicio": inicio, "compas_fin": fin}, errores
