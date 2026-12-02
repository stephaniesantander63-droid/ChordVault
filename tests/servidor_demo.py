"""Servidor de demostración: ChordVault con la base de datos falsa y canciones ya convertidas.

Sirve para ver las pantallas (por ejemplo, con las capturas de tests/capturas.py) sin usar Supabase.
No es parte de la aplicación y no toca la carpeta almacen/ real: usa una carpeta temporal.

    python tests/servidor_demo.py 8099

Cuenta de prueba: ana@correo.com / Clave1234
"""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

os.environ["SUPABASE_URL"] = "https://prueba.supabase.co"
os.environ["SUPABASE_KEY"] = "sb_publishable_clave_de_prueba"
os.environ["SECRET_KEY"] = "clave-secreta-de-demostracion-0123456789-abcdef"
os.environ["COOKIE_SEGURA"] = "0"
os.environ["ALMACEN_DIR"] = tempfile.mkdtemp(prefix="chordvault_demo_")

import fake_supabase  # noqa: E402
from mvc.models import conexion  # noqa: E402

conexion.create_client = fake_supabase.crear_cliente_falso

import audio_prueba  # noqa: E402
import app as aplicacion  # noqa: E402
import config  # noqa: E402
from mvc.models.model_lista_canciones import ModelListaCanciones  # noqa: E402
from mvc.models.model_bloques_rutina import ModelBloquesRutina  # noqa: E402
from mvc.models.model_rutina_dias import ModelRutinaDias  # noqa: E402
from mvc.models.model_rutinas import ModelRutinas  # noqa: E402
from mvc.models.model_secciones import ModelSecciones  # noqa: E402
from mvc.models.model_sesiones_practica import ModelSesionesPractica  # noqa: E402
from mvc.models.model_usuarios import ModelUsuarios  # noqa: E402
from mvc.services import archivos, conversion, formato, partitura, seguridad  # noqa: E402

ACORDES = {"C": (48, [60, 64, 67]), "G": (43, [59, 62, 67]), "Am": (45, [60, 64, 69]), "F": (41, [60, 65, 69])}
PROGRESION = ["C", "G", "Am", "F"]


def melodia(compases: int, grave: bool = False) -> list[tuple[float, float, int]]:
    """Notas (inicio en pulsos, duración en pulsos, altura MIDI): bajo, acorde y corcheas de melodía."""
    notas: list[tuple[float, float, int]] = []
    for c in range(compases):
        bajo, triada = ACORDES[PROGRESION[c % 4]]
        base = c * 4
        desplazamiento = -12 if grave else 0
        notas.append((base, 2.0, bajo + desplazamiento))
        if c % 4 != 3:
            notas.append((base + 2, 2.0, bajo + desplazamiento + 12))
        for k, altura in enumerate(triada):
            if c % 2 == 0:
                notas.append((base + 2, 1.0, altura + desplazamiento + 12))
        if c % 2 == 1:
            for k in range(4):
                notas.append((base + 2 + k * 0.5, 0.5, triada[k % 3] + 12 + desplazamiento))
    return notas


def crear_cancion(id_usuario: int, titulo: str, artista: str, genero: str, tono: str, notas, bpm: float) -> dict:
    mp3 = audio_prueba.a_mp3(audio_prueba.sintetizar(notas, bpm))
    modelo = ModelListaCanciones()
    fila = modelo.insertarCancion(id_usuario, titulo, artista, genero, tono, archivos.guardar_audio(id_usuario, mp3),
                                  formato.ahora_iso())
    conversion.iniciar(fila["id_cancion"])
    return modelo.buscarCancion(fila["id_cancion"], id_usuario)


def crear_cancion_con_json(id_usuario: int, titulo: str, compases: int, clave: str = "sol", grave: bool = False) -> dict:
    """Canción de muchos compases cuyo JSON se arma directo (sin transcribir el audio): sirve para probar el
    rendimiento del visor, el desplazamiento automático y la clave de fa."""
    notas = melodia(compases, grave)
    mp3 = audio_prueba.a_mp3(audio_prueba.sintetizar(notas, 100.0))
    modelo = ModelListaCanciones()
    fila = modelo.insertarCancion(id_usuario, titulo, "Prueba del visor", "Pop", "C",
                                  archivos.guardar_audio(id_usuario, mp3), formato.ahora_iso())
    segundos = [(i * 0.6, (i + d) * 0.6, a) for i, d, a in notas]            # 100 BPM: 0.6 s por pulso
    documento = partitura.construir(segundos, 100, compases * 2.4)
    documento["clave"] = clave
    ruta = archivos.ruta_relativa_partitura(id_usuario, fila["id_cancion"])
    archivos.guardar_json(ruta, documento)
    modelo.actualizarEstado(fila["id_cancion"], "lista", None, archivo_partitura=ruta,
                            duracion_segundos=documento["duracion_segundos"], tempo_bpm=100)
    return modelo.buscarCancion(fila["id_cancion"], id_usuario)


def preparar() -> None:
    archivos.asegurar_carpetas()
    conversion.SINCRONA = True
    ahora = formato.ahora_iso()
    ModelUsuarios().insertarUsuario("Ana López", "ana@correo.com", "Guitarra", seguridad.cifrar_password("Clave1234"),
                                    config.AVISO_VERSION, ahora, ahora)
    uid = 1
    primera = crear_cancion(uid, "Ciclo de cuatro acordes", "ChordVault", "Pop", "C", melodia(12), 100.0)
    crear_cancion(uid, "Línea de bajo", "ChordVault", "Rock", "Am", melodia(8, grave=True), 100.0)
    crear_cancion_con_json(uid, "Canción larga", 60)
    crear_cancion_con_json(uid, "Clave de fa", 6, clave="fa", grave=True)
    print("Canciones:", [(c["titulo"], c["estado_conversion"]) for c in ModelListaCanciones().obtenerCanciones(uid)])
    ModelSecciones().insertarSeccion(primera["id_cancion"], "verso", 1, 4)
    ModelSecciones().insertarSeccion(primera["id_cancion"], "coro", 5, 8)
    preparar_practica(uid)


def preparar_practica(uid: int) -> None:
    """Rutinas con bloques y días, y algunas sesiones ya finalizadas (para ver Práctica, Mi semana y el historial)."""
    rutinas, bloques, dias = ModelRutinas(), ModelBloquesRutina(), ModelRutinaDias()
    hoy = formato.dia_de_hoy()
    base = rutinas.insertarRutina(uid, "Calentamiento y escalas", "Dedos sueltos y escalas pentatónicas antes de tocar",
                                  formato.ahora_iso())
    for nombre, minutos in (("Calentamiento de dedos", 10), ("Escalas pentatónicas", 15), ("Cambios de acordes", 20)):
        bloques.insertarBloque(base["id_rutina"], nombre, minutos)
    for dia in (1, 3, hoy):
        if not dias.existeDia(base["id_rutina"], dia):
            dias.insertarDia(base["id_rutina"], dia)
    fin = rutinas.insertarRutina(uid, "Repertorio del fin de semana", None, formato.ahora_iso())
    for nombre, minutos in (("Ciclo de cuatro acordes", 25), ("Solo lento", 30)):
        bloques.insertarBloque(fin["id_rutina"], nombre, minutos)
    dias.insertarDia(fin["id_rutina"], 6)
    rutinas.insertarRutina(uid, "Rutina vacía", None, formato.ahora_iso())

    sesiones = ModelSesionesPractica()
    for dias_atras, minutos, hechos in ((1, 38, 3), (2, 25, 2), (4, 45, 3), (6, 12, 1), (9, 52, 3)):
        antes = formato.ahora_utc() - timedelta(days=dias_atras)
        sesion = sesiones.insertarSesion(uid, base["id_rutina"], base["nombre"], "Tocar sin errores")
        sesiones.iniciarSesion(sesion["id_sesion"], uid, antes.isoformat(timespec="seconds"), 3)
        sesiones.guardarNota(sesion["id_sesion"], uid, "Me costó el cambio de Am a F.")
        sesiones.finalizarSesion(sesion["id_sesion"], uid,
                                 (antes + timedelta(minutes=minutos)).isoformat(timespec="seconds"),
                                 minutos * 60, hechos, 3)

    preparar_historial_largo(uid, base)


def preparar_historial_largo(uid: int, rutina: dict) -> None:
    """24 sesiones más (dos por día durante 12 días) para ver la gráfica con varios días y la paginación del
    historial (RF59 y RF60): una de 30 segundos, una de una hora, una con notas largas y una de una rutina que
    ya no existe."""
    sesiones = ModelSesionesPractica()
    ahora = formato.ahora_utc()
    minutos_de = (28, 35, 15, 45, 20, 62, 0.5, 33, 41, 18, 55, 25)
    metas = ("Tocar sin errores", None, "Llegar a 80 bpm", "Cambios de acorde limpios", None, "Memorizar el solo")
    for n in range(24):
        antes = ahora - timedelta(days=n // 2, hours=1 + (n % 2) * 5)
        segundos = int(minutos_de[n % len(minutos_de)] * 60)
        hechos = n % 4
        eliminada = n == 9
        sesion = sesiones.insertarSesion(uid, None if eliminada else rutina["id_rutina"],
                                         "Rutina anterior (eliminada)" if eliminada else rutina["nombre"],
                                         metas[n % len(metas)])
        sesiones.iniciarSesion(sesion["id_sesion"], uid, antes.isoformat(timespec="seconds"), 3)
        if n == 3:
            sesiones.guardarNota(sesion["id_sesion"], uid,
                                 "Hoy me concentré en el cambio de Am a F.\nLa mano izquierda se cansa al llegar al "
                                 "compás 7; probar con el metrónomo a 70 bpm y subir de a 5.\n\nPendiente: grabarme "
                                 "para escuchar el ritmo del pulgar.")
        elif n % 3 == 0:
            sesiones.guardarNota(sesion["id_sesion"], uid, "Salió mejor que ayer.")
        sesiones.finalizarSesion(sesion["id_sesion"], uid,
                                 (antes + timedelta(seconds=segundos)).isoformat(timespec="seconds"),
                                 segundos, hechos, 3)


if __name__ == "__main__":
    preparar()
    print("ChordVault (demostración): http://localhost:%s   cuenta: ana@correo.com / Clave1234" % (sys.argv[1] if len(sys.argv) > 1 else "8080"))
    aplicacion.app.run()
