"""Repertorio de ejemplo: fichas «sin audio», piezas que suenan, carga automática y manual, y adjuntar un MP3."""
import json
import logging

import pytest

import audio_prueba
import config
from conftest import aviso, error_de
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, audio_midi, catalogos, conversion, ejemplos, partitura


@pytest.fixture
def con_ejemplos(monkeypatch):
    """Las cuentas nuevas reciben los ejemplos (en el resto de las pruebas vienen desactivados)."""
    monkeypatch.setattr(config, "CARGAR_EJEMPLOS", True)


@pytest.fixture
def sincrona(monkeypatch):
    monkeypatch.setattr(conversion, "SINCRONA", True)


@pytest.fixture(scope="module")
def mp3_escala() -> bytes:
    return audio_prueba.escala_do_mayor(bpm=100)[0]


@pytest.fixture
def ana(cliente):
    return cliente.entrar()


def filas(bd):
    return bd.filas("lista_canciones")


def por_titulo(bd, titulo):
    return next(f for f in filas(bd) if f["titulo"] == titulo)


def con_token(bd, titulo):
    """Fila de la canción con su token firmado (el que lleva la URL)."""
    return ModelListaCanciones().buscarCancion(por_titulo(bd, titulo)["id_cancion"], por_titulo(bd, titulo)["id_usuario"])


# =========================================================================== los datos
class TestCatalogo:
    def test_los_archivos_de_ejemplo_estan_completos_y_dentro_de_los_catalogos(self):
        assert ejemplos.errores_del_catalogo() == []

    def test_hay_fichas_de_varios_generos_y_de_maneskin(self):
        fichas = [e for e in ejemplos.catalogo() if e["tipo"] == "ficha"]
        assert len(fichas) >= 30
        assert sum(1 for f in fichas if f["artista"] == "Måneskin") >= 10
        assert {"Rock", "Pop", "Balada", "Blues", "Jazz", "Reguetón"} <= {f["genero"] for f in fichas}
        zitti = next(f for f in fichas if f["titulo"] == "Zitti e buoni")
        assert (zitti["tono"], zitti["tempo_bpm"]) == ("Em", 103)

    def test_las_fichas_no_inventan_tonos(self):
        """Solo llevan tono las fichas confirmadas; el resto queda vacío para que la persona lo escriba."""
        fichas = [e for e in ejemplos.catalogo() if e["tipo"] == "ficha"]
        sin_tono = [f["titulo"] for f in fichas if not f["tono"]]
        assert "I Wanna Be Your Slave" in sin_tono and "Coraline" in sin_tono

    def test_las_piezas_que_suenan_son_de_dominio_publico_u_originales(self):
        piezas = [e for e in ejemplos.catalogo() if e["tipo"] == "pieza"]
        assert len(piezas) == 9
        permitidos = {"Ludwig van Beethoven", "Johann Pachelbel", "Tradicional", "ChordVault (original)"}
        assert {p["artista"] for p in piezas} <= permitidos

    @pytest.mark.parametrize("pieza", [e for e in ejemplos.catalogo() if e["tipo"] == "pieza"], ids=lambda p: p["id"])
    def test_cada_pieza_tiene_audio_midi_y_partitura_que_coinciden(self, pieza):
        base = ejemplos.CARPETA_PIEZAS / pieza["id"]
        mp3 = base.with_suffix(".mp3")
        assert archivos.validar_formato_mp3("x.mp3", mp3.read_bytes()) == ""
        assert mp3.stat().st_size < config.MAX_BYTES
        notas = audio_midi.contar_notas_midi(base.with_suffix(".mid"))
        documento = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
        assert notas > 0 and partitura.documento_valido(documento)
        figuras = sum(1 for c in documento["compases"] for f in c["notas"] if not f["duracion"].endswith("r"))
        assert figuras == notas                                   # cada nota del MIDI está en la partitura
        assert len(documento["compases"]) == pieza["compases"]
        assert documento["tempo_bpm"] == pieza["tempo_bpm"]
        assert abs(documento["duracion_segundos"] - pieza["duracion_segundos"]) <= 1
        assert pieza["tono"] in catalogos.TONOS


# =========================================================================== cuenta nueva
class TestCuentaNueva:
    def test_la_cuenta_nueva_empieza_con_los_ejemplos(self, cliente, bd, almacen_dir, con_ejemplos):
        assert cliente.registrar().estado == 303
        assert len(filas(bd)) == len(ejemplos.catalogo())
        fichas = [f for f in filas(bd) if f["estado_conversion"] == "sin_audio"]
        piezas = [f for f in filas(bd) if f["estado_conversion"] == "lista"]
        assert len(piezas) == 9 and len(fichas) == len(filas(bd)) - 9
        for ficha in fichas:
            assert ficha["archivo_mp3"] is None and ficha["archivo_midi"] is None and ficha["archivo_partitura"] is None
        for pieza in piezas:
            for campo in ("archivo_mp3", "archivo_midi", "archivo_partitura"):
                assert (almacen_dir / pieza[campo]).is_file(), (pieza["titulo"], campo)
            assert pieza["duracion_segundos"] and pieza["tempo_bpm"]

    def test_con_la_opcion_apagada_la_cuenta_empieza_vacia(self, cliente, bd, monkeypatch):
        monkeypatch.setattr(config, "CARGAR_EJEMPLOS", False)
        assert cliente.registrar().estado == 303
        assert filas(bd) == []

    def test_si_los_ejemplos_fallan_la_cuenta_se_crea_igual(self, cliente, bd, con_ejemplos, monkeypatch, caplog):
        def falla(id_usuario):
            raise ConnectionError("sin red")
        monkeypatch.setattr(ejemplos, "sembrar", falla)
        with caplog.at_level(logging.ERROR):
            respuesta = cliente.registrar()
        assert respuesta.estado == 303 and respuesta.ubicacion == "/login"
        assert len(bd.filas("usuarios")) == 1 and filas(bd) == []
        assert "E102" in caplog.text

    def test_cada_cuenta_recibe_sus_propios_archivos(self, cliente, app, bd, almacen_dir, con_ejemplos):
        from conftest import Navegador
        cliente.registrar()
        Navegador(app).registrar(nombre="Luis", correo="luis@correo.com")
        ids = {f["id_usuario"] for f in filas(bd)}
        assert len(ids) == 2
        for id_usuario in ids:
            suyas = [f for f in filas(bd) if f["id_usuario"] == id_usuario]
            assert len(suyas) == len(ejemplos.catalogo())
            assert all(f["archivo_mp3"].startswith(f"audio/{id_usuario}/") for f in suyas if f["archivo_mp3"])
        rutas = [f["archivo_mp3"] for f in filas(bd) if f["archivo_mp3"]]
        assert len(rutas) == len(set(rutas))                         # nadie comparte el archivo de otra cuenta

    def test_al_eliminar_las_carpetas_de_la_cuenta_no_queda_nada_de_los_ejemplos(self, cliente, bd, almacen_dir,
                                                                                con_ejemplos):
        cliente.registrar()
        id_usuario = filas(bd)[0]["id_usuario"]
        assert any((almacen_dir / "midi" / str(id_usuario)).iterdir())
        assert archivos.borrar_carpetas_usuario(id_usuario)
        for subcarpeta in archivos.SUBCARPETAS:
            assert not (almacen_dir / subcarpeta / str(id_usuario)).exists()


# =========================================================================== botón «Cargar canciones de ejemplo»
class TestCargarEjemplos:
    def test_el_boton_aparece_con_el_numero_de_ejemplos_que_faltan(self, ana, bd):
        html = ana.get("/repertorio").html
        assert 'action="/cargar_ejemplos"' in html
        assert f"Cargar canciones de ejemplo ({len(ejemplos.catalogo())})" in html

    def test_carga_los_ejemplos_sin_tocar_las_canciones_propias(self, ana, bd):
        propia = ModelListaCanciones().insertarCancion(bd_usuario(bd), "Mi canción", "Yo", "Rock", "Em",
                                                       "audio/x.mp3", "2026-01-01T00:00:00+00:00")
        respuesta = ana.post("/cargar_ejemplos")
        assert respuesta.estado == 303 and respuesta.ubicacion == "/repertorio"
        assert len(filas(bd)) == len(ejemplos.catalogo()) + 1
        assert por_titulo(bd, "Mi canción")["id_cancion"] == propia["id_cancion"]
        assert "Se agregaron" in aviso(ana.get("/repertorio").html)

    def test_repetirlo_no_duplica_nada_y_el_boton_desaparece(self, ana, bd):
        ana.post("/cargar_ejemplos")
        total = len(filas(bd))
        ana.post("/cargar_ejemplos")
        assert len(filas(bd)) == total
        pagina = ana.get("/repertorio")
        assert "/cargar_ejemplos" not in pagina.html
        assert "Ya tienes todas las canciones de ejemplo" in (aviso(pagina.html) or "")

    def test_no_repite_una_cancion_que_ya_tiene_aunque_cambien_las_mayusculas(self, ana, bd):
        ModelListaCanciones().insertarCancion(bd_usuario(bd), "ZITTI E BUONI", "måneskin", "Rock", "Em",
                                              "audio/x.mp3", "2026-01-01T00:00:00+00:00")
        ana.post("/cargar_ejemplos")
        assert sum(1 for f in filas(bd) if f["titulo"].casefold() == "zitti e buoni") == 1

    def test_si_borra_un_ejemplo_se_puede_volver_a_cargar_solo_ese(self, ana, bd, almacen_dir):
        ana.post("/cargar_ejemplos")
        total = len(filas(bd))
        ficha = con_token(bd, "Coraline")
        assert ana.post(f"/borrar_cancion/{ficha['token']}").estado == 303
        assert len(filas(bd)) == total - 1
        assert "Cargar canciones de ejemplo (1)" in ana.get("/repertorio").html
        ana.post("/cargar_ejemplos")
        assert len(filas(bd)) == total

    def test_exige_sesion_y_token_csrf(self, ana, cliente, bd, app):
        from conftest import Navegador
        assert Navegador(app).post("/cargar_ejemplos", csrf=False).ubicacion == "/login"
        assert ana.post("/cargar_ejemplos", csrf=False).estado == 400
        assert filas(bd) == []
        assert ana.get("/cargar_ejemplos").ubicacion == "/repertorio"      # entrar con un enlace no carga nada
        assert filas(bd) == []

    def test_si_la_base_rechaza_el_lote_no_quedan_archivos(self, ana, bd, almacen_dir, monkeypatch, caplog):
        def falla(self, filas_):
            raise ConnectionError("sin red")
        monkeypatch.setattr(ModelListaCanciones, "insertarVarias", falla)
        with caplog.at_level(logging.ERROR):
            respuesta = ana.post("/cargar_ejemplos")
        assert respuesta.estado == 500 and "E301" in respuesta.html
        assert filas(bd) == []
        assert [p for p in almacen_dir.rglob("*") if p.is_file()] == []

    def test_los_filtros_encuentran_las_fichas(self, ana, bd):
        ana.post("/cargar_ejemplos")
        lista = ana.get("/repertorio?q=m%C3%A5neskin").html
        assert "Zitti e buoni" in lista and "Bohemian Rhapsody" not in lista
        assert "Sin audio" in lista
        por_tono = ana.get("/repertorio?tono=Em").html
        assert "Zitti e buoni" in por_tono and "Riff de rock en Mi menor" in por_tono


def bd_usuario(bd) -> int:
    return bd.filas("usuarios")[0]["id_usuario"]


# =========================================================================== una ficha sin audio
class TestFicha:
    @pytest.fixture
    def ficha(self, ana, bd):
        ana.post("/cargar_ejemplos")
        return con_token(bd, "Zitti e buoni")

    def test_la_ficha_muestra_sus_datos_y_ofrece_adjuntar_el_mp3(self, ana, ficha):
        html = ana.get(f"/ver_cancion/{ficha['token']}").html
        assert "Esta canción es una ficha" in html
        assert "Sin audio" in html and "etiqueta-info" in html
        assert "103 BPM" in html and "<dd>Em</dd>" in html
        assert f'href="/adjuntar_audio/{ficha["token"]}"' in html
        assert "La partitura aún no está lista" not in html and "Abrir partitura" not in html
        assert f'href="/editar_cancion/{ficha["token"]}"' in html

    def test_la_lista_la_marca_como_sin_audio(self, ana, ficha):
        assert 'class="etiqueta etiqueta-info">Sin audio<' in ana.get("/repertorio?q=zitti").html

    def test_el_visor_manda_a_adjuntar_el_mp3(self, ana, ficha):
        respuesta = ana.get(f"/visor/{ficha['token']}")
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/adjuntar_audio/{ficha['token']}"
        assert "no tiene audio" in aviso(ana.get(respuesta.ubicacion).html)

    def test_no_hay_conversion_que_mostrar(self, ana, ficha):
        assert ana.get(f"/estado_conversion/{ficha['token']}").ubicacion == f"/ver_cancion/{ficha['token']}"
        datos = ana.get(f"/estado_conversion_json/{ficha['token']}").json
        assert datos["estado"] == "sin_audio" and datos["porcentaje"] == 0

    def test_no_hay_audio_ni_midi_ni_partitura_que_entregar(self, ana, ficha):
        for ruta in ("audio", "midi", "partitura"):
            assert ana.get(f"/{ruta}/{ficha['token']}").estado == 404

    def test_la_conversion_nunca_intenta_convertir_una_ficha(self, ana, bd, ficha, sincrona):
        conversion.iniciar(ficha["id_cancion"])
        assert por_titulo(bd, "Zitti e buoni")["estado_conversion"] == "sin_audio"
        assert ficha["id_cancion"] not in {f["id_cancion"] for f in ModelListaCanciones().obtenerEnProceso()}

    def test_se_puede_editar_y_conserva_su_estado(self, ana, bd, ficha):
        respuesta = ana.post(f"/editar_cancion/{ficha['token']}", {
            "titulo": "Zitti e buoni", "artista": "Måneskin", "genero": "Rock", "tono": "Em"})
        assert respuesta.estado == 303
        assert por_titulo(bd, "Zitti e buoni")["estado_conversion"] == "sin_audio"

    def test_se_puede_eliminar(self, ana, bd, ficha):
        assert ana.post(f"/borrar_cancion/{ficha['token']}").estado == 303
        assert all(f["titulo"] != "Zitti e buoni" for f in filas(bd))


# =========================================================================== adjuntar un MP3
class TestAdjuntarAudio:
    @pytest.fixture
    def ficha(self, ana, bd):
        ana.post("/cargar_ejemplos")
        return con_token(bd, "Coraline")

    def subir(self, cliente, ficha, contenido, nombre="coraline.mp3", csrf=True):
        enviados = {} if contenido is None else {"archivo": (nombre, contenido, "audio/mpeg")}
        return cliente.post_multipart(f"/adjuntar_audio/{ficha['token']}", {}, enviados, csrf=csrf)

    def test_el_formulario_pide_el_mp3(self, ana, ficha):
        html = ana.get(f"/adjuntar_audio/{ficha['token']}").html
        assert "<h1>Adjuntar audio</h1>" in html and "Coraline" in html
        assert 'enctype="multipart/form-data"' in html and 'type="file"' in html
        assert f'action="/adjuntar_audio/{ficha["token"]}"' in html
        assert "Solo archivos .mp3 de hasta 20 MB" in html and 'name="csrf"' in html

    def test_con_un_mp3_real_se_convierte_hasta_tener_partitura(self, ana, bd, almacen_dir, ficha, mp3_escala, sincrona):
        respuesta = self.subir(ana, ficha, mp3_escala)
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/estado_conversion/{ficha['token']}"
        fila = por_titulo(bd, "Coraline")
        assert fila["estado_conversion"] == "lista"
        for campo in ("archivo_mp3", "archivo_midi", "archivo_partitura"):
            assert (almacen_dir / fila[campo]).is_file()
        assert ana.get(f"/visor/{ficha['token']}").estado == 200
        assert ana.get(f"/audio/{ficha['token']}").estado == 200

    def test_sin_conversion_en_marcha_queda_pendiente_con_su_audio(self, ana, bd, almacen_dir, ficha, mp3_escala,
                                                                   monkeypatch):
        arrancadas = []
        monkeypatch.setattr(conversion, "iniciar", lambda i: arrancadas.append(i))
        self.subir(ana, ficha, mp3_escala)
        fila = por_titulo(bd, "Coraline")
        assert fila["estado_conversion"] == "pendiente" and arrancadas == [ficha["id_cancion"]]
        assert (almacen_dir / fila["archivo_mp3"]).read_bytes() == mp3_escala
        assert fila["archivo_mp3"].startswith(f"audio/{fila['id_usuario']}/")

    @pytest.mark.parametrize("nombre,contenido,mensaje", [
        ("notas.txt", b"hola", archivos.MSG_FORMATO),
        ("vacio.mp3", b"", archivos.MSG_VACIO),
        ("falso.mp3", b"esto no es un mp3", archivos.MSG_FORMATO),
    ])
    def test_un_archivo_que_no_sirve_no_cambia_nada(self, ana, bd, almacen_dir, ficha, nombre, contenido, mensaje):
        antes = set((almacen_dir / "audio").rglob("*.mp3"))
        respuesta = self.subir(ana, ficha, contenido, nombre)
        assert respuesta.estado == 200 and error_de(respuesta.html, "archivo") == mensaje
        assert por_titulo(bd, "Coraline")["estado_conversion"] == "sin_audio"
        assert set((almacen_dir / "audio").rglob("*.mp3")) == antes          # no se guardó nada

    def test_sin_archivo_pide_seleccionarlo(self, ana, bd, ficha):
        respuesta = self.subir(ana, ficha, None)
        assert error_de(respuesta.html, "archivo") == archivos.MSG_SIN_ARCHIVO

    def test_exige_el_token_csrf(self, ana, bd, ficha, mp3_escala):
        assert self.subir(ana, ficha, mp3_escala, csrf=False).estado == 400
        assert por_titulo(bd, "Coraline")["estado_conversion"] == "sin_audio"

    def test_una_cancion_de_otra_cuenta_no_existe(self, app, ana, bd, ficha, mp3_escala):
        from conftest import Navegador
        luis = Navegador(app).entrar("Luis", "luis@correo.com")
        assert luis.get(f"/adjuntar_audio/{ficha['token']}").estado == 404
        assert self.subir(luis, ficha, mp3_escala).estado == 404
        assert por_titulo(bd, "Coraline")["estado_conversion"] == "sin_audio"

    def test_una_cancion_que_ya_tiene_audio_no_se_puede_reemplazar(self, ana, bd, almacen_dir, ficha, mp3_escala,
                                                                   sincrona):
        self.subir(ana, ficha, mp3_escala)
        antes = por_titulo(bd, "Coraline")["archivo_mp3"]
        assert ana.get(f"/adjuntar_audio/{ficha['token']}").ubicacion == f"/ver_cancion/{ficha['token']}"
        respuesta = self.subir(ana, ficha, mp3_escala)
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/ver_cancion/{ficha['token']}"
        assert por_titulo(bd, "Coraline")["archivo_mp3"] == antes
        assert "ya tiene audio" in aviso(ana.get(respuesta.ubicacion).html)
        assert sum(1 for f in filas(bd) if f["archivo_mp3"]) == 10               # 9 piezas + la que se adjuntó
        assert len(list((almacen_dir / "audio").rglob("*.mp3"))) == 10           # el segundo envío no dejó su archivo

    def test_si_la_base_falla_no_queda_el_mp3_huerfano(self, ana, bd, almacen_dir, ficha, mp3_escala, monkeypatch,
                                                      caplog):
        def falla(self, *args):
            raise ConnectionError("sin red")
        antes = {p for p in (almacen_dir / "audio").rglob("*.mp3")}
        monkeypatch.setattr(ModelListaCanciones, "adjuntarAudio", falla)
        with caplog.at_level(logging.ERROR):
            respuesta = self.subir(ana, ficha, mp3_escala)
        assert respuesta.estado == 500 and "E201" in respuesta.html
        assert {p for p in (almacen_dir / "audio").rglob("*.mp3")} == antes
        assert por_titulo(bd, "Coraline")["estado_conversion"] == "sin_audio"


# =========================================================================== una pieza que suena
class TestPieza:
    @pytest.fixture
    def pieza(self, ana, bd):
        ana.post("/cargar_ejemplos")
        return con_token(bd, "Himno a la Alegría")

    def test_se_abre_la_partitura(self, ana, pieza):
        html = ana.get(f"/visor/{pieza['token']}").html
        assert "Himno a la Alegría" in html
        datos = ana.get(f"/partitura/{pieza['token']}")
        assert datos.estado == 200 and len(datos.json["compases"]) == 16

    def test_suena_y_se_puede_mover_la_barra(self, ana, pieza):
        completo = ana.get(f"/audio/{pieza['token']}")
        assert completo.estado == 200 and completo.cabecera("Content-Type").startswith("audio/mpeg")
        parcial = ana.get(f"/audio/{pieza['token']}", cabeceras={"Range": "bytes=0-99"})
        assert parcial.estado == 206 and len(parcial.cuerpo) == 100

    def test_se_puede_bajar_el_midi(self, ana, pieza):
        assert ana.get(f"/midi/{pieza['token']}").cuerpo[:4] == b"MThd"

    def test_la_pagina_de_datos_muestra_duracion_y_tempo(self, ana, pieza):
        html = ana.get(f"/ver_cancion/{pieza['token']}").html
        assert "108 BPM" in html and "Lista" in html and "Abrir partitura" in html

    def test_si_sus_archivos_no_estan_en_este_equipo_se_restauran(self, ana, bd, almacen_dir, pieza):
        """Cuando varias personas comparten la misma base de datos, la fila existe pero almacen/ está vacío."""
        fila = por_titulo(bd, "Himno a la Alegría")
        rutas = [fila["archivo_mp3"], fila["archivo_midi"], fila["archivo_partitura"]]
        for r in rutas:
            (almacen_dir / r).unlink()
        html = ana.get(f"/visor/{pieza['token']}").html
        assert "No pudimos mostrar la partitura" in html and 'id="visor-app"' in html     # el aviso queda oculto
        assert all((almacen_dir / r).is_file() for r in rutas)
        assert len(ana.get(f"/partitura/{pieza['token']}").json["compases"]) == 16
        assert ana.get(f"/audio/{pieza['token']}").estado == 200

    def test_un_mp3_propio_sin_archivo_no_se_inventa(self, ana, bd, almacen_dir):
        """Solo se reconstruyen las piezas del catálogo: nunca una canción con el MP3 de la persona."""
        ana.post("/cargar_ejemplos")
        fila = por_titulo(bd, "Coraline")
        assert ejemplos.restaurar_archivos({**fila, "estado_conversion": "lista",
                                            "archivo_partitura": "partituras/1/x.json"}) is False

    def test_al_eliminarla_se_borran_sus_tres_archivos(self, ana, bd, almacen_dir, pieza):
        fila = por_titulo(bd, "Himno a la Alegría")
        rutas = [fila["archivo_mp3"], fila["archivo_midi"], fila["archivo_partitura"]]
        assert all((almacen_dir / r).is_file() for r in rutas)
        assert ana.post(f"/borrar_cancion/{pieza['token']}").estado == 303
        assert not any((almacen_dir / r).exists() for r in rutas)
        # las demás piezas conservan sus archivos
        otra = por_titulo(bd, "Canon en Re (arpegios)")
        assert (almacen_dir / otra["archivo_partitura"]).is_file()
