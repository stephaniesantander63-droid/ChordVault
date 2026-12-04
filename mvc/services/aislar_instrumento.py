"""Aislar el instrumento (guitarra o piano) del resto de la canción, antes de transcribirlo (RF15).

La partitura debe salir de lo que toca el instrumento y no de la batería, el bajo, la voz o el ruido de fondo.
Hay tres caminos, y la variable AISLAR_INSTRUMENTO de .env elige cuál:

  * «filtro»: siempre disponible (solo numpy). Es un filtro de audio que deja pasar los sonidos sostenidos y
    tonales y la banda de frecuencias del instrumento, y quita lo demás:
        1. separación armónica/percusiva: los golpes de batería, los platillos y los chasquidos son
           «verticales» en el espectrograma (todas las frecuencias a la vez) y las cuerdas son «horizontales»
           (una frecuencia que dura); un filtro de mediana en cada dirección los reparte;
        2. recorte de banda según el instrumento (guitarra: 70 Hz a 5 kHz; piano: 55 Hz a 5 kHz). Se va el
           retumbo del bajo y el siseo agudo;
        3. resta del ruido de fondo constante (zumbido, siseo de la grabación).
    No puede separar otro instrumento o una voz que toquen las mismas notas (por ejemplo una voz sobre el piano,
    o un piano junto a la guitarra): para eso existe el siguiente camino.
  * «demucs»: usa la red neuronal Demucs (modelo htdemucs_6s, que trae una pista «guitar» y una «piano» propias).
    Separa de verdad el instrumento de la voz, el bajo, la batería y los demás. Es opcional porque necesita
    instalar PyTorch (pip install -r requirements-separacion.txt) y tarda más (varios minutos por canción en una
    computadora sin GPU).
  * «auto» (por omisión): Demucs si está instalado y, si no, el filtro.
  * «no»: no se aísla nada (el audio completo se transcribe como antes).

Nunca falla la conversión por esto: si un camino falla, se registra en el log y se usa el siguiente.
"""
import logging
import os
import threading
from pathlib import Path
from typing import Any

from mvc.services.instrumentos import GUITARRA, Perfil

logger = logging.getLogger(__name__)

N_FFT = 2048
SALTO = N_FFT // 4
RAMPA_MIN_HZ = 20.0              # de la frecuencia mínima menos esto hasta la mínima, el filtro sube poco a poco
ANCHO_MEDIANA = 17               # en cuadros (tiempo) y en bins (frecuencia): ~0,4 s y ~370 Hz a 22 kHz
RUIDO_PERCENTIL = 15             # el piso de ruido de cada frecuencia es el nivel que casi siempre se supera
RUIDO_FACTOR = 1.2
MODELO_DEMUCS = "htdemucs_6s"

METODOS = ("auto", "filtro", "demucs", "no")

_candado_modelo = threading.Lock()
_modelo_demucs: Any = None


def metodo_pedido() -> str:
    """Lo que pide AISLAR_INSTRUMENTO en .env: auto, filtro, demucs o no. Cualquier otro valor es «auto»."""
    valor = (os.environ.get("AISLAR_INSTRUMENTO") or "auto").strip().lower()
    return valor if valor in METODOS else "auto"


def demucs_disponible() -> bool:
    try:
        import demucs.apply  # type: ignore[import-not-found]  # noqa: F401
        import demucs.pretrained  # type: ignore[import-not-found]  # noqa: F401
        import torch  # type: ignore[import-not-found]  # noqa: F401
        import torchaudio  # type: ignore[import-not-found]  # noqa: F401
        return True
    except ImportError:
        return False


# --------------------------------------------------------------------------- camino 1: el filtro
def _stft(muestras: Any) -> Any:
    """Espectrograma complejo [cuadros, bins] con ventana de Hann y 75 % de traslape."""
    import numpy as np
    relleno = np.pad(muestras, (N_FFT // 2, N_FFT // 2 + (-len(muestras)) % SALTO))
    ventanas = np.lib.stride_tricks.sliding_window_view(relleno, N_FFT)[::SALTO]
    ventana = np.hanning(N_FFT).astype(np.float32)
    salida = np.empty((len(ventanas), N_FFT // 2 + 1), dtype=np.complex64)
    for inicio in range(0, len(ventanas), 1024):
        salida[inicio:inicio + 1024] = np.fft.rfft(ventanas[inicio:inicio + 1024] * ventana, axis=1)
    return salida


def _istft(espectro: Any, largo: int) -> Any:
    """Inversa de _stft: suma de las ventanas traslapadas, normalizada por la suma de ventanas²."""
    import numpy as np
    cuadros = espectro.shape[0]
    ventana = np.hanning(N_FFT).astype(np.float32)
    total = (cuadros - 1) * SALTO + N_FFT
    señal = np.zeros(total, dtype=np.float32)
    peso = np.zeros(total, dtype=np.float32)
    cuadrado = ventana ** 2
    for inicio in range(0, cuadros, 1024):
        trozo = np.fft.irfft(espectro[inicio:inicio + 1024], n=N_FFT, axis=1).astype(np.float32) * ventana
        for i in range(len(trozo)):
            a = (inicio + i) * SALTO
            señal[a:a + N_FFT] += trozo[i]
            peso[a:a + N_FFT] += cuadrado
    señal /= np.maximum(peso, 1e-3)
    return señal[N_FFT // 2:N_FFT // 2 + largo]


def _mediana_deslizante(matriz: Any, ancho: int, eje: int) -> Any:
    """Mediana móvil de `ancho` valores sobre el eje 0 (tiempo) o 1 (frecuencia), por bloques para gastar poca memoria."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    mitad = ancho // 2
    salida = np.empty_like(matriz)
    if eje == 0:
        for a in range(0, matriz.shape[1], 48):
            bloque = np.pad(matriz[:, a:a + 48], ((mitad, mitad), (0, 0)), mode="edge")
            salida[:, a:a + 48] = np.median(sliding_window_view(bloque, ancho, axis=0), axis=-1)
    else:
        for a in range(0, matriz.shape[0], 256):
            bloque = np.pad(matriz[a:a + 256], ((0, 0), (mitad, mitad)), mode="edge")
            salida[a:a + 256] = np.median(sliding_window_view(bloque, ancho, axis=1), axis=-1)
    return salida


def aislar_con_filtro(muestras: Any, frecuencia: int, perfil: Perfil = GUITARRA) -> Any:
    """Deja solo lo sostenido y tonal dentro de la banda del instrumento. Regresa una señal del mismo largo."""
    import numpy as np
    muestras = np.asarray(muestras, dtype=np.float32)
    if len(muestras) < N_FFT:
        return muestras
    espectro = _stft(muestras)
    hertz_por_bin = frecuencia / N_FFT
    banda_min, banda_max = perfil.banda_minima_hz, perfil.banda_maxima_hz
    bin_min = max(1, int(round((banda_min - RAMPA_MIN_HZ) / hertz_por_bin)))
    bin_max = min(espectro.shape[1], int(banda_max / hertz_por_bin) + 1)
    banda = espectro[:, bin_min:bin_max]
    magnitud = np.abs(banda)

    # 1. Armónico (horizontal) contra percusivo (vertical): máscara suave
    armonico = _mediana_deslizante(magnitud, ANCHO_MEDIANA, eje=0)
    percusivo = _mediana_deslizante(magnitud, ANCHO_MEDIANA, eje=1)
    mascara = armonico ** 2 / (armonico ** 2 + percusivo ** 2 + 1e-10)

    # 2. Rampa de subida cerca de la frecuencia mínima (evita un corte seco)
    bins_banda = np.arange(bin_min, bin_max) * hertz_por_bin
    rampa = np.clip((bins_banda - (banda_min - RAMPA_MIN_HZ)) / RAMPA_MIN_HZ, 0.0, 1.0).astype(np.float32)
    mascara = mascara * rampa[None, :]

    # 3. Ruido de fondo constante (siseo, zumbido): resta espectral suave
    limpia = magnitud * mascara
    piso = np.percentile(limpia, RUIDO_PERCENTIL, axis=0)
    ganancia = np.clip(1.0 - RUIDO_FACTOR * piso[None, :] / (limpia + 1e-10), 0.0, 1.0)

    resultado = np.zeros_like(espectro)
    resultado[:, bin_min:bin_max] = banda * (mascara * ganancia).astype(np.float32)
    salida = _istft(resultado, len(muestras))
    # Mismo nivel general que la entrada: los umbrales del transcriptor se calculan sobre el máximo
    pico_entrada = float(np.abs(muestras).max())
    pico_salida = float(np.abs(salida).max())
    if pico_salida > 0 and pico_entrada > 0:
        salida = salida * (pico_entrada / pico_salida)
    return salida.astype(np.float32)


# --------------------------------------------------------------------------- camino 2: Demucs
def _cargar_modelo() -> Any:
    global _modelo_demucs
    with _candado_modelo:
        if _modelo_demucs is None:
            from demucs.pretrained import get_model  # type: ignore[import-not-found]
            modelo = get_model(MODELO_DEMUCS)
            modelo.cpu().eval()
            _modelo_demucs = modelo
        return _modelo_demucs


def aislar_con_demucs(ruta_audio: Path, frecuencia_salida: int, perfil: Perfil = GUITARRA) -> Any:
    """Pista del instrumento («guitar» o «piano») de Demucs (htdemucs_6s), en mono y a `frecuencia_salida`.
    Necesita demucs y torch."""
    import numpy as np
    import soundfile as sf
    import torch  # type: ignore[import-not-found]
    import torchaudio.functional as funciones  # type: ignore[import-not-found]
    from demucs.apply import apply_model  # type: ignore[import-not-found]

    modelo = _cargar_modelo()
    datos, frecuencia = sf.read(str(ruta_audio), dtype="float32", always_2d=True)
    mezcla = torch.from_numpy(np.ascontiguousarray(datos.T))             # [canales, muestras]
    if mezcla.shape[0] == 1:
        mezcla = mezcla.repeat(2, 1)
    mezcla = mezcla[:2]
    if frecuencia != modelo.samplerate:
        mezcla = funciones.resample(mezcla, frecuencia, modelo.samplerate)
    referencia = mezcla.mean(0)
    mezcla = (mezcla - referencia.mean()) / (referencia.std() + 1e-8)     # igual que `demucs.separate`
    with torch.no_grad():
        fuentes = apply_model(modelo, mezcla[None], device="cpu", split=True, overlap=0.25, progress=False)[0]
    pista = fuentes[modelo.sources.index(perfil.pista_demucs)]
    pista = pista * (referencia.std() + 1e-8) + referencia.mean()
    mono = pista.mean(0, keepdim=True)
    if modelo.samplerate != frecuencia_salida:
        mono = funciones.resample(mono, modelo.samplerate, frecuencia_salida)
    return mono[0].numpy().astype(np.float32)


# --------------------------------------------------------------------------- punto de entrada
def aislar(ruta_audio: Path, muestras: Any, frecuencia: int, perfil: Perfil = GUITARRA) -> tuple[Any, str]:
    """Regresa (señal del instrumento, nombre del camino usado: «demucs», «filtro» o «ninguno»).

    `muestras` es el audio completo ya decodificado (mono) a `frecuencia`; la señal que regresa tiene esa misma
    frecuencia. Si el camino elegido falla se prueba el siguiente y, al final, se usa el audio sin tocar.
    """
    pedido = metodo_pedido()
    if pedido == "no":
        return muestras, "ninguno"
    if pedido in ("auto", "demucs") and demucs_disponible():
        try:
            señal = aislar_con_demucs(ruta_audio, frecuencia, perfil)
            if len(señal) > 0 and float(abs(señal).max()) > 0:
                return señal, "demucs"
            logger.warning("Demucs no encontró %s en el audio; se usa el filtro", perfil.nombre.lower())
        except Exception as error:  # noqa: BLE001 - la conversión sigue con el filtro
            logger.error("Demucs falló (%s: %s); se usa el filtro", type(error).__name__, error)
    elif pedido == "demucs":
        logger.warning("AISLAR_INSTRUMENTO=demucs pero demucs no está instalado; se usa el filtro")
    try:
        return aislar_con_filtro(muestras, frecuencia, perfil), "filtro"
    except Exception as error:  # noqa: BLE001
        logger.error("El filtro de %s falló (%s: %s); se transcribe el audio completo",
                     perfil.nombre.lower(), type(error).__name__, error)
        return muestras, "ninguno"
