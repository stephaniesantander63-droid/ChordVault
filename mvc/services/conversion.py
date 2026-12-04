"""Conversión de MP3 a MIDI y a partitura en segundo plano (RF15, RF16, RF18 y RTT05.7).

Cada canción nueva se convierte en un hilo aparte (threading.Thread) para no bloquear la página.
Un semáforo permite como máximo MAX_CONVERSIONES (2) conversiones a la vez; las demás esperan con
el estado `pendiente` hasta que una termine (RF15, flujo alternativo 5).

Etapas y estados que se guardan en lista_canciones.estado_conversion:
    pendiente -> convirtiendo_midi -> generando_partitura -> lista        (o `error`, RF18)
"""
import logging
import threading

import config
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import archivos, audio_midi, instrumentos, partitura
from mvc.services.audio_midi import MSG_GENERAL, MSG_SIN_NOTAS, ErrorConversion

logger = logging.getLogger(__name__)

# Las pruebas automáticas lo ponen en True para ejecutar la conversión en el mismo hilo.
SINCRONA = False

_semaforo = threading.BoundedSemaphore(config.MAX_CONVERSIONES)
_candado = threading.Lock()
_hilos: dict[int, threading.Thread] = {}
_activas = 0                 # conversiones que están ejecutándose ahora mismo
maximo_simultaneas = 0       # récord de conversiones simultáneas (lo revisan las pruebas de RF15.5)


def _contar(cambio: int) -> None:
    global _activas, maximo_simultaneas
    with _candado:
        _activas += cambio
        maximo_simultaneas = max(maximo_simultaneas, _activas)


def conversiones_activas() -> int:
    with _candado:
        return _activas


# ------------------------------------------------------------------ inicio
def iniciar(id_cancion: int) -> None:
    """Pone a convertir una canción `pendiente` en un hilo aparte (o en el mismo hilo si SINCRONA)."""
    if SINCRONA:
        convertir(id_cancion)
        return
    with _candado:
        existente = _hilos.get(id_cancion)
        if existente is not None and existente.is_alive():
            return
        hilo = threading.Thread(target=convertir, args=(id_cancion,), name=f"conversion-{id_cancion}", daemon=True)
        _hilos[id_cancion] = hilo
    try:
        hilo.start()
    except RuntimeError as error:       # el sistema no pudo crear otro hilo
        logger.error("No se pudo iniciar la conversión de la canción %s: %s", id_cancion, error)
        modelo = ModelListaCanciones()
        cancion = modelo.buscarParaConversion(id_cancion)
        if cancion is not None:
            marcar_error(modelo, cancion["id_usuario"], id_cancion, MSG_GENERAL)


def esperar(id_cancion: int | None = None, timeout: float = 60.0) -> None:
    """Espera a que termine la conversión (solo para pruebas)."""
    with _candado:
        hilos = [h for i, h in _hilos.items() if id_cancion is None or i == id_cancion]
    for hilo in hilos:
        hilo.join(timeout)


def recuperar_pendientes() -> int:
    """Al arrancar el servidor: las canciones que quedaron a medias (se apagó el equipo durante la
    conversión) se vuelven a convertir. Regresa cuántas eran."""
    try:
        # SELECT ... FROM lista_canciones WHERE estado_conversion IN ('pendiente', 'convirtiendo_midi', ...);
        pendientes = ModelListaCanciones().obtenerEnProceso()
    except Exception as error:  # noqa: BLE001
        logger.error("No se pudieron revisar las conversiones pendientes: %s: %s", type(error).__name__, error)
        return 0
    for fila in pendientes:
        iniciar(fila["id_cancion"])
    if pendientes:
        logger.info("Se reanudaron %s conversiones que habían quedado a medias", len(pendientes))
    return len(pendientes)


# ------------------------------------------------------------------ conversión
def convertir(id_cancion: int) -> None:
    """Hilo de conversión: espera su turno (máximo 2 a la vez) y ejecuta RF15 y RF16."""
    with _semaforo:
        _contar(+1)
        try:
            _convertir(ModelListaCanciones(), id_cancion)
        except Exception as error:  # noqa: BLE001 - un hilo nunca debe morir sin dejar rastro
            logger.error("La conversión de la canción %s terminó con un fallo inesperado: %s: %s",
                         id_cancion, type(error).__name__, error)
        finally:
            _contar(-1)


def _sigue_existiendo(modelo: ModelListaCanciones, id_cancion: int) -> bool:
    return modelo.buscarParaConversion(id_cancion) is not None


def _perfil_del_usuario(id_usuario: int) -> instrumentos.Perfil:
    """Instrumento de la cuenta dueña de la canción. Si no se puede consultar se transcribe como guitarra."""
    try:
        return instrumentos.perfil_de(ModelUsuarios().instrumentoDe(id_usuario))
    except Exception as error:  # noqa: BLE001 - la conversión no debe fallar por esto
        logger.error("No se pudo consultar el instrumento del usuario %s: %s: %s",
                     id_usuario, type(error).__name__, error)
        return instrumentos.GUITARRA


def _convertir(modelo: ModelListaCanciones, id_cancion: int) -> None:
    cancion = modelo.buscarParaConversion(id_cancion)
    if cancion is None or cancion["estado_conversion"] in ("lista", "error", "sin_audio"):
        return
    id_usuario = cancion["id_usuario"]
    perfil = _perfil_del_usuario(id_usuario)                  # guitarra o piano, según la cuenta
    ruta_midi = archivos.ruta_relativa_midi(id_usuario, id_cancion)
    try:
        # RF15.1: etapa «convirtiendo_midi»
        modelo.actualizarEstado(id_cancion, "convirtiendo_midi")

        # RF15.2: decodificar el MP3, duración y tempo; se separa el instrumento (guitarra o piano) del resto
        ruta_mp3 = archivos.ruta_segura(cancion["archivo_mp3"])
        audio = audio_midi.cargar_audio(ruta_mp3, perfil)
        modelo.actualizarEstado(id_cancion, "convirtiendo_midi",
                                duracion_segundos=int(round(audio.duracion)), tempo_bpm=int(audio.tempo_bpm))

        # RF15.3 y RF15.4: transcribir a MIDI y comprobar que tiene al menos una nota
        destino_midi = archivos.ruta_segura(ruta_midi)
        audio_midi.transcribir(audio, ruta_mp3, destino_midi)
        if audio_midi.contar_notas_midi(destino_midi) < 1:
            raise ErrorConversion(MSG_SIN_NOTAS)
        if not _sigue_existiendo(modelo, id_cancion):        # la borraron mientras se convertía
            archivos.borrar_archivo(ruta_midi)
            return

        # RF15.5 y RF16.1: se guarda la ruta del MIDI y empieza la etapa «generando_partitura»
        modelo.actualizarEstado(id_cancion, "generando_partitura", archivo_midi=ruta_midi)

        # RF16.2 a RF16.6: MIDI -> JSON de VexFlow
        ruta_json, _compases = partitura.generar(id_usuario, id_cancion, destino_midi, audio.tempo_bpm,
                                                 audio.duracion, perfil)
        if not _sigue_existiendo(modelo, id_cancion):
            archivos.borrar_archivo(ruta_midi)
            archivos.borrar_archivo(ruta_json)
            return

        # RF16.7: lista
        modelo.actualizarEstado(id_cancion, "lista", archivo_partitura=ruta_json)
        if not _sigue_existiendo(modelo, id_cancion):        # la borraron justo al terminar: sin archivos huérfanos
            archivos.borrar_archivo(ruta_midi)
            archivos.borrar_archivo(ruta_json)
    except ErrorConversion as error:
        marcar_error(modelo, id_usuario, id_cancion, error.mensaje)
    except Exception as error:  # noqa: BLE001 - RF15, flujo alternativo 3
        logger.error("Fallo al convertir la canción %s: %s: %s", id_cancion, type(error).__name__, error)
        marcar_error(modelo, id_usuario, id_cancion, MSG_GENERAL)


# ------------------------------------------------------------------ errores (RF18)
def limpiar_incompletos(id_usuario: int, id_cancion: int) -> bool:
    """RF18.4: borra el MIDI y el JSON incompletos. Si un archivo no se puede borrar, borrar_archivo
    lo registra en el log (RF18, flujo alternativo 1) y el usuario ve el aviso de todos modos."""
    midi_borrado = archivos.borrar_archivo(archivos.ruta_relativa_midi(id_usuario, id_cancion))
    json_borrado = archivos.borrar_archivo(archivos.ruta_relativa_partitura(id_usuario, id_cancion))
    return midi_borrado and json_borrado


def marcar_error(modelo: ModelListaCanciones, id_usuario: int, id_cancion: int, mensaje: str) -> None:
    """Estado `error` con su motivo. Se conservan el MP3 y la fila para poder eliminarla (RF18.5)."""
    limpiar_incompletos(id_usuario, id_cancion)
    try:
        modelo.actualizarEstado(id_cancion, "error", mensaje, archivo_midi=None, archivo_partitura=None)
    except Exception as error:  # noqa: BLE001
        logger.error("No se pudo guardar el estado de error de la canción %s: %s: %s",
                     id_cancion, type(error).__name__, error)
