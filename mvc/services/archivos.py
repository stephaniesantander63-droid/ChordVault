"""Almacenamiento y validación de archivos de audio, MIDI y partitura (RNT05, RTT04).

Todo vive dentro de almacen/ (fuera de static/) y solo se entrega por rutas protegidas.
Las rutas se construyen con pathlib y se validan: la ruta resuelta debe quedar dentro de almacen/.
El nombre que escribió el usuario nunca se usa como ruta.
"""
import json
import logging
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

import config

logger = logging.getLogger(__name__)

MSG_FORMATO = "El archivo debe ser un MP3 válido (.mp3)"
MSG_VACIO = "El archivo está vacío"
MSG_TAMANO = f"El archivo supera el límite de {config.MAX_MB} MB"
MSG_SIN_ARCHIVO = "Selecciona un archivo MP3"

SUBCARPETAS = ("audio", "midi", "partituras")


def asegurar_carpetas() -> None:
    """Crea almacen/audio, almacen/midi y almacen/partituras si no existen."""
    for nombre in SUBCARPETAS:
        (config.ALMACEN_DIR / nombre).mkdir(parents=True, exist_ok=True)


def ruta_segura(relativa: str | Path) -> Path:
    """Resuelve una ruta relativa a almacen/ y comprueba que no se salga de esa carpeta."""
    base = config.ALMACEN_DIR.resolve()
    destino = (base / relativa).resolve()
    if destino != base and not destino.is_relative_to(base):
        raise ValueError("La ruta queda fuera de almacen/")
    return destino


# ------------------------------------------------------------------ validaciones (RF13, RF14)
def validar_formato_mp3(nombre_archivo: str, contenido: bytes) -> str:
    """RF13: extensión .mp3 y primeros bytes. Regresa el mensaje de error o '' si es válido."""
    if not nombre_archivo.lower().endswith(".mp3"):
        return MSG_FORMATO
    if len(contenido) == 0:
        return MSG_VACIO
    if contenido[:3] == b"ID3":
        return ""
    # Encabezado de trama MPEG: primer byte 0xFF y los tres bits superiores del segundo en 1
    if len(contenido) >= 2 and contenido[0] == 0xFF and (contenido[1] & 0xE0) == 0xE0:
        return ""
    return MSG_FORMATO


def validar_tamano(bytes_totales: int) -> str:
    """RF14: no más de MAX_MB (20 MB = 20 971 520 bytes)."""
    return MSG_TAMANO if bytes_totales > config.MAX_BYTES else ""


# ------------------------------------------------------------------ rutas
def ruta_relativa_audio(id_usuario: int) -> str:
    """audio/{id_usuario}/{marca_de_tiempo}_{uuid4}.mp3 (RNT05.3)."""
    return f"audio/{int(id_usuario)}/{int(time.time())}_{uuid.uuid4()}.mp3"


def ruta_relativa_midi(id_usuario: int, id_cancion: int) -> str:
    return f"midi/{int(id_usuario)}/{int(id_cancion)}.mid"


def ruta_relativa_partitura(id_usuario: int, id_cancion: int) -> str:
    return f"partituras/{int(id_usuario)}/{int(id_cancion)}.json"


# ------------------------------------------------------------------ lectura y escritura
def guardar_audio(id_usuario: int, contenido: bytes) -> str:
    """Guarda el MP3 y regresa su ruta relativa a almacen/."""
    relativa = ruta_relativa_audio(id_usuario)
    destino = ruta_segura(relativa)
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        destino.write_bytes(contenido)
    except Exception:
        borrar_archivo(relativa)          # disco lleno o sin permisos: no se deja un MP3 a medias
        raise
    return relativa


def guardar_json(relativa: str, datos: dict[str, Any]) -> Path:
    destino = ruta_segura(relativa)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return destino


def leer_json(relativa: str) -> dict[str, Any]:
    return json.loads(ruta_segura(relativa).read_text(encoding="utf-8"))


def existe(relativa: str | None) -> bool:
    if not relativa:
        return False
    try:
        return ruta_segura(relativa).is_file()
    except ValueError:
        return False


# ------------------------------------------------------------------ borrado (RNT05.5)
def borrar_archivo(relativa: str | None) -> bool:
    """Borra un archivo con Path.exists() y unlink(). Si falla, lo registra y regresa False
    (el usuario no ve el error)."""
    if not relativa:
        return True
    try:
        ruta = ruta_segura(relativa)
        if ruta.exists():
            ruta.unlink()
        return True
    except Exception as error:  # noqa: BLE001
        logger.error("No se pudo borrar un archivo de almacen/: %s: %s", type(error).__name__, error)
        return False


def borrar_carpetas_usuario(id_usuario: int) -> bool:
    """Borra almacen/audio/{id}, almacen/midi/{id} y almacen/partituras/{id} (RF09)."""
    todo_bien = True
    for subcarpeta in SUBCARPETAS:
        try:
            carpeta = ruta_segura(f"{subcarpeta}/{int(id_usuario)}")
            if carpeta.exists():
                shutil.rmtree(carpeta)
        except Exception as error:  # noqa: BLE001
            todo_bien = False
            logger.error("No se pudo borrar la carpeta %s del usuario: %s: %s",
                         subcarpeta, type(error).__name__, error)
    return todo_bien


# ------------------------------------------------------------------ rangos HTTP (RF28 a RF33)
class RangoNoSatisfacible(ValueError):
    """La cabecera Range pide bytes que no existen en el archivo (se responde 416)."""


_RANGO = re.compile(r"^bytes=(\d*)-(\d*)$")
_MAX_DIGITOS = 18


def rango_solicitado(cabecera: str | None, tamano: int) -> tuple[int, int] | None:
    """Interpreta «Range: bytes=...» de una sola parte. Regresa (primer byte, último byte) o None.

    El navegador pide trozos del MP3 al adelantar o mover la barra de progreso; sin esto el audio no se
    puede mover de posición en Safari y en Chrome para Android.
      - None: no hay Range, no se entiende o pide varias partes: se manda el archivo completo (200).
      - RangoNoSatisfacible: el primer byte queda fuera del archivo (416).
    """
    if not cabecera or tamano <= 0:
        return None
    coincidencia = _RANGO.match(cabecera.strip().replace(" ", ""))
    if not coincidencia:
        return None
    inicio_txt, fin_txt = coincidencia.groups()
    if not inicio_txt and not fin_txt:
        return None
    if not inicio_txt:                                    # «bytes=-500»: los últimos 500 bytes
        ultimos = int(fin_txt) if len(fin_txt) <= _MAX_DIGITOS else tamano
        if ultimos == 0:
            raise RangoNoSatisfacible("Se pidieron 0 bytes finales")
        return max(0, tamano - ultimos), tamano - 1
    if len(inicio_txt) > _MAX_DIGITOS or int(inicio_txt) >= tamano:
        raise RangoNoSatisfacible("El rango empieza después del final del archivo")
    inicio = int(inicio_txt)
    if not fin_txt or len(fin_txt) > _MAX_DIGITOS:
        return inicio, tamano - 1
    fin = int(fin_txt)
    if fin < inicio:                                      # rango mal formado: se ignora (RFC 7233)
        return None
    return inicio, min(fin, tamano - 1)


def leer_en_bloques(ruta: Path, inicio: int, fin: int, bloque: int = 64 * 1024):
    """Entrega los bytes inicio..fin (incluidos) por partes de 64 KB, sin cargar el archivo completo."""
    with ruta.open("rb") as archivo:
        archivo.seek(inicio)
        restante = fin - inicio + 1
        while restante > 0:
            datos = archivo.read(min(bloque, restante))
            if not datos:
                break
            restante -= len(datos)
            yield datos
