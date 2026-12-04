"""Pruebas de la conversión MP3 -> MIDI -> partitura (RF15, RF16, RF18, RTT04 y RTT05).

Se usan melodías sintéticas codificadas en MP3 (tests/audio_prueba.py), así que no hace falta
ningún archivo con derechos de autor.
"""
import threading
import time
from pathlib import Path

import pytest

import audio_prueba
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import archivos, audio_midi, conversion, partitura
from mvc.services.audio_midi import MSG_GENERAL, MSG_LEER, MSG_PARTITURA, MSG_SIN_NOTAS


# --------------------------------------------------------------------------- ayudas
def escribir_midi(destino: Path, notas: list[tuple[float, float, int]], bpm: int = 120) -> Path:
    """Crea un MIDI con notas (inicio_en_pulsos, duracion_en_pulsos, altura)."""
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
                                  velocity=80 if es_inicio else 0, time=tick - previo))
        previo = tick
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivo.save(str(destino))
    return destino


def crear_usuario(correo: str = "ana@correo.com", instrumento: str = "Guitarra") -> int:
    fila = ModelUsuarios().insertarUsuario("Ana López", correo, "hash", "1.0",
                                           "2026-11-27 10:00:00", "2026-11-27 10:00:00", instrumento)
    return fila["id_usuario"]


def crear_cancion(id_usuario: int, mp3: bytes, titulo: str = "Prueba") -> dict:
    ruta = archivos.guardar_audio(id_usuario, mp3)
    return ModelListaCanciones().insertarCancion(id_usuario, titulo, "Artista", "Pop", "C", ruta,
                                                 "2026-11-27 10:05:00")


def fila_de(id_cancion: int) -> dict:
    return ModelListaCanciones().buscarParaConversion(id_cancion)


# --------------------------------------------------------------------------- audios (se generan una sola vez)
@pytest.fixture(scope="module")
def mp3_escala() -> bytes:
    return audio_prueba.escala_do_mayor(bpm=100)[0]


@pytest.fixture(scope="module")
def mp3_silencio() -> bytes:
    return audio_prueba.silencio(3.0)


@pytest.fixture
def sincrona(monkeypatch):
    """La conversión corre en el mismo hilo de la prueba."""
    monkeypatch.setattr(conversion, "SINCRONA", True)


# =========================================================================== partitura (RF16)
class TestPartitura:
    def test_nombre_de_clave_vexflow(self):
        assert partitura.clave_vexflow(60) == "c/4"
        assert partitura.clave_vexflow(54) == "f#/3"
        assert partitura.clave_vexflow(72) == "c/5"
        assert partitura.clave_vexflow(21) == "a/0"

    def test_escala_de_ocho_negras_son_dos_compases(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "esc.mid",
                             [(i, 1, a) for i, a in enumerate([60, 62, 64, 65, 67, 69, 71, 72])], bpm=100)
        documento = partitura.construir(partitura.leer_notas(midi), 100, 4.8)
        assert documento["version"] == 1 and documento["compas"] == "4/4" and documento["tempo_bpm"] == 100
        assert len(documento["compases"]) == 2
        primero, segundo = documento["compases"]
        assert [n["duracion"] for n in primero["notas"]] == ["q"] * 4
        assert [n["claves"] for n in primero["notas"]] == [["c/4"], ["d/4"], ["e/4"], ["f/4"]]
        assert [n["claves"] for n in segundo["notas"]] == [["g/4"], ["a/4"], ["b/4"], ["c/5"]]
        assert primero["numero"] == 1 and segundo["numero"] == 2
        assert primero["inicio_s"] == 0.0 and primero["fin_s"] == pytest.approx(2.4)
        assert segundo["inicio_s"] == pytest.approx(2.4) and segundo["fin_s"] == pytest.approx(4.8)

    def test_notas_simultaneas_forman_un_acorde(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "acorde.mid", [(0, 4, 60), (0, 4, 64), (0, 4, 67)], bpm=120)
        documento = partitura.construir(partitura.leer_notas(midi), 120, 2.0)
        figuras = documento["compases"][0]["notas"]
        assert figuras == [{"claves": ["c/4", "e/4", "g/4"], "duracion": "w"}]

    def test_los_huecos_se_llenan_con_silencios(self, almacen_dir):
        # negra en el pulso 0 y negra en el pulso 3: entre las dos hay media nota de silencio
        midi = escribir_midi(almacen_dir / "huecos.mid", [(0, 1, 60), (3, 1, 62)], bpm=120)
        figuras = partitura.construir(partitura.leer_notas(midi), 120, 2.0)["compases"][0]["notas"]
        assert [f["duracion"] for f in figuras] == ["q", "hr", "q"]
        assert figuras[1]["claves"] == ["b/4"]

    def test_silencio_final_completa_el_compas(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "final.mid", [(0, 1, 60)], bpm=120)
        figuras = partitura.construir(partitura.leer_notas(midi), 120, 1.0)["compases"][0]["notas"]
        assert [f["duracion"] for f in figuras] == ["q", "hr", "qr"]

    def test_cada_compas_suma_dieciseis_ranuras(self, almacen_dir):
        valores = {"w": 16, "h": 8, "q": 4, "8": 2, "16": 1}
        midi = escribir_midi(almacen_dir / "mezcla.mid",
                             [(0, 0.5, 60), (0.5, 0.25, 62), (1, 1.5, 64), (3, 2, 65), (6.5, 0.5, 67)], bpm=90)
        documento = partitura.construir(partitura.leer_notas(midi), 90, 8.0)
        for compas in documento["compases"]:
            total = 0
            for figura in compas["notas"]:
                total += valores[figura["duracion"].rstrip("r")]
            assert total == 16, compas

    def test_compas_sin_notas_es_un_silencio_de_redonda(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "vacio.mid", [(0, 1, 60), (8, 1, 62)], bpm=120)
        compases = partitura.construir(partitura.leer_notas(midi), 120, 5.0)["compases"]
        assert len(compases) == 3
        assert compases[1]["notas"] == [{"claves": ["b/4"], "duracion": "wr"}]

    def test_total_de_compases_es_la_duracion_entre_el_compas_redondeada_hacia_arriba(self, almacen_dir):
        # RF16.6: 4/4 a 120 bpm = 2 s por compás; 5.5 s -> 3 compases
        midi = escribir_midi(almacen_dir / "largo.mid", [(0, 1, 60), (10, 1, 62)], bpm=120)       # termina en 5.5 s
        notas = partitura.leer_notas(midi)
        assert partitura.total_compases_esperado(notas, 120) == 3
        assert len(partitura.construir(notas, 120, 5.5)["compases"]) == 3

    def test_no_se_pierde_ninguna_nota(self, almacen_dir):
        alturas = [60 + (i * 7) % 24 for i in range(40)]
        midi = escribir_midi(almacen_dir / "cuarenta.mid", [(i, 1, a) for i, a in enumerate(alturas)], bpm=120)
        documento = partitura.construir(partitura.leer_notas(midi), 120, 20.0)
        claves = [c for compas in documento["compases"] for f in compas["notas"]
                  if not f["duracion"].endswith("r") for c in f["claves"]]
        assert claves == [partitura.clave_vexflow(a) for a in alturas]

    def test_siempre_clave_de_sol_porque_es_partitura_de_guitarra(self, almacen_dir):
        """La guitarra se lee en clave de sol (con el «8» bajo la clave): aunque las notas sean graves no hay clave de fa."""
        grave = escribir_midi(almacen_dir / "grave.mid", [(i, 1, 40 + i) for i in range(4)])
        agudo = escribir_midi(almacen_dir / "agudo.mid", [(i, 1, 64 + i) for i in range(4)])
        for midi in (grave, agudo):
            documento = partitura.construir(partitura.leer_notas(midi), 120, 2.0)
            assert documento["clave"] == "sol" and documento["instrumento"] == "guitarra"
            assert partitura.documento_valido(documento)

    def test_un_json_de_versiones_anteriores_sigue_siendo_valido(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "vieja.mid", [(0, 1, 40)])
        documento = partitura.construir(partitura.leer_notas(midi), 120, 2.0)
        del documento["instrumento"]
        documento["clave"] = "fa"
        assert partitura.documento_valido(documento)
        documento["instrumento"] = "piano"                     # un piano necesita también la mano izquierda
        assert not partitura.documento_valido(documento)

    def test_la_percusion_del_canal_10_se_ignora(self, almacen_dir):
        import mido
        archivo = mido.MidiFile(ticks_per_beat=480)
        pista = mido.MidiTrack()
        archivo.tracks.append(pista)
        pista.append(mido.Message("note_on", channel=9, note=36, velocity=90, time=0))
        pista.append(mido.Message("note_off", channel=9, note=36, velocity=0, time=240))
        pista.append(mido.Message("note_on", channel=0, note=60, velocity=90, time=0))
        pista.append(mido.Message("note_off", channel=0, note=60, velocity=0, time=480))
        destino = almacen_dir / "perc.mid"
        archivo.save(str(destino))
        assert [n[2] for n in partitura.leer_notas(destino)] == [60]

    def test_generar_escribe_el_json_en_la_ruta_del_usuario(self, almacen_dir):
        midi = escribir_midi(almacen_dir / "g.mid", [(0, 1, 60), (1, 1, 62)], bpm=100)
        ruta, total = partitura.generar(7, 42, midi, 100, 1.2)
        assert ruta == "partituras/7/42.json" and total == 1
        guardado = archivos.leer_json(ruta)
        assert guardado["compases"][0]["notas"][0] == {"claves": ["c/4"], "duracion": "q"}

    def test_midi_sin_notas_deja_error_y_no_deja_json(self, almacen_dir):
        import mido
        archivo = mido.MidiFile(ticks_per_beat=480)
        archivo.tracks.append(mido.MidiTrack())
        destino = almacen_dir / "vacio.mid"
        archivo.save(str(destino))
        with pytest.raises(audio_midi.ErrorConversion) as info:
            partitura.generar(7, 43, destino, 100, 1.0)
        assert info.value.mensaje == MSG_PARTITURA == "No pudimos generar la partitura"
        assert not archivos.existe("partituras/7/43.json")

    def test_midi_ilegible_deja_error_y_no_deja_json(self, almacen_dir):
        malo = almacen_dir / "roto.mid"
        malo.write_bytes(b"esto no es un midi")
        with pytest.raises(audio_midi.ErrorConversion):
            partitura.generar(7, 44, malo, 100, 1.0)
        assert not archivos.existe("partituras/7/44.json")

    def test_si_faltan_compases_en_el_json_se_marca_error(self, almacen_dir, monkeypatch):
        """RF16.6: si el JSON guardado tiene menos compases de los esperados, la conversión falla."""
        midi = escribir_midi(almacen_dir / "g2.mid", [(0, 1, 60), (8, 1, 62)], bpm=120)
        original = partitura.construir

        def recortado(*args, **kwargs):
            documento = original(*args, **kwargs)
            documento["compases"] = documento["compases"][:1]
            return documento

        monkeypatch.setattr(partitura, "construir", recortado)
        with pytest.raises(audio_midi.ErrorConversion):
            partitura.generar(7, 45, midi, 120, 5.0)
        assert not archivos.existe("partituras/7/45.json")


# =========================================================================== transcripción de audio (RF15)
class TestTranscripcion:
    def test_escala_de_do_mayor_se_transcribe_exacta(self, mp3_escala, almacen_dir):
        ruta = almacen_dir / "escala.mp3"
        ruta.write_bytes(mp3_escala)
        audio = audio_midi.cargar_audio(ruta)
        assert audio.duracion == pytest.approx(8 * 0.6 + 0.5, abs=0.3)
        destino = almacen_dir / "escala.mid"
        audio_midi.transcribir(audio, ruta, destino)
        assert [n[2] for n in partitura.leer_notas(destino)] == [60, 62, 64, 65, 67, 69, 71, 72]
        assert audio_midi.contar_notas_midi(destino) == 8

    def test_audio_ilegible_lanza_mensaje_de_lectura(self, almacen_dir):
        ruta = almacen_dir / "malo.mp3"
        ruta.write_bytes(b"ID3" + b"\x00" * 200)
        with pytest.raises(audio_midi.ErrorConversion) as info:
            audio_midi.cargar_audio(ruta)
        assert info.value.mensaje == MSG_LEER == "No pudimos leer el archivo de audio"


# =========================================================================== orquestador (RF15, RF16, RF18)
class TestConversion:
    def test_cancion_valida_llega_a_lista(self, sincrona, mp3_escala, almacen_dir):
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        assert cancion["estado_conversion"] == "pendiente"
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "lista" and fila["mensaje_error"] is None
        assert fila["archivo_midi"] == f"midi/{uid}/{cancion['id_cancion']}.mid"
        assert fila["archivo_partitura"] == f"partituras/{uid}/{cancion['id_cancion']}.json"
        assert archivos.existe(fila["archivo_midi"]) and archivos.existe(fila["archivo_partitura"])
        assert archivos.existe(fila["archivo_mp3"])
        assert fila["duracion_segundos"] and 4 <= fila["duracion_segundos"] <= 7
        assert 60 <= fila["tempo_bpm"] <= 180
        documento = archivos.leer_json(fila["archivo_partitura"])
        assert len(documento["compases"]) >= 2

    @pytest.mark.parametrize("instrumento,clave,programa,pentagrama_doble", [
        ("Guitarra", "guitarra", 25, False), ("Piano", "piano", 0, True)])
    def test_la_cuenta_decide_el_instrumento_de_la_partitura(self, sincrona, mp3_escala, instrumento, clave,
                                                            programa, pentagrama_doble):
        import mido
        uid = crear_usuario(instrumento=instrumento)
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "lista"
        documento = archivos.leer_json(fila["archivo_partitura"])
        assert documento["instrumento"] == clave
        assert all(("notas_graves" in c) == pentagrama_doble for c in documento["compases"])
        mensajes = [m for pista in mido.MidiFile(str(archivos.ruta_segura(fila["archivo_midi"]))).tracks for m in pista]
        assert [m.program for m in mensajes if m.type == "program_change"] == [programa]

    def test_si_no_se_puede_consultar_el_instrumento_se_transcribe_como_guitarra(self, sincrona, mp3_escala,
                                                                                monkeypatch, caplog):
        def falla(self, id_usuario):
            raise RuntimeError("sin conexión")
        monkeypatch.setattr(ModelUsuarios, "instrumentoDe", falla)
        uid = crear_usuario(instrumento="Piano")
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "lista"                                 # la conversión no se cae
        assert archivos.leer_json(fila["archivo_partitura"])["instrumento"] == "guitarra"
        assert "No se pudo consultar el instrumento" in caplog.text

    def test_audio_en_silencio_termina_en_error_sin_notas(self, sincrona, mp3_silencio):
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_silencio)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "error"
        assert fila["mensaje_error"] == MSG_SIN_NOTAS == "No encontramos notas en el audio"
        # RF18.4 y RF18.5: se borran el MIDI y el JSON incompletos, se conservan el MP3 y la fila
        assert fila["archivo_midi"] is None and fila["archivo_partitura"] is None
        assert not archivos.existe(f"midi/{uid}/{cancion['id_cancion']}.mid")
        assert not archivos.existe(f"partituras/{uid}/{cancion['id_cancion']}.json")
        assert archivos.existe(fila["archivo_mp3"])

    def test_mp3_corrupto_termina_en_error_de_lectura(self, sincrona):
        uid = crear_usuario()
        cancion = crear_cancion(uid, b"ID3" + b"\x00" * 500)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "error"
        assert fila["mensaje_error"] == "No pudimos leer el archivo de audio"

    def test_fallo_inesperado_usa_el_mensaje_general(self, sincrona, mp3_escala, monkeypatch, caplog):
        def explota(*args, **kwargs):
            raise RuntimeError("falla simulada")

        monkeypatch.setattr(audio_midi, "transcribir", explota)
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "error"
        assert fila["mensaje_error"] == MSG_GENERAL == "Ocurrió un problema al convertir la canción"
        assert "falla simulada" in caplog.text            # queda en el log, el usuario ve solo el mensaje general

    def test_fallo_al_generar_la_partitura_borra_el_midi(self, sincrona, mp3_escala, monkeypatch):
        def sin_partitura(*args, **kwargs):
            raise audio_midi.ErrorConversion(MSG_PARTITURA)

        monkeypatch.setattr(partitura, "generar", sin_partitura)
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        fila = fila_de(cancion["id_cancion"])
        assert fila["estado_conversion"] == "error"
        assert fila["mensaje_error"] == "No pudimos generar la partitura"
        assert fila["archivo_midi"] is None and fila["archivo_partitura"] is None
        assert not archivos.existe(f"midi/{uid}/{cancion['id_cancion']}.mid")
        assert archivos.existe(fila["archivo_mp3"])

    def test_pasa_por_las_etapas_en_orden(self, sincrona, mp3_escala, monkeypatch):
        vistos: list[str] = []
        original = ModelListaCanciones.actualizarEstado

        def espia(self, id_cancion, estado, *args, **kwargs):
            vistos.append(estado)
            return original(self, id_cancion, estado, *args, **kwargs)

        monkeypatch.setattr(ModelListaCanciones, "actualizarEstado", espia)
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        sin_repetidos = [e for i, e in enumerate(vistos) if i == 0 or e != vistos[i - 1]]
        assert sin_repetidos == ["convirtiendo_midi", "generando_partitura", "lista"]

    def test_una_cancion_ya_lista_no_se_vuelve_a_convertir(self, sincrona, mp3_escala, monkeypatch):
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        conversion.iniciar(cancion["id_cancion"])
        llamadas = []
        monkeypatch.setattr(audio_midi, "cargar_audio", lambda *a, **k: llamadas.append(1))
        conversion.iniciar(cancion["id_cancion"])
        assert llamadas == []
        assert fila_de(cancion["id_cancion"])["estado_conversion"] == "lista"

    def test_si_la_cancion_se_borra_durante_la_conversion_no_quedan_archivos(self, sincrona, mp3_escala, monkeypatch):
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_escala)
        original = audio_midi.transcribir

        def transcribir_y_borrar(audio, ruta_mp3, destino):
            original(audio, ruta_mp3, destino)
            ModelListaCanciones().borrarCancion(cancion["id_cancion"], uid)      # el usuario la elimina a la mitad

        monkeypatch.setattr(audio_midi, "transcribir", transcribir_y_borrar)
        conversion.iniciar(cancion["id_cancion"])
        assert not archivos.existe(f"midi/{uid}/{cancion['id_cancion']}.mid")
        assert not archivos.existe(f"partituras/{uid}/{cancion['id_cancion']}.json")

    def test_recuperar_pendientes_reanuda_las_que_quedaron_a_medias(self, sincrona, mp3_escala):
        uid = crear_usuario()
        a = crear_cancion(uid, mp3_escala, "A")
        b = crear_cancion(uid, mp3_escala, "B")
        ModelListaCanciones().actualizarEstado(b["id_cancion"], "convirtiendo_midi")     # el servidor se apagó aquí
        listo = crear_cancion(uid, mp3_escala, "C")
        ModelListaCanciones().actualizarEstado(listo["id_cancion"], "lista")
        assert conversion.recuperar_pendientes() == 2
        assert fila_de(a["id_cancion"])["estado_conversion"] == "lista"
        assert fila_de(b["id_cancion"])["estado_conversion"] == "lista"

    def test_recuperar_pendientes_sin_base_de_datos_no_tumba_el_arranque(self, bd):
        bd.tablas_con_fallo.add("lista_canciones")
        assert conversion.recuperar_pendientes() == 0

    def test_un_error_al_guardar_el_estado_de_error_no_mata_el_hilo(self, sincrona, mp3_silencio, bd, caplog):
        uid = crear_usuario()
        cancion = crear_cancion(uid, mp3_silencio)
        original = ModelListaCanciones.actualizarEstado

        def falla_al_marcar_error(self, id_cancion, estado, *args, **kwargs):
            if estado == "error":
                raise ConnectionError("sin red")
            return original(self, id_cancion, estado, *args, **kwargs)

        with pytest.MonkeyPatch.context() as parche:
            parche.setattr(ModelListaCanciones, "actualizarEstado", falla_al_marcar_error)
            conversion.iniciar(cancion["id_cancion"])          # no debe lanzar excepción
        assert "No se pudo guardar el estado de error" in caplog.text

    def test_maximo_dos_conversiones_a_la_vez(self, mp3_escala, monkeypatch):
        """RF15.5: con cuatro canciones, solo dos se convierten al mismo tiempo; el resto espera en `pendiente`."""
        monkeypatch.setattr(conversion, "SINCRONA", False)
        monkeypatch.setattr(conversion, "maximo_simultaneas", 0)
        arranque = threading.Event()
        liberar = threading.Event()
        original = audio_midi.transcribir

        def lenta(audio, ruta_mp3, destino):
            arranque.set()
            liberar.wait(10)
            return original(audio, ruta_mp3, destino)

        monkeypatch.setattr(audio_midi, "transcribir", lenta)
        uid = crear_usuario()
        ids = [crear_cancion(uid, mp3_escala, f"Canción {n}")["id_cancion"] for n in range(4)]
        for id_cancion in ids:
            conversion.iniciar(id_cancion)
        assert arranque.wait(10)
        for _ in range(100):                                  # espera a que las dos primeras estén en `convirtiendo_midi`
            estados = [fila_de(i)["estado_conversion"] for i in ids]
            if estados.count("convirtiendo_midi") == 2:
                break
            time.sleep(0.05)
        assert estados.count("convirtiendo_midi") == 2
        assert estados.count("pendiente") == 2
        assert conversion.conversiones_activas() == 2
        liberar.set()
        conversion.esperar(timeout=120)
        assert conversion.maximo_simultaneas == 2
        assert [fila_de(i)["estado_conversion"] for i in ids] == ["lista"] * 4
