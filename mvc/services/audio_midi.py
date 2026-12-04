"""Audio MP3 -> archivo MIDI (RF15, RTT05).

ChordVault transcribe guitarra y piano (ver instrumentos.py): antes de transcribir se aísla el instrumento de la
cuenta del resto de la canción (ver aislar_instrumento.py) y solo se anotan notas dentro de su registro
(guitarra: de mi 2 a mi 6; piano: de do 2 a do 7).

Hay dos caminos para transcribir:

  * «basic_pitch»: si el paquete `basic-pitch` está instalado (opcional, ver requirements-audio.txt)
    se usa `basic_pitch.inference.predict()`, como pide RTT05.
  * «ligero»: un transcriptor propio que solo necesita numpy + soundfile + mido. Funciona en
    Windows, macOS y Linux sin instalar TensorFlow. Detecta varias notas a la vez, pero es aproximado.

La variable TRANSCRIPTOR de .env elige el camino: `auto` (por omisión: Basic Pitch si está instalado),
`basic_pitch` o `ligero`. Para decodificar el MP3 se usa `librosa` si está instalado y, si no, `soundfile`.
"""
import logging
import math
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from mvc.services import aislar_instrumento
from mvc.services.instrumentos import GUITARRA, Perfil

logger = logging.getLogger(__name__)

# Mensajes que verá el usuario (se guardan en lista_canciones.mensaje_error)
MSG_LEER = "No pudimos leer el archivo de audio"
MSG_SIN_NOTAS = "No encontramos notas en el audio"
MSG_GENERAL = "Ocurrió un problema al convertir la canción"
MSG_PARTITURA = "No pudimos generar la partitura"

FRECUENCIA_ANALISIS = 22050          # RTT05.1: sr=22050
TEMPO_POR_OMISION = 120


class ErrorConversion(Exception):
    """Fallo esperado de la conversión. Lleva el mensaje que verá el usuario."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


@dataclass
class Audio:
    """Audio ya decodificado: una sola pista (mono) de números decimales entre -1 y 1."""
    muestras: Any            # numpy.ndarray float32: la canción completa (de aquí sale el tempo: la batería ayuda)
    frecuencia: int          # muestras por segundo
    duracion: float          # segundos
    tempo_bpm: int           # tempo estimado
    aislado: Any = None      # solo el instrumento (lo que se transcribe); None = no se aisló nada
    aislado_con: str = "ninguno"      # «demucs», «filtro» o «ninguno»
    perfil: Perfil = GUITARRA         # instrumento que se transcribe


# --------------------------------------------------------------------------- decodificación
def _decodificar(ruta: Path) -> tuple[Any, int]:
    """Regresa (muestras mono float32, frecuencia). Usa librosa si existe; si no, soundfile."""
    import numpy as np

    try:
        import librosa  # type: ignore[import-not-found]
    except ImportError:
        librosa = None

    if librosa is not None:
        try:
            muestras, frecuencia = librosa.load(str(ruta), sr=FRECUENCIA_ANALISIS, mono=True)
            return np.asarray(muestras, dtype=np.float32), int(frecuencia)
        except Exception as error:  # noqa: BLE001 - se intenta con soundfile antes de rendirse
            logger.warning("librosa no pudo leer el audio (%s); se prueba con soundfile", type(error).__name__)

    import soundfile as sf
    datos, frecuencia = sf.read(str(ruta), dtype="float32", always_2d=True)
    return datos.mean(axis=1).astype(np.float32), int(frecuencia)


def _reducir(muestras: Any, frecuencia: int) -> tuple[Any, int]:
    """Baja la frecuencia de muestreo a ~22 kHz dividiéndola entre un número entero.

    Cada grupo de `d` muestras se promedia (filtro sencillo contra el aliasing). Para detectar
    alturas de notas basta con frecuencias de hasta ~4 kHz.
    """
    import numpy as np
    d = max(1, int(round(frecuencia / FRECUENCIA_ANALISIS)))
    if d == 1:
        return muestras, frecuencia
    largo = (len(muestras) // d) * d
    reducida = muestras[:largo].reshape(-1, d).mean(axis=1).astype(np.float32)
    return reducida, frecuencia // d


def cargar_audio(ruta: Path, perfil: Perfil = GUITARRA) -> Audio:
    """RF15.2: decodifica el MP3, calcula su duración, estima el tempo y separa el instrumento de la cuenta.

    Si no se puede decodificar, la conversión falla con «No pudimos leer el archivo de audio».
    """
    try:
        muestras, frecuencia = _decodificar(ruta)
        if len(muestras) < frecuencia // 20:       # menos de 50 ms: no hay nada que transcribir
            raise ErrorConversion(MSG_LEER)
        duracion = len(muestras) / float(frecuencia)
        reducidas, frecuencia_reducida = _reducir(muestras, frecuencia)
        tempo = estimar_tempo(reducidas, frecuencia_reducida)          # con la mezcla completa: la batería marca el pulso
        aislado, aislado_con = aislar_instrumento.aislar(ruta, reducidas, frecuencia_reducida, perfil)
    except ErrorConversion:
        raise
    except Exception as error:  # noqa: BLE001
        logger.error("No se pudo decodificar el audio: %s: %s", type(error).__name__, error)
        raise ErrorConversion(MSG_LEER) from error
    return Audio(muestras=reducidas, frecuencia=frecuencia_reducida, duracion=duracion, tempo_bpm=tempo,
                 aislado=aislado, aislado_con=aislado_con, perfil=perfil)


# --------------------------------------------------------------------------- tempo
def _flujo_espectral(muestras: Any, frecuencia: int, n_fft: int = 1024, salto: int = 256) -> tuple[Any, float]:
    """Fuerza de los ataques (cuánto sube el espectro de un instante al siguiente) y cuadros por segundo."""
    import numpy as np
    if len(muestras) < n_fft * 2:
        return np.zeros(1, dtype=np.float32), frecuencia / salto
    ventanas = np.lib.stride_tricks.sliding_window_view(muestras, n_fft)[::salto]
    ventana = np.hanning(n_fft).astype(np.float32)
    flujo = np.zeros(len(ventanas), dtype=np.float32)
    anterior = None
    for inicio in range(0, len(ventanas), 2048):
        trozo = ventanas[inicio:inicio + 2048] * ventana
        magnitud = np.log1p(30.0 * np.abs(np.fft.rfft(trozo, axis=1)))
        diferencia = np.diff(magnitud, axis=0, prepend=(magnitud[:1] if anterior is None else anterior[None, :]))
        flujo[inicio:inicio + len(trozo)] = np.maximum(diferencia, 0).sum(axis=1)
        anterior = magnitud[-1]
    return flujo, frecuencia / salto


def estimar_tempo(muestras: Any, frecuencia: int) -> int:
    """Tempo en pulsos por minuto (60 a 180) con la autocorrelación de los ataques. Si no se puede, 120."""
    import numpy as np
    try:
        import librosa  # type: ignore[import-not-found]
        tempo, _ = librosa.beat.beat_track(y=muestras, sr=frecuencia)
        valor = float(np.atleast_1d(tempo)[0])
        if 40 <= valor <= 240:
            return int(round(valor))
    except Exception:  # noqa: BLE001 - sin librosa o falló: se usa el cálculo propio
        pass

    flujo, cuadros_por_s = _flujo_espectral(muestras, frecuencia)
    if len(flujo) < cuadros_por_s * 4 or float(flujo.max()) <= 0:
        return TEMPO_POR_OMISION
    x = flujo - flujo.mean()
    n = 1 << (2 * len(x) - 1).bit_length()
    espectro = np.fft.rfft(x, n)
    autocorrelacion = np.fft.irfft(espectro * np.conj(espectro))[: len(x)]
    retardos = np.arange(len(autocorrelacion))
    bpm = 60.0 * cuadros_por_s / np.maximum(retardos, 1)
    valido = (bpm >= 60) & (bpm <= 180)
    if not valido.any():
        return TEMPO_POR_OMISION
    preferencia = np.exp(-0.5 * (np.log2(bpm / 110.0) / 0.6) ** 2)    # prefiere tempos cercanos a 110
    puntaje = np.where(valido, autocorrelacion * preferencia, -np.inf)
    mejor = int(np.argmax(puntaje))
    return int(round(float(bpm[mejor]))) if autocorrelacion[mejor] > 0 else TEMPO_POR_OMISION


# --------------------------------------------------------------------------- transcriptor ligero
N_FFT = 4096                  # ventana de análisis (186 ms a 22 kHz)
RELLENO_FFT = 8192            # la FFT se calcula con ceros extra para ubicar mejor los picos
SALTO = 512                   # un cuadro cada ~23 ms
PESOS_ARMONICOS = (1.0, 0.85, 0.65, 0.45)
CUADROS_MINIMOS = 3           # una nota dura al menos ~70 ms


@lru_cache(maxsize=8)
def _matrices_armonicos(frecuencia: int, nota_minima: int, nota_maxima: int) -> tuple[Any, Any]:
    """Matrices (bins x notas): `total` suma los 4 primeros armónicos de cada nota candidata y
    `fundamental` solo el primero (para comprobar que la nota realmente suena y no es un «fantasma»)."""
    import numpy as np
    bins = RELLENO_FFT // 2 + 1
    notas = nota_maxima - nota_minima + 1
    total = np.zeros((bins, notas), dtype=np.float32)
    fundamental = np.zeros((bins, notas), dtype=np.float32)
    hertz_por_bin = frecuencia / RELLENO_FFT
    for columna, nota in enumerate(range(nota_minima, nota_maxima + 1)):
        f0 = 440.0 * 2.0 ** ((nota - 69) / 12.0)
        for numero, peso in enumerate(PESOS_ARMONICOS, start=1):
            frecuencia_armonico = numero * f0
            if frecuencia_armonico >= frecuencia / 2 * 0.95:
                continue
            base = int(round(frecuencia_armonico / hertz_por_bin))
            for desplazamiento, forma in ((-2, 0.35), (-1, 0.75), (0, 1.0), (1, 0.75), (2, 0.35)):
                indice = base + desplazamiento
                if 0 <= indice < bins:
                    total[indice, columna] += peso * forma
                    if numero == 1:
                        fundamental[indice, columna] += forma
    return total, fundamental


SUMA_FORMA = 3.2                       # suma de los pesos de forma de los 5 bins de un armónico
SUMA_PESOS = sum(PESOS_ARMONICOS)


ANCHO_BASE = 31                        # bins que se promedian para estimar el ruido de fondo


def _solo_picos(magnitud: Any) -> Any:
    """Resta el nivel de fondo de cada cuadro: el ruido de los ataques (que ocupa todas las
    frecuencias) casi desaparece y quedan los picos de las notas."""
    import numpy as np
    acumulado = np.cumsum(np.pad(magnitud, ((0, 0), (ANCHO_BASE // 2 + 1, ANCHO_BASE // 2)), mode="edge"), axis=1)
    base = (acumulado[:, ANCHO_BASE:] - acumulado[:, :-ANCHO_BASE]) / ANCHO_BASE
    return np.maximum(magnitud - base[:, :magnitud.shape[1]], 0.0)


def _calcular_saliencia(muestras: Any, frecuencia: int, perfil: Perfil = GUITARRA) -> tuple[Any, Any, Any]:
    """Regresa (saliencia[cuadros, notas], magnitud del fundamental[cuadros, notas], energía[cuadros])."""
    import numpy as np
    if len(muestras) < N_FFT:
        muestras = np.pad(muestras, (0, N_FFT - len(muestras)))
    ventanas = np.lib.stride_tricks.sliding_window_view(muestras, N_FFT)[::SALTO]
    ventana = np.hanning(N_FFT).astype(np.float32)
    total, fundamental = _matrices_armonicos(frecuencia, perfil.nota_minima, perfil.nota_maxima)
    saliencia = np.zeros((len(ventanas), total.shape[1]), dtype=np.float32)
    magnitud_f0 = np.zeros_like(saliencia)
    energia = np.zeros(len(ventanas), dtype=np.float32)
    for inicio in range(0, len(ventanas), 512):
        trozo = ventanas[inicio:inicio + 512] * ventana
        energia[inicio:inicio + len(trozo)] = np.sqrt((trozo ** 2).mean(axis=1))
        raiz = np.sqrt(np.abs(np.fft.rfft(trozo, n=RELLENO_FFT, axis=1)))
        raiz = _solo_picos(raiz)
        saliencia[inicio:inicio + len(trozo)] = raiz @ total
        magnitud_f0[inicio:inicio + len(trozo)] = (raiz @ fundamental) / SUMA_FORMA
    return saliencia, magnitud_f0, energia


# Qué fracción de la magnitud del fundamental se espera en cada armónico (si no hay otra nota que lo explique)
CAIDA_ARMONICOS = {12: 0.7, 19: 0.5, 24: 0.35, 28: 0.25}
MINIMO_FUNDAMENTAL = 0.2              # el fundamental debe tener al menos 20 % del promedio de sus armónicos


def _seleccionar_voces(saliencia: Any, magnitud_f0: Any, energia: Any, max_voces: int) -> tuple[Any, Any]:
    """Elige, cuadro por cuadro, las notas que suenan. Regresa (rollo booleano, rollo de saliencia)."""
    import numpy as np
    cuadros, notas = saliencia.shape
    rollo = np.zeros((cuadros, notas), dtype=bool)
    fuerza = np.zeros((cuadros, notas), dtype=np.float32)
    maximo_global = float(saliencia.max()) if saliencia.size else 0.0
    if maximo_global <= 0:
        return rollo, fuerza
    piso_absoluto = 0.10 * maximo_global
    activo = energia >= max(0.02 * float(energia.max()), 1e-5)

    # Una nota «fantasma» de la octava de abajo no tiene energía en su propio fundamental
    promedio_armonicos = saliencia / (SUMA_FORMA * SUMA_PESOS)
    con_fundamental = magnitud_f0 >= MINIMO_FUNDAMENTAL * promedio_armonicos

    maximo_cuadro = saliencia.max(axis=1, keepdims=True)
    izquierda = np.pad(saliencia, ((0, 0), (1, 0)))[:, :-1]
    derecha = np.pad(saliencia, ((0, 0), (0, 1)))[:, 1:]
    pico = (saliencia >= izquierda) & (saliencia > derecha)
    candidatas = (pico & con_fundamental & (saliencia >= 0.30 * maximo_cuadro)
                  & (saliencia >= piso_absoluto) & activo[:, None])

    for cuadro in np.nonzero(candidatas.any(axis=1))[0]:
        indices = np.nonzero(candidatas[cuadro])[0]
        indices = indices[np.argsort(-saliencia[cuadro, indices])]
        aceptadas: list[int] = []
        for indice in indices:
            # armónico «fantasma»: su fundamental no supera lo que explica una nota más grave ya aceptada
            fantasma = False
            for otra in aceptadas:
                esperado = CAIDA_ARMONICOS.get(int(indice) - otra)
                if esperado is not None and magnitud_f0[cuadro, indice] < 1.6 * esperado * magnitud_f0[cuadro, otra]:
                    fantasma = True
                    break
            if fantasma:
                continue
            aceptadas.append(int(indice))
            if len(aceptadas) >= max_voces:
                break
        for indice in aceptadas:
            rollo[cuadro, indice] = True
            fuerza[cuadro, indice] = saliencia[cuadro, indice]
    return rollo, fuerza


def _suavizar(rollo: Any) -> Any:
    """Filtro de mediana en el tiempo (ventana de 5 cuadros): quita parpadeos de una sola nota."""
    import numpy as np
    relleno = np.pad(rollo.astype(np.uint8), ((2, 2), (0, 0)))
    suma = sum(relleno[desplazamiento:desplazamiento + len(rollo)] for desplazamiento in range(5))
    return suma >= 3


def _extraer_notas(rollo: Any, fuerza: Any, frecuencia: int, nota_minima: int) -> list[tuple[float, float, int, int]]:
    """Convierte el rollo en notas (inicio_s, fin_s, altura MIDI, velocidad)."""
    import numpy as np
    cuadros, columnas = rollo.shape
    maximo = float(fuerza.max()) or 1.0
    notas: list[tuple[float, float, int, int]] = []

    def tiempo(cuadro: int) -> float:
        return (cuadro * SALTO + N_FFT / 2) / frecuencia

    for columna in range(columnas):
        serie = rollo[:, columna]
        if not serie.any():
            continue
        # tramos continuos de True
        borde = np.diff(np.concatenate(([0], serie.astype(np.int8), [0])))
        inicios = np.nonzero(borde == 1)[0]
        finales = np.nonzero(borde == -1)[0]
        # une huecos muy cortos (≤ 2 cuadros) para no partir una nota por un parpadeo
        tramos: list[list[int]] = []
        for inicio, final in zip(inicios, finales):
            if tramos and inicio - tramos[-1][1] <= 2:
                tramos[-1][1] = int(final)
            else:
                tramos.append([int(inicio), int(final)])
        for inicio, final in tramos:
            for sub_inicio, sub_final in _partir_en_ataques(fuerza[:, columna], inicio, final):
                if sub_final - sub_inicio < CUADROS_MINIMOS:
                    continue
                promedio = float(fuerza[sub_inicio:sub_final, columna].mean())
                velocidad = int(min(120, max(35, 35 + 85 * math.sqrt(promedio / maximo))))
                notas.append((tiempo(sub_inicio), tiempo(sub_final), nota_minima + columna, velocidad))
    notas.sort(key=lambda n: (n[0], n[2]))
    return notas


def _partir_en_ataques(curva: Any, inicio: int, final: int) -> list[tuple[int, int]]:
    """Divide un tramo largo cuando la fuerza de la nota baja y vuelve a subir (misma nota repetida)."""
    segmento = curva[inicio:final]
    largo = len(segmento)
    if largo < 2 * CUADROS_MINIMOS + 1:
        return [(inicio, final)]
    cortes: list[int] = []
    ultimo_corte = 0
    pico = valle = float(segmento[0])
    posicion_valle = 0
    for i in range(1, largo):
        valor = float(segmento[i])
        if valor >= pico:                        # nuevo máximo: el valle se reinicia
            pico = valle = valor
            posicion_valle = i
        elif valor < valle:                      # la nota sigue bajando
            valle, posicion_valle = valor, i
        elif valor > valle * 1.6 and valle < 0.55 * pico:     # bajó mucho y volvió a subir: nuevo ataque
            if posicion_valle - ultimo_corte >= CUADROS_MINIMOS and largo - posicion_valle >= CUADROS_MINIMOS:
                cortes.append(posicion_valle)
                ultimo_corte = posicion_valle
                pico = valle = valor
                posicion_valle = i
    puntos = [0, *cortes, largo]
    return [(inicio + a, inicio + b) for a, b in zip(puntos[:-1], puntos[1:])]


def transcribir_ligero(audio: Audio) -> list[tuple[float, float, int, int]]:
    """Notas (inicio_s, fin_s, altura MIDI, velocidad) del audio con el transcriptor ligero."""
    perfil = audio.perfil
    solo_instrumento = audio.aislado if audio.aislado is not None else audio.muestras
    saliencia, magnitud_f0, energia = _calcular_saliencia(solo_instrumento, audio.frecuencia, perfil)
    rollo, fuerza = _seleccionar_voces(saliencia, magnitud_f0, energia, perfil.max_voces)
    rollo = _suavizar(rollo)
    fuerza = fuerza * rollo
    return _extraer_notas(rollo, fuerza, audio.frecuencia, perfil.nota_minima)


# --------------------------------------------------------------------------- MIDI
def escribir_midi(notas: list[tuple[float, float, int, int]], tempo_bpm: int, destino: Path,
                  perfil: Perfil = GUITARRA) -> None:
    """Guarda las notas en un archivo MIDI (formato 1: una pista de tempo y una de notas)."""
    import mido

    por_negra = 480
    pista_tempo = mido.MidiTrack()
    pista_tempo.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo_bpm), time=0))
    pista_tempo.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    pista_tempo.append(mido.MetaMessage("end_of_track", time=0))

    def a_ticks(segundos: float) -> int:
        return int(round(segundos * tempo_bpm / 60.0 * por_negra))

    eventos: list[tuple[int, int, int, int]] = []        # (tick, orden, nota, velocidad)
    for inicio, fin, nota, velocidad in notas:
        t0 = a_ticks(inicio)
        t1 = max(t0 + 1, a_ticks(fin))
        eventos.append((t0, 1, nota, velocidad))
        eventos.append((t1, 0, nota, 0))                  # el fin va antes que un inicio en el mismo tick
    eventos.sort()
    pista = mido.MidiTrack()
    pista.append(mido.MetaMessage("track_name", name=perfil.pista, time=0))
    pista.append(mido.Message("program_change", program=perfil.programa, time=0))
    anterior = 0
    for tick, _orden, nota, velocidad in eventos:
        pista.append(mido.Message("note_on", note=int(nota), velocity=int(velocidad), time=tick - anterior))
        anterior = tick
    pista.append(mido.MetaMessage("end_of_track", time=0))

    archivo = mido.MidiFile(type=1, ticks_per_beat=por_negra)
    archivo.tracks.extend([pista_tempo, pista])
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivo.save(str(destino))


def contar_notas_midi(ruta: Path) -> int:
    """Cantidad de notas del archivo MIDI (RF15.4)."""
    import mido
    total = 0
    for mensaje in mido.MidiFile(str(ruta)):
        if mensaje.type == "note_on" and mensaje.velocity > 0 and getattr(mensaje, "channel", 0) != 9:
            total += 1
    return total


def nombre_transcriptor() -> str:
    """«basic_pitch» o «ligero», según lo instalado y lo pedido en .env (TRANSCRIPTOR)."""
    elegido = (os.environ.get("TRANSCRIPTOR") or "auto").strip().lower()
    if elegido == "ligero":
        return "ligero"
    try:
        import basic_pitch  # type: ignore[import-not-found]  # noqa: F401
        return "basic_pitch"
    except ImportError:
        if elegido == "basic_pitch":
            logger.warning("TRANSCRIPTOR=basic_pitch pero basic-pitch no está instalado; se usa el ligero")
        return "ligero"


def transcribir(audio: Audio, ruta_mp3: Path, destino_midi: Path) -> str:
    """RF15.3: transcribe el audio y guarda el MIDI en `destino_midi`. Regresa el transcriptor usado."""
    nombre = nombre_transcriptor()
    perfil = audio.perfil
    if nombre == "basic_pitch":
        try:
            import soundfile as sf
            from basic_pitch.inference import predict  # type: ignore[import-not-found]
            destino_midi.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as carpeta:
                # Basic Pitch recibe SOLO el instrumento ya aislado (no el MP3 completo) y solo busca notas de su registro
                ruta_aislado = Path(carpeta) / "instrumento.wav"
                solo = audio.aislado if audio.aislado is not None else audio.muestras
                sf.write(str(ruta_aislado), solo, audio.frecuencia)
                _modelo, midi, _eventos = predict(str(ruta_aislado),
                                                  minimum_frequency=perfil.frecuencia_minima,
                                                  maximum_frequency=perfil.frecuencia_maxima)
            for instrumento in midi.instruments:
                instrumento.program = perfil.programa
            midi.write(str(destino_midi))
            return nombre
        except Exception as error:  # noqa: BLE001 - si Basic Pitch falla, se intenta con el ligero
            logger.error("Basic Pitch falló (%s: %s); se usa el transcriptor ligero", type(error).__name__, error)
    notas = transcribir_ligero(audio)
    escribir_midi(notas, audio.tempo_bpm, destino_midi, perfil)
    return "ligero"
