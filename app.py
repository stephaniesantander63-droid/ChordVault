"""ChordVault - punto de entrada de la aplicación web (web.py + Supabase).

Uso (desde la carpeta del proyecto, con el entorno virtual activo):

    python app.py 8081

y se abre http://localhost:8081. Al arrancar, la terminal imprime también la dirección para el celular
(http://IP-DE-TU-PC:8081, con el celular en la misma red Wi-Fi): en el celular "localhost" no sirve.
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

import web

import config

# web.py sirve /static desde la carpeta actual: siempre trabajamos desde la raíz del proyecto,
# sin importar desde dónde se ejecute el comando.
os.chdir(config.RAIZ)
if str(config.RAIZ) not in sys.path:
    sys.path.insert(0, str(config.RAIZ))


def configurar_log() -> None:
    """RNT07.3: el detalle técnico va a logs/chordvault.log (sin contraseñas ni correos)."""
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    archivo = RotatingFileHandler(config.LOG_ARCHIVO, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    archivo.setFormatter(formato)
    consola = logging.StreamHandler()
    consola.setLevel(logging.WARNING)
    consola.setFormatter(formato)
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in raiz.handlers):
        raiz.addHandler(archivo)
        raiz.addHandler(consola)
    # Los clientes HTTP de Supabase escriben cada petición en INFO; con WARNING el log se mantiene legible
    for nombre in ("httpx", "httpcore", "hpack", "h2", "postgrest", "supabase", "hyperframe"):
        logging.getLogger(nombre).setLevel(logging.WARNING)


configurar_log()
logger = logging.getLogger(__name__)

web.config.debug = False

# --- Módulo 1: cuenta, sesión y preferencias ---
from mvc.controllers.index import Raiz, Index
from mvc.controllers.aviso_privacidad import AvisoPrivacidad
from mvc.controllers.registro import Registro
from mvc.controllers.login import Login
from mvc.controllers.cerrar_sesion import CerrarSesion
from mvc.controllers.mi_cuenta import MiCuenta
from mvc.controllers.editar_cuenta import EditarCuenta
from mvc.controllers.cambiar_password import CambiarPassword
from mvc.controllers.eliminar_cuenta import EliminarCuenta
from mvc.controllers.cambiar_tema import CambiarTema

# --- Módulo 2: carga y conversión de canciones ---
from mvc.controllers.subir_cancion import SubirCancion
from mvc.controllers.adjuntar_audio import AdjuntarAudio
from mvc.controllers.cargar_ejemplos import CargarEjemplos
from mvc.controllers.estado_conversion import EstadoConversion, EstadoConversionJson

# --- Módulo 3: repertorio ---
from mvc.controllers.repertorio import Repertorio
from mvc.controllers.buscar_cancion import BuscarCancion
from mvc.controllers.filtrar_artista import FiltrarArtista
from mvc.controllers.filtrar_genero import FiltrarGenero
from mvc.controllers.filtrar_tono import FiltrarTono
from mvc.controllers.ver_cancion import VerCancion
from mvc.controllers.editar_cancion import EditarCancion
from mvc.controllers.borrar_cancion import BorrarCancion

# --- Módulo 4: visor de partitura y reproducción ---
from mvc.controllers.visor import Visor
from mvc.controllers.archivo_partitura import ArchivoPartitura
from mvc.controllers.archivo_audio import ArchivoAudio
from mvc.controllers.archivo_midi import ArchivoMidi
from mvc.controllers.secciones import Secciones
from mvc.controllers.crear_seccion import CrearSeccion
from mvc.controllers.borrar_seccion import BorrarSeccion

# --- Módulo 5: práctica (rutinas, planificador y sesiones) ---
from mvc.controllers.crear_rutina import CrearRutina
from mvc.controllers.rutinas import Rutinas
from mvc.controllers.ver_rutina import VerRutina
from mvc.controllers.editar_rutina import EditarRutina
from mvc.controllers.borrar_rutina import BorrarRutina
from mvc.controllers.agregar_bloque import AgregarBloque
from mvc.controllers.borrar_bloque import BorrarBloque
from mvc.controllers.asignar_dia import AsignarDia
from mvc.controllers.quitar_dia import QuitarDia
from mvc.controllers.planificador import Planificador
from mvc.controllers.guardar_meta import GuardarMeta
from mvc.controllers.iniciar_sesion_practica import IniciarSesionPractica
from mvc.controllers.sesion_practica import SesionPractica
from mvc.controllers.completar_bloque import CompletarBloque
from mvc.controllers.guardar_nota import GuardarNota
from mvc.controllers.finalizar_sesion import FinalizarSesion

# --- Módulo 6: estadísticas e historial ---
from mvc.controllers.estadisticas import Estadisticas
from mvc.controllers.historial import Historial
from mvc.controllers.ver_sesion import VerSesion

from mvc.controllers.comun import NoEncontrado
from mvc.services import archivos, conversion, errores, pipeline, red
from mvc.services.plantillas import render

urls = (
    # Módulo 1: cuenta, sesión y preferencias (RF01 a RF11)
    '/', 'Raiz',
    '/index', 'Index',
    '/aviso_privacidad', 'AvisoPrivacidad',
    '/registro', 'Registro',
    '/login', 'Login',
    '/cerrar_sesion', 'CerrarSesion',
    '/mi_cuenta', 'MiCuenta',
    '/editar_cuenta', 'EditarCuenta',
    '/cambiar_password', 'CambiarPassword',
    '/eliminar_cuenta', 'EliminarCuenta',
    '/cambiar_tema', 'CambiarTema',

    # Módulo 2: carga y conversión de canciones (RF12 a RF18)
    '/subir_cancion', 'SubirCancion',
    '/adjuntar_audio/(.*)', 'AdjuntarAudio',
    '/cargar_ejemplos', 'CargarEjemplos',
    '/estado_conversion/(.*)', 'EstadoConversion',
    '/estado_conversion_json/(.*)', 'EstadoConversionJson',

    # Módulo 3: repertorio (RF19 a RF26)
    '/repertorio', 'Repertorio',
    '/buscar_cancion', 'BuscarCancion',
    '/filtrar_artista', 'FiltrarArtista',
    '/filtrar_genero', 'FiltrarGenero',
    '/filtrar_tono', 'FiltrarTono',
    '/ver_cancion/(.*)', 'VerCancion',
    '/editar_cancion/(.*)', 'EditarCancion',
    '/borrar_cancion/(.*)', 'BorrarCancion',

    # Módulo 4: visor de partitura y reproducción (RF27 a RF40; RF28 a RF35 y RF39 y RF40 los ejecuta visor.js)
    '/visor/(.*)', 'Visor',
    '/partitura/(.*)', 'ArchivoPartitura',
    '/audio/(.*)', 'ArchivoAudio',
    '/midi/(.*)', 'ArchivoMidi',
    '/secciones/(.*)', 'Secciones',
    '/crear_seccion/(.*)', 'CrearSeccion',
    '/borrar_seccion/(.*)', 'BorrarSeccion',

    # Módulo 5: práctica (RF41 a RF55; /sesion/<id> es la pantalla del cronómetro de RF52 a RF55)
    '/crear_rutina', 'CrearRutina',
    '/rutinas', 'Rutinas',
    '/ver_rutina/(.*)', 'VerRutina',
    '/editar_rutina/(.*)', 'EditarRutina',
    '/borrar_rutina/(.*)', 'BorrarRutina',
    '/agregar_bloque/(.*)', 'AgregarBloque',
    '/borrar_bloque/(.*)', 'BorrarBloque',
    '/asignar_dia/(.*)', 'AsignarDia',
    '/quitar_dia/(.*)', 'QuitarDia',
    '/planificador', 'Planificador',
    '/guardar_meta/(.*)', 'GuardarMeta',
    '/iniciar_sesion_practica/(.*)', 'IniciarSesionPractica',
    '/sesion/(.*)', 'SesionPractica',
    '/completar_bloque/(.*)', 'CompletarBloque',
    '/guardar_nota/(.*)', 'GuardarNota',
    '/finalizar_sesion/(.*)', 'FinalizarSesion',

    # Módulo 6: estadísticas e historial (RF56 a RF61; RF56 a RF59 son la misma pantalla, /estadisticas)
    '/estadisticas', 'Estadisticas',
    '/historial', 'Historial',
    '/ver_sesion/(.*)', 'VerSesion',
)

app = web.application(urls, globals())
app.add_processor(pipeline.procesador)


def no_encontrado() -> web.HTTPError:
    """404 con la pantalla «No encontrado» (RNT02.3): igual para lo que no existe y lo ajeno."""
    return NoEncontrado()


def error_no_controlado() -> web.HTTPError:
    """Último recurso (E999): el usuario solo ve el mensaje con el código; el detalle va al log."""
    tipo, error, _ = sys.exc_info()
    if error is not None:
        errores.registrar(logger, errores.CODIGO_GENERAL, error)
    cuerpo = str(render.error(errores.mensaje_fallo(errores.CODIGO_GENERAL), errores.CODIGO_GENERAL))
    return web.HTTPError("500 Internal Server Error", {"Content-Type": "text/html; charset=utf-8"}, cuerpo)


app.notfound = no_encontrado
app.internalerror = error_no_controlado


def arrancar() -> None:
    archivos.asegurar_carpetas()
    problema = config.problema_de_configuracion()
    if problema:
        # Falta algo en .env o quedaron los valores de ejemplo de .env.example: se dice claro en la terminal
        logger.warning("%s; la aplicación abrirá pero no podrá consultar datos.", problema)
        print(f"AVISO: {problema}. Corrige el archivo .env (mira .env.example) y reinicia el servidor.")
        return
    conversion.recuperar_pendientes()       # RF15: las conversiones que quedaron a medias se reanudan


def aviso_de_direcciones() -> None:
    """Imprime en la terminal la dirección para esta computadora y la que se escribe en el celular."""
    try:
        aviso = red.mensaje_de_arranque(red.direccion_de_escucha(sys.argv, os.environ), red.direcciones_locales())
    except Exception as error:  # noqa: BLE001  - es solo informativo: nunca debe impedir que el servidor arranque
        logger.warning("No se pudo calcular la dirección de red (%s)", type(error).__name__)
        return
    if aviso:
        print(aviso, flush=True)


if __name__ == "__main__":
    arrancar()
    aviso_de_direcciones()
    app.run()
