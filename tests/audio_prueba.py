"""Genera audio de prueba (melodías sintéticas) y lo codifica en MP3 con lameenc.

Sirve para comprobar de punta a punta la conversión a MIDI y a partitura sin usar archivos con derechos.
"""
import io
import math

import numpy as np

FRECUENCIA = 44100


def hertz(nota: int) -> float:
    return 440.0 * 2.0 ** ((nota - 69) / 12.0)


def tono(nota: int, segundos: float, sr: int = FRECUENCIA, caida: float = 3.0) -> np.ndarray:
    """Un tono con armónicos y envolvente de tipo guitarra/piano: ataque rápido y caída suave."""
    t = np.arange(int(segundos * sr)) / sr
    f0 = hertz(nota)
    onda = np.zeros_like(t)
    for h, amplitud in ((1, 1.0), (2, 0.5), (3, 0.33), (4, 0.2)):
        if h * f0 < sr / 2:
            onda += amplitud * np.sin(2 * math.pi * h * f0 * t)
    ataque = np.minimum(1.0, t / 0.01)
    reposo = np.minimum(1.0, (segundos - t) / 0.03)
    return onda * ataque * reposo * np.exp(-caida * t / max(segundos, 0.1))


def sintetizar(notas: list[tuple[float, float, int]], bpm: float = 100.0, sr: int = FRECUENCIA,
               cola_s: float = 0.5, caida: float = 3.0) -> np.ndarray:
    """notas = [(inicio_en_pulsos, duracion_en_pulsos, altura_midi)] -> señal mono float32 (-1..1)."""
    segundos_por_pulso = 60.0 / bpm
    fin = max(i + d for i, d, _ in notas) * segundos_por_pulso + cola_s
    señal = np.zeros(int(fin * sr))
    for inicio, duracion, nota in notas:
        trozo = tono(nota, duracion * segundos_por_pulso, sr, caida)
        a = int(inicio * segundos_por_pulso * sr)
        señal[a:a + len(trozo)] += trozo
    pico = np.abs(señal).max() or 1.0
    return (0.8 * señal / pico).astype(np.float32)


def a_mp3(señal: np.ndarray, sr: int = FRECUENCIA, estereo: bool = False) -> bytes:
    """Codifica la señal como MP3 (lameenc)."""
    import lameenc
    codificador = lameenc.Encoder()
    codificador.set_bit_rate(128)
    codificador.set_in_sample_rate(sr)
    codificador.set_channels(2 if estereo else 1)
    codificador.set_quality(2)
    pcm = (np.clip(señal, -1, 1) * 32767).astype("<i2")
    if estereo:
        pcm = np.repeat(pcm[:, None], 2, axis=1).reshape(-1)
    return bytes(codificador.encode(pcm.tobytes()) + codificador.flush())


def escala_do_mayor(bpm: float = 100.0) -> tuple[bytes, list[int]]:
    alturas = [60, 62, 64, 65, 67, 69, 71, 72]
    notas = [(i, 1.0, a) for i, a in enumerate(alturas)]
    return a_mp3(sintetizar(notas, bpm)), alturas


def silencio(segundos: float = 3.0) -> bytes:
    return a_mp3(np.zeros(int(segundos * FRECUENCIA), dtype=np.float32))


def escribir_midi(destino, notas: list[tuple[float, float, int]], bpm: int = 120):
    """Crea un MIDI con notas (inicio_en_pulsos, duracion_en_pulsos, altura) y regresa su ruta."""
    import mido
    archivo = mido.MidiFile(ticks_per_beat=480)
    pista = mido.MidiTrack()
    archivo.tracks.append(pista)
    pista.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    eventos = []
    for inicio, duracion, altura in notas:
        eventos.append((round(inicio * 480), 1, altura))
        eventos.append((round((inicio + duracion) * 480), 0, altura))
    eventos.sort(key=lambda e: (e[0], e[1]))              # primero los note_off de un mismo instante
    previo = 0
    for tick, es_inicio, altura in eventos:
        pista.append(mido.Message("note_on" if es_inicio else "note_off", note=altura,
                                  velocity=90 if es_inicio else 0, time=tick - previo))
        previo = tick
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivo.save(str(destino))
    return destino
