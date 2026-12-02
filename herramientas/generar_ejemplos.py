"""Genera las piezas de ejemplo que SÍ suenan: mvc/ejemplos/piezas/<id>.mp3, .mid y .json (+ index.json).

Solo se usa al desarrollar; la aplicación ya trae los archivos generados y no necesita ejecutarlo.

    python herramientas/generar_ejemplos.py

Las piezas son de dominio público (Beethoven, Pachelbel y canciones tradicionales) o composiciones originales
de ChordVault; no hay ninguna grabación ni partitura con derechos de autor. Cada pieza se escribe como una lista
de notas y de ella salen las tres cosas, así que el audio, el MIDI y la partitura siempre coinciden:

    notas  ->  MP3 (síntesis con numpy + lameenc)
           ->  MIDI (audio_midi.escribir_midi)
           ->  JSON de VexFlow (partitura.construir, el mismo motor que usan las canciones que sube el usuario)

Todas son monofónicas y en 4/4 (el motor de partitura solo entiende 4/4). Para escribir una melodía se usa un texto
con «nota:pulsos»: «F#4:1 G4:0.5 R:0.5» = fa# negra, sol corchea, silencio de corchea.
"""
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

from audio_prueba import FRECUENCIA, sintetizar  # noqa: E402
from mvc.services import audio_midi, partitura  # noqa: E402

DESTINO = RAIZ / "mvc" / "ejemplos" / "piezas"
VELOCIDAD = 90
_SEMITONOS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ALTERACION = {"#": 1, "b": -1, "": 0}


def midi(nombre: str) -> int:
    """«F#4» -> 66, «Bb3» -> 58."""
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d)", nombre)
    if not m:
        raise ValueError(f"nota no válida: {nombre}")
    return 12 * (int(m.group(3)) + 1) + _SEMITONOS[m.group(1)] + _ALTERACION[m.group(2)]


def compases(*texto: str) -> list[tuple[float, float, int]]:
    """Una cadena por compás. Cada compás debe sumar exactamente 4 pulsos. Regresa (inicio, duración, midi) en pulsos."""
    notas: list[tuple[float, float, int]] = []
    cursor = 0.0
    for numero, compas in enumerate(texto, 1):
        suma = 0.0
        for ficha in compas.split():
            nombre, pulsos = ficha.split(":")
            duracion = float(pulsos)
            if nombre != "R":
                notas.append((cursor + suma, duracion, midi(nombre)))
            suma += duracion
        if abs(suma - 4.0) > 1e-9:
            raise ValueError(f"el compás {numero} suma {suma} pulsos y debe sumar 4: {compas}")
        cursor += 4.0
    return notas


def arpegios(acordes: list[tuple[int, int, int]], patron: list[int]) -> list[str]:
    """Un compás de 8 corcheas por acorde. patron usa 0=fundamental, 1=tercera, 2=quinta, 3=fundamental una octava arriba."""
    salida = []
    for raiz, tercera, quinta in acordes:
        alturas = (raiz, tercera, quinta, raiz + 12)
        salida.append(" ".join(f"{_nombre(alturas[i])}:0.5" for i in patron))
    return salida


def _nombre(altura: int) -> str:
    nombres = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    return f"{nombres[altura % 12]}{altura // 12 - 1}"


# ------------------------------------------------------------------------------------------------ piezas
def himno_alegria() -> list[str]:
    frase_a = ["F#4:1 F#4:1 G4:1 A4:1", "A4:1 G4:1 F#4:1 E4:1", "D4:1 D4:1 E4:1 F#4:1"]
    return (frase_a + ["F#4:1.5 E4:0.5 E4:2"] + frase_a + ["E4:1.5 D4:0.5 D4:2"]
            + ["E4:1 E4:1 F#4:1 D4:1", "E4:1 F#4:0.5 G4:0.5 F#4:1 D4:1", "E4:1 F#4:0.5 G4:0.5 F#4:1 E4:1",
               "D4:1 E4:1 A3:2"]
            + frase_a + ["E4:1.5 D4:0.5 D4:2"])


def estrellita() -> list[str]:
    a = ["C4:1 C4:1 G4:1 G4:1", "A4:1 A4:1 G4:2", "F4:1 F4:1 E4:1 E4:1", "D4:1 D4:1 C4:2"]
    b = ["G4:1 G4:1 F4:1 F4:1", "E4:1 E4:1 D4:2"]
    return a + b + b + a


def fray_santiago() -> list[str]:
    una_vez = ["C4:1 D4:1 E4:1 C4:1", "C4:1 D4:1 E4:1 C4:1", "E4:1 F4:1 G4:2", "E4:1 F4:1 G4:2",
               "G4:0.5 A4:0.5 G4:0.5 F4:0.5 E4:1 C4:1", "G4:0.5 A4:0.5 G4:0.5 F4:0.5 E4:1 C4:1",
               "C4:1 G3:1 C4:2", "C4:1 G3:1 C4:2"]
    return una_vez * 2


def canon_en_re() -> list[str]:
    # Progresión del Canon de Pachelbel: D A Bm F#m G D G A
    acordes = [(62, 66, 69), (57, 61, 64), (59, 62, 66), (54, 57, 61), (55, 59, 62), (62, 66, 69), (55, 59, 62),
               (57, 61, 64)]
    return arpegios(acordes, [0, 1, 2, 3, 2, 1, 2, 1]) + arpegios(acordes, [3, 2, 1, 2, 0, 1, 2, 1])


def riff_rock() -> list[str]:
    b1 = "E3:0.5 E3:0.5 G3:0.5 E3:0.5 A3:0.5 E3:0.5 B3:0.5 A3:0.5"
    b2 = "G3:0.5 E3:0.5 E3:0.5 E3:0.5 G3:0.5 A3:0.5 G3:0.5 E3:0.5"
    b3 = "C3:0.5 C3:0.5 E3:0.5 C3:0.5 G3:0.5 C3:0.5 A3:0.5 G3:0.5"
    b4 = "D3:0.5 D3:0.5 F#3:0.5 D3:0.5 A3:0.5 D3:0.5 B3:0.5 A3:0.5"
    return [b1, b2, b3, b4] * 3 + [b1, b2, b3, "E3:4"]


def balada_domingo() -> list[str]:
    return [
        "E4:1 A4:1 C5:2", "C5:1 A4:1 F4:2", "E4:1 G4:1 C5:2", "D5:1 B4:1 G4:2",
        "C5:1 B4:1 A4:2", "A4:1 G4:1 F4:2", "G4:1 E4:1 G4:1 C5:1", "B4:2 G4:2",
        "A4:1 C5:1 E5:2", "F5:1 E5:1 C5:2", "E5:1 D5:1 C5:2", "D5:1 B4:1 D5:2",
        "C5:1 B4:1 A4:2", "A4:1 G4:1 F4:2", "D5:2 B4:2", "C5:4",
    ]


def blues_en_la() -> list[str]:
    def linea(raiz: int) -> str:
        return " ".join(f"{_nombre(raiz + s)}:0.5" for s in (0, 4, 7, 9, 10, 9, 7, 4))
    a, d, e = linea(45), linea(50), linea(52)
    return [a, a, a, a, d, d, a, a, e, d, a, e, "A2:4"]


def jazz_en_fa() -> list[str]:
    fmaj7 = "F4:0.5 A4:0.5 C5:0.5 E5:0.5 C5:1 A4:1"
    dm7 = "D4:0.5 F4:0.5 A4:0.5 C5:0.5 A4:1 F4:1"
    gm7 = "G4:0.5 Bb4:0.5 D5:0.5 F5:0.5 D5:1 Bb4:1"
    c7 = "C5:0.5 Bb4:0.5 G4:0.5 E4:0.5 G4:1 C5:1"
    gm7_c7 = "G4:0.5 Bb4:0.5 D5:1 C5:0.5 Bb4:0.5 G4:1"
    vuelta = [fmaj7, dm7, gm7, c7, fmaj7, dm7, gm7_c7]
    return vuelta + [fmaj7] + vuelta + ["F4:1 A4:1 C5:2"]


def pop_en_sol() -> list[str]:
    a = ["D5:1 B4:0.5 D5:0.5 G5:2", "F#5:1 D5:0.5 F#5:0.5 A5:2", "E5:1 G5:0.5 B4:0.5 E5:2",
         "E5:1 C5:0.5 E5:0.5 G5:2"]
    b = ["B4:1 D5:1 G5:1 D5:1", "A4:1 D5:1 F#5:1 D5:1", "B4:1 E5:1 G5:1 E5:1", "G4:1 C5:1 E5:1 G5:1"]
    return a + b + a + b[:2] + ["G4:1 C5:1 E5:2", "G4:4"]


# (id, título, artista, género, tono, tempo, caída del sonido, compases)
PIEZAS = [
    ("himno-alegria", "Himno a la Alegría", "Ludwig van Beethoven", "Clásica", "D", 108, 2.2, himno_alegria),
    ("estrellita", "Brilla, brilla, estrellita", "Tradicional", "Folclor", "C", 100, 2.2, estrellita),
    ("fray-santiago", "Fray Santiago", "Tradicional", "Folclor", "C", 112, 2.2, fray_santiago),
    ("canon-en-re", "Canon en Re (arpegios)", "Johann Pachelbel", "Clásica", "D", 84, 2.6, canon_en_re),
    ("riff-rock-em", "Riff de rock en Mi menor", "ChordVault (original)", "Rock", "Em", 120, 4.0, riff_rock),
    ("balada-domingo", "Balada del domingo", "ChordVault (original)", "Balada", "C", 72, 2.0, balada_domingo),
    ("blues-en-la", "Blues en La (línea de bajo)", "ChordVault (original)", "Blues", "A", 96, 3.0, blues_en_la),
    ("jazz-en-fa", "Pequeño jazz en Fa", "ChordVault (original)", "Jazz", "F", 104, 2.8, jazz_en_fa),
    ("pop-en-sol", "Estribillo pop en Sol", "ChordVault (original)", "Pop", "G", 112, 2.4, pop_en_sol),
]


def a_mp3(señal: np.ndarray) -> bytes:
    """MP3 mono de 64 kb/s (suficiente para una melodía sintética y mantiene el repositorio ligero)."""
    import lameenc
    codificador = lameenc.Encoder()
    codificador.set_bit_rate(64)
    codificador.set_in_sample_rate(FRECUENCIA)
    codificador.set_channels(1)
    codificador.set_quality(2)
    pcm = (np.clip(señal, -1, 1) * 32767).astype("<i2")
    return bytes(codificador.encode(pcm.tobytes()) + codificador.flush())


def generar() -> list[dict]:
    DESTINO.mkdir(parents=True, exist_ok=True)
    indice = []
    for clave, titulo, artista, genero, tono, tempo, caida, fabrica in PIEZAS:
        notas = compases(*fabrica())
        señal = sintetizar(notas, bpm=tempo, cola_s=0.6, caida=caida)
        duracion = len(señal) / FRECUENCIA
        segundos = 60.0 / tempo
        en_segundos = [(inicio * segundos, (inicio + largo) * segundos, altura) for inicio, largo, altura in notas]

        (DESTINO / f"{clave}.mp3").write_bytes(a_mp3(señal))
        audio_midi.escribir_midi([(i, f, a, VELOCIDAD) for i, f, a in en_segundos], tempo, DESTINO / f"{clave}.mid")
        documento = partitura.construir(en_segundos, tempo, duracion)
        if not partitura.documento_valido(documento):
            raise SystemExit(f"{clave}: la partitura generada no es válida")
        (DESTINO / f"{clave}.json").write_text(json.dumps(documento, ensure_ascii=False, separators=(",", ":")),
                                               encoding="utf-8")
        indice.append({"id": clave, "titulo": titulo, "artista": artista, "genero": genero, "tono": tono,
                       "tempo_bpm": tempo, "duracion_segundos": int(math.ceil(duracion)),
                       "compases": len(documento["compases"])})
        print(f"{clave:16} {len(documento['compases']):3} compases  {duracion:5.1f} s  "
              f"{(DESTINO / f'{clave}.mp3').stat().st_size // 1024} KB")
    (DESTINO / "index.json").write_text(json.dumps({"version": 1, "piezas": indice}, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    return indice


if __name__ == "__main__":
    generar()
