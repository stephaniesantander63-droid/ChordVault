"""Repertorio de ejemplo: canciones que una cuenta puede tener desde el primer día.

Hay dos clases, y la diferencia es de derechos de autor:

  * FICHAS de éxitos conocidos (Måneskin, rock, pop, blues, jazz...): solo título, artista, género y, cuando se pudo
    confirmar, tono y tempo. Quedan en el estado «sin_audio». No traen grabación ni partitura (están protegidas);
    el usuario puede adjuntarles su propio MP3 y la aplicación genera la partitura (ruta /adjuntar_audio).
  * PIEZAS que sí suenan y traen partitura: música de dominio público (Beethoven, Pachelbel, canciones tradicionales)
    y composiciones originales de ChordVault. Salen de mvc/ejemplos/piezas/ (las genera herramientas/generar_ejemplos.py)
    y quedan en el estado «lista».

Sembrar es seguro de repetir: una canción que la cuenta ya tiene (mismo título y artista, sin distinguir mayúsculas)
no se vuelve a crear. Eso permite usar el botón «Cargar canciones de ejemplo» en cuentas que ya existían.
"""
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from shutil import copyfile
from typing import Any

import config
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, catalogos, formato

logger = logging.getLogger(__name__)

CARPETA: Path = config.RAIZ / "mvc" / "ejemplos"
CARPETA_PIEZAS: Path = CARPETA / "piezas"
_ID_PIEZA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _leer(ruta: Path) -> dict[str, Any]:
    return json.loads(ruta.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _fichas() -> tuple[dict[str, Any], ...]:
    return tuple(_leer(CARPETA / "fichas.json")["fichas"])


@lru_cache(maxsize=1)
def _piezas() -> tuple[dict[str, Any], ...]:
    return tuple(_leer(CARPETA_PIEZAS / "index.json")["piezas"])


def _clave(titulo: str, artista: str) -> tuple[str, str]:
    return titulo.casefold(), artista.casefold()


def catalogo() -> list[dict[str, Any]]:
    """Todos los ejemplos: primero las piezas que suenan y luego las fichas. Cada elemento trae `tipo`
    («pieza» o «ficha»), `clave` (título y artista en minúsculas) y los datos de la canción."""
    todos = [{**p, "tipo": "pieza", "clave": _clave(p["titulo"], p["artista"])} for p in _piezas()]
    todos += [{**f, "tipo": "ficha", "clave": _clave(f["titulo"], f["artista"])} for f in _fichas()]
    return todos


def pendientes(id_usuario: int) -> list[dict[str, Any]]:
    """Ejemplos que la cuenta todavía no tiene."""
    existentes = ModelListaCanciones().obtenerClaves(id_usuario)
    return [e for e in catalogo() if e["clave"] not in existentes]


def faltantes(id_usuario: int) -> int:
    return len(pendientes(id_usuario))


def _ruta_midi(id_usuario: int, clave: str) -> str:
    return f"midi/{int(id_usuario)}/ejemplo_{clave}.mid"


def _ruta_partitura(id_usuario: int, clave: str) -> str:
    return f"partituras/{int(id_usuario)}/ejemplo_{clave}.json"


def _fila(id_usuario: int, ejemplo: dict[str, Any], ahora: str) -> dict[str, Any]:
    """Fila de lista_canciones con todas las columnas (un lote exige las mismas llaves en cada fila)."""
    return {
        "id_usuario": id_usuario,
        "titulo": ejemplo["titulo"],
        "artista": ejemplo["artista"],
        "genero": ejemplo.get("genero") or None,
        "tono": ejemplo.get("tono") or None,
        "archivo_mp3": None,
        "archivo_midi": None,
        "archivo_partitura": None,
        "duracion_segundos": ejemplo.get("duracion_segundos"),
        "tempo_bpm": ejemplo.get("tempo_bpm"),
        "estado_conversion": "sin_audio",
        "mensaje_error": None,
        "fecha_subida": ahora,
    }


def _copiar_pieza(id_usuario: int, pieza: dict[str, Any]) -> tuple[str, str, str]:
    """Copia el MP3, el MIDI y la partitura de la pieza a almacen/ y regresa sus tres rutas relativas."""
    clave = pieza["id"]
    if not _ID_PIEZA.match(clave):
        raise ValueError(f"identificador de pieza no válido: {clave}")
    rutas = (archivos.ruta_relativa_audio(id_usuario), _ruta_midi(id_usuario, clave),
             _ruta_partitura(id_usuario, clave))
    origenes = (CARPETA_PIEZAS / f"{clave}.mp3", CARPETA_PIEZAS / f"{clave}.mid", CARPETA_PIEZAS / f"{clave}.json")
    copiadas: list[str] = []
    try:
        for origen, relativa in zip(origenes, rutas):
            destino = archivos.ruta_segura(relativa)
            destino.parent.mkdir(parents=True, exist_ok=True)
            copyfile(origen, destino)
            copiadas.append(relativa)
    except Exception:
        for relativa in copiadas:
            archivos.borrar_archivo(relativa)
        raise
    return rutas


def restaurar_archivos(cancion: dict[str, Any]) -> bool:
    """Vuelve a copiar a almacen/ los archivos de una PIEZA de ejemplo que la base de datos da por «lista» pero que
    no están en esta computadora. Regresa True si copió algo.

    Pasa cuando varias personas comparten el mismo proyecto de Supabase: las filas viven en la base de datos, pero
    almacen/ es local de cada equipo, así que la pieza existe en la cuenta y sus archivos no. Las piezas de ejemplo
    salen de mvc/ejemplos/piezas/, por eso se pueden reconstruir; el MP3 que subió una persona no (ese se vuelve a
    adjuntar). Nunca lanza error: si algo falla, se registra y la pantalla muestra su aviso de siempre.
    """
    if cancion.get("estado_conversion") != "lista":
        return False
    clave = _clave(cancion.get("titulo") or "", cancion.get("artista") or "")
    pieza = next((p for p in catalogo() if p["tipo"] == "pieza" and p["clave"] == clave), None)
    if pieza is None or not _ID_PIEZA.match(pieza["id"]):
        return False
    pares = (("archivo_mp3", "mp3"), ("archivo_midi", "mid"), ("archivo_partitura", "json"))
    copio = False
    for campo, extension in pares:
        relativa = cancion.get(campo)
        if not relativa or archivos.existe(relativa):
            continue
        try:
            destino = archivos.ruta_segura(relativa)
            destino.parent.mkdir(parents=True, exist_ok=True)
            copyfile(CARPETA_PIEZAS / f"{pieza['id']}.{extension}", destino)
            copio = True
        except (OSError, ValueError):
            logger.exception("No se pudo restaurar %s de la pieza de ejemplo %s", campo, pieza["id"])
    return copio


def sembrar(id_usuario: int) -> dict[str, int]:
    """Crea en la cuenta los ejemplos que le faltan. Regresa cuántas fichas y cuántas piezas se agregaron.

    Los archivos se copian primero; si la base de datos rechaza el lote, se borran y el error sube al llamador
    (así no quedan archivos sin canción). Las piezas ya traen sus archivos, por eso entran de una vez como «lista».
    """
    nuevos = pendientes(id_usuario)
    if not nuevos:
        return {"fichas": 0, "piezas": 0}
    ahora = formato.ahora_iso()
    filas: list[dict[str, Any]] = []
    archivos_copiados: list[str] = []
    try:
        for ejemplo in nuevos:
            fila = _fila(id_usuario, ejemplo, ahora)
            if ejemplo["tipo"] == "pieza":
                mp3, midi, json_ = _copiar_pieza(id_usuario, ejemplo)
                archivos_copiados += [mp3, midi, json_]
                fila.update(archivo_mp3=mp3, archivo_midi=midi, archivo_partitura=json_, estado_conversion="lista")
            filas.append(fila)
        ModelListaCanciones().insertarVarias(filas)
    except Exception:
        for relativa in archivos_copiados:
            archivos.borrar_archivo(relativa)
        raise
    piezas = sum(1 for e in nuevos if e["tipo"] == "pieza")
    return {"fichas": len(nuevos) - piezas, "piezas": piezas}


def mensaje(resultado: dict[str, int]) -> str:
    """Texto del aviso que se muestra después de cargar los ejemplos."""
    total = resultado["fichas"] + resultado["piezas"]
    if total == 0:
        return "Ya tienes todas las canciones de ejemplo"
    texto = f"Se agregaron {total} canciones de ejemplo"
    if resultado["piezas"]:
        texto += f": {resultado['piezas']} con audio y partitura y {resultado['fichas']} fichas sin audio"
    return texto


def errores_del_catalogo() -> list[str]:
    """Problemas de los archivos de ejemplo (para las pruebas): datos fuera de los catálogos o archivos que faltan."""
    problemas: list[str] = []
    vistos: set[tuple[str, str]] = set()
    for ejemplo in catalogo():
        nombre = f"{ejemplo['titulo']} - {ejemplo['artista']}"
        if ejemplo["clave"] in vistos:
            problemas.append(f"repetida: {nombre}")
        vistos.add(ejemplo["clave"])
        if len(ejemplo["titulo"]) > 100 or len(ejemplo["artista"]) > 100:
            problemas.append(f"texto demasiado largo: {nombre}")
        if ejemplo.get("genero") not in catalogos.GENEROS:
            problemas.append(f"género fuera del catálogo: {nombre}")
        if ejemplo.get("tono") and ejemplo["tono"] not in catalogos.TONOS:
            problemas.append(f"tono fuera del catálogo: {nombre}")
        if ejemplo["tipo"] == "pieza":
            for extension in ("mp3", "mid", "json"):
                if not (CARPETA_PIEZAS / f"{ejemplo['id']}.{extension}").is_file():
                    problemas.append(f"falta {ejemplo['id']}.{extension}")
    return problemas
