"""MIDI -> JSON de VexFlow (RF16, RTT04, RTT05).

El JSON tiene la estructura de RTT04:

    {"version": 1, "tempo_bpm": 96, "compas": "4/4", "duracion_segundos": 225.4,
     "compases": [{"numero": 1, "inicio_s": 0.0, "fin_s": 2.5,
                   "notas": [{"claves": ["c/4", "e/4", "g/4"], "duracion": "q"}]}]}

Extensiones que usa esta versión (VexFlow las entiende y el visor las lee):
  * `duracion` con una «r» al final es un silencio: «qr» (silencio de negra), «wr» (compás vacío).
  * `instrumento`: «guitarra» o «piano» (y `clave`: «sol»). Las alturas del JSON son las que SUENAN.
      - Guitarra: un solo pentagrama; el visor lo escribe una octava más arriba y marca el «8» bajo la clave,
        como se lee la guitarra.
      - Piano: pentagrama doble. `notas` es la mano derecha (clave de sol, do central y más agudo) y `notas_graves`
        la mano izquierda (clave de fa), con los mismos compases y la misma duración en cada mano.
    Los archivos de versiones anteriores (sin `instrumento`, algunos con clave de «fa») se siguen leyendo igual.
La partitura es una aproximación: el compás es siempre 4/4 y las duraciones se ajustan a
redonda, blanca, negra, corchea o semicorchea (RTT05.4).
"""
import logging
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from mvc.services import archivos
from mvc.services.audio_midi import MSG_PARTITURA, TEMPO_POR_OMISION, ErrorConversion
from mvc.services.instrumentos import DIVISION_PIANO, GUITARRA, Perfil

logger = logging.getLogger(__name__)

NOMBRES_NOTAS = ("c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b")
RANURAS_POR_COMPAS = 16                       # un compás 4/4 son 16 semicorcheas
VALOR_POR_RANURAS = {16: "w", 8: "h", 4: "q", 2: "8", 1: "16"}
MAX_COMPASES = 3000

# Lectura y validación del JSON (RF27, flujo alternativo 2)
_CLAVE_VEXFLOW = re.compile(r"^[a-g]#?/(?:10|[0-9])$")
_DURACIONES = {"w", "h", "q", "8", "16"}
CLAVES_MUSICALES = ("sol", "fa")


class ErrorPartitura(ValueError):
    """El archivo JSON de la partitura no existe, no se puede leer o su estructura no es la de RTT04."""


def clave_vexflow(nota_midi: int) -> str:
    """60 -> «c/4», 54 -> «f#/3» (RF16.3)."""
    return f"{NOMBRES_NOTAS[nota_midi % 12]}/{nota_midi // 12 - 1}"


def leer_notas(ruta_midi: Path) -> list[tuple[float, float, int]]:
    """Notas del MIDI como (inicio_s, fin_s, altura), ordenadas por inicio (RF16.2).

    mido entrega los mensajes de todas las pistas mezclados y con el tiempo ya en segundos
    (considera los cambios de tempo). El canal 10 (índice 9) es percusión y se ignora.
    """
    import mido
    abiertas: dict[tuple[int, int], list[float]] = defaultdict(list)
    notas: list[tuple[float, float, int]] = []
    reloj = 0.0
    for mensaje in mido.MidiFile(str(ruta_midi)):
        reloj += mensaje.time
        if mensaje.type not in ("note_on", "note_off") or getattr(mensaje, "channel", 0) == 9:
            continue
        llave = (mensaje.channel, mensaje.note)
        if mensaje.type == "note_on" and mensaje.velocity > 0:
            abiertas[llave].append(reloj)
        elif abiertas[llave]:
            inicio = abiertas[llave].pop(0)
            notas.append((inicio, max(reloj, inicio + 0.01), mensaje.note))
    for (_canal, altura), inicios in abiertas.items():      # notas que nunca se cerraron
        for inicio in inicios:
            notas.append((inicio, reloj if reloj > inicio else inicio + 0.25, altura))
    notas.sort(key=lambda n: (n[0], n[2]))
    return notas


def tempo_del_midi(ruta_midi: Path) -> int:
    """Tempo (pulsos por minuto) del primer mensaje set_tempo del MIDI, o 120 si no trae."""
    import mido
    for pista in mido.MidiFile(str(ruta_midi)).tracks:
        for mensaje in pista:
            if mensaje.type == "set_tempo":
                return int(round(mido.tempo2bpm(mensaje.tempo)))
    return TEMPO_POR_OMISION


def _duracion_estandar(deseadas: int, disponibles: int) -> int:
    """Ranuras de la duración válida (16, 8, 4, 2 o 1) más cercana a `deseadas` sin pasar de `disponibles`."""
    candidatas = [v for v in VALOR_POR_RANURAS if v <= max(1, disponibles)]
    return min(candidatas, key=lambda v: (abs(v - deseadas), v))


def _silencios(ranuras: int) -> list[dict[str, Any]]:
    """Reparte un silencio en duraciones válidas: 5 ranuras -> negra + semicorchea."""
    salida = []
    for valor in (16, 8, 4, 2, 1):
        while ranuras >= valor:
            salida.append({"claves": ["b/4"], "duracion": VALOR_POR_RANURAS[valor] + "r"})
            ranuras -= valor
    return salida


def total_compases_esperado(notas: list[tuple[float, float, int]], tempo_bpm: int) -> int:
    """RF16.6: duración del MIDI entre la duración de un compás, redondeada hacia arriba."""
    compas_s = 4 * 60.0 / tempo_bpm
    fin = max((n[1] for n in notas), default=0.0)
    return max(1, math.ceil(round(fin / compas_s, 6)))


def _agrupar(notas: list[tuple[float, float, int]], ranura: float,
             total: int) -> tuple[dict[int, dict[str, Any]], dict[int, list[int]]]:
    """Agrupa por instante de inicio: las notas que suenan juntas forman un acorde (RF16.4)."""
    grupos: dict[int, dict[str, Any]] = {}
    for inicio, fin, altura in notas:
        primera = min(int(round(inicio / ranura)), total * RANURAS_POR_COMPAS - 1)
        ultima = max(primera + 1, int(round(fin / ranura)))
        grupo = grupos.setdefault(primera, {"alturas": set(), "fin": primera + 1})
        grupo["alturas"].add(altura)
        grupo["fin"] = max(grupo["fin"], ultima)
    por_compas: dict[int, list[int]] = defaultdict(list)
    for primera in sorted(grupos):
        por_compas[primera // RANURAS_POR_COMPAS].append(primera)
    return grupos, por_compas


def _figuras_del_compas(grupos: dict[int, dict[str, Any]], por_compas: dict[int, list[int]],
                        indice: int) -> list[dict[str, Any]]:
    """Notas y silencios de un compás (siempre suman 16 semicorcheas)."""
    base = indice * RANURAS_POR_COMPAS
    instantes = por_compas.get(indice, [])
    figuras: list[dict[str, Any]] = []
    ocupado = 0
    for posicion, primera in enumerate(instantes):
        lugar = primera - base
        if lugar > ocupado:
            figuras += _silencios(lugar - ocupado)
        siguiente = instantes[posicion + 1] - base if posicion + 1 < len(instantes) else RANURAS_POR_COMPAS
        disponibles = siguiente - lugar
        deseadas = min(grupos[primera]["fin"] - primera, disponibles)
        ranuras = _duracion_estandar(deseadas, disponibles)
        figuras.append({"claves": [clave_vexflow(a) for a in sorted(grupos[primera]["alturas"])],
                        "duracion": VALOR_POR_RANURAS[ranuras]})
        ocupado = lugar + ranuras
    if not figuras:
        return [{"claves": ["b/4"], "duracion": "wr"}]                 # compás sin notas
    if ocupado < RANURAS_POR_COMPAS:
        figuras += _silencios(RANURAS_POR_COMPAS - ocupado)
    return figuras


def construir(notas: list[tuple[float, float, int]], tempo_bpm: int, duracion_audio: float | None,
              perfil: Perfil = GUITARRA) -> dict[str, Any]:
    """Arma el diccionario JSON de la partitura con TODOS los compases, sin omitir ninguno (RF16.4).

    Guitarra: un solo pentagrama (`notas`). Piano: pentagrama doble; las notas desde el do central (60) van a la
    mano derecha (`notas`) y las más graves a la izquierda (`notas_graves`).
    """
    pulso = 60.0 / tempo_bpm
    ranura = pulso / 4.0
    compas_s = pulso * 4
    total = min(MAX_COMPASES, total_compases_esperado(notas, tempo_bpm))

    if perfil.pentagrama_doble:
        derecha = _agrupar([n for n in notas if n[2] >= DIVISION_PIANO], ranura, total)
        izquierda = _agrupar([n for n in notas if n[2] < DIVISION_PIANO], ranura, total)
    else:
        derecha = _agrupar(notas, ranura, total)
        izquierda = None

    compases: list[dict[str, Any]] = []
    for indice in range(total):
        compas: dict[str, Any] = {
            "numero": indice + 1,
            "inicio_s": round(indice * compas_s, 3),
            "fin_s": round((indice + 1) * compas_s, 3),
            "notas": _figuras_del_compas(*derecha, indice),
        }
        if izquierda is not None:
            compas["notas_graves"] = _figuras_del_compas(*izquierda, indice)
        compases.append(compas)

    fin_midi = max((n[1] for n in notas), default=0.0)
    return {
        "version": 1,
        "tempo_bpm": int(tempo_bpm),
        "compas": "4/4",
        "duracion_segundos": round(float(duracion_audio if duracion_audio else fin_midi), 1),
        "clave": "sol",
        "instrumento": perfil.clave,
        "compases": compases,
    }


def generar(id_usuario: int, id_cancion: int, ruta_midi: Path, tempo_bpm: int | None,
            duracion_audio: float | None, perfil: Perfil = GUITARRA) -> tuple[str, int]:
    """RF16: lee el MIDI, escribe almacen/partituras/{id_usuario}/{id_cancion}.json y lo comprueba.

    Regresa (ruta relativa del JSON, cantidad de compases). Si algo falla borra el JSON incompleto y
    lanza ErrorConversion con «No pudimos generar la partitura».
    """
    relativa = archivos.ruta_relativa_partitura(id_usuario, id_cancion)
    try:
        notas = leer_notas(ruta_midi)
        if not notas:
            raise ValueError("El MIDI no tiene notas")
        tempo = int(tempo_bpm) if tempo_bpm and 30 <= int(tempo_bpm) <= 300 else tempo_del_midi(ruta_midi)
        documento = construir(notas, tempo, duracion_audio, perfil)
        archivos.guardar_json(relativa, documento)

        esperado = min(MAX_COMPASES, total_compases_esperado(notas, tempo))       # RF16.6
        guardado = archivos.leer_json(relativa)
        if not guardado["compases"] or len(guardado["compases"]) < esperado:
            raise ValueError(f"El JSON tiene {len(guardado['compases'])} compases y se esperaban {esperado}")
        return relativa, len(guardado["compases"])
    except Exception as error:  # noqa: BLE001 - RF16 flujo alternativo 1 y 2
        logger.error("No se pudo generar la partitura de la canción %s: %s: %s",
                     id_cancion, type(error).__name__, error)
        archivos.borrar_archivo(relativa)
        raise ErrorConversion(MSG_PARTITURA) from error


# ---------------------------------------------------------------- lectura y validación (RF27, RF36)
def _es_numero(valor: Any) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def _nota_valida(nota: Any) -> bool:
    if not isinstance(nota, dict):
        return False
    claves, duracion = nota.get("claves"), nota.get("duracion")
    if not isinstance(claves, list) or not claves or not all(isinstance(c, str) and _CLAVE_VEXFLOW.match(c) for c in claves):
        return False
    return isinstance(duracion, str) and duracion.removesuffix("r") in _DURACIONES


def _compas_valido(compas: Any, piano: bool = False) -> bool:
    if not isinstance(compas, dict):
        return False
    numero, inicio, fin, notas = compas.get("numero"), compas.get("inicio_s"), compas.get("fin_s"), compas.get("notas")
    if not isinstance(numero, int) or isinstance(numero, bool) or numero < 1:
        return False
    if not (_es_numero(inicio) and _es_numero(fin)) or inicio < 0 or fin < inicio:
        return False
    if not (isinstance(notas, list) and all(_nota_valida(n) for n in notas)):
        return False
    if piano:                                                   # pentagrama doble: la mano izquierda también debe venir
        graves = compas.get("notas_graves")
        return isinstance(graves, list) and all(_nota_valida(n) for n in graves)
    return True


def documento_valido(datos: Any) -> bool:
    """True si `datos` tiene la estructura de RTT04 que necesita el visor para dibujar sin fallar."""
    if not isinstance(datos, dict):
        return False
    compases = datos.get("compases")
    if not isinstance(compases, list) or len(compases) > MAX_COMPASES:
        return False
    if datos.get("clave", "sol") not in CLAVES_MUSICALES:
        return False
    if datos.get("instrumento") not in (None, "guitarra", "piano"):
        return False
    duracion = datos.get("duracion_segundos")
    if duracion is not None and not _es_numero(duracion):
        return False
    piano = datos.get("instrumento") == "piano"
    return all(_compas_valido(c, piano) for c in compases)


def leer_documento(relativa: str | None) -> dict[str, Any]:
    """Lee almacen/partituras/... y lo valida. Lanza ErrorPartitura si no existe, no es JSON o está mal armado."""
    if not relativa:
        raise ErrorPartitura("La canción no tiene archivo de partitura registrado")
    try:
        datos = archivos.leer_json(relativa)
    except FileNotFoundError as error:
        raise ErrorPartitura("El archivo de la partitura no existe") from error
    except (OSError, ValueError) as error:       # JSON roto, texto que no es UTF-8, ruta fuera de almacen/
        raise ErrorPartitura(f"El archivo de la partitura no se puede leer: {type(error).__name__}") from error
    if not documento_valido(datos):
        raise ErrorPartitura("La estructura del archivo de la partitura no es válida")
    return datos
