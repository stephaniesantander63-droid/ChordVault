"""Módulo 2: carga y conversión de canciones (RF12 a RF18). Flujos principales y alternativos."""
import html as _html
import re
import time

import pytest

import audio_prueba
from conftest import aviso, error_de
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, conversion, seguridad
from mvc.services.audio_midi import MSG_SIN_NOTAS

LIMITE = 20 * 1024 * 1024        # 20 971 520 bytes
MP3_FALSO = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 600        # solo para las pruebas que no convierten


@pytest.fixture
def sin_conversion(monkeypatch):
    """La canción se registra pero la conversión no arranca (se queda en `pendiente`)."""
    arrancadas: list[int] = []
    monkeypatch.setattr(conversion, "iniciar", lambda id_cancion: arrancadas.append(id_cancion))
    return arrancadas


@pytest.fixture
def sincrona(monkeypatch):
    monkeypatch.setattr(conversion, "SINCRONA", True)


@pytest.fixture(scope="module")
def mp3_escala() -> bytes:
    return audio_prueba.escala_do_mayor(bpm=100)[0]


@pytest.fixture(scope="module")
def mp3_silencio() -> bytes:
    return audio_prueba.silencio(3.0)


@pytest.fixture
def ana(cliente):
    return cliente.entrar()


def subir(cliente, titulo="Wonderwall", artista="Oasis", genero="Rock", tono="Em", contenido=MP3_FALSO,
          nombre="wonderwall.mp3", **extra):
    campos = {"titulo": titulo, "artista": artista, "genero": genero, "tono": tono}
    campos.update(extra)
    archivos_enviados = {} if contenido is None else {"archivo": (nombre, contenido, "audio/mpeg")}
    return cliente.post_multipart("/subir_cancion", campos, archivos_enviados)


def mp3_guardados(almacen_dir):
    return sorted(p for p in (almacen_dir / "audio").rglob("*") if p.is_file())


def canciones(bd):
    return bd.filas("lista_canciones")


# =========================================================================== RF12
class TestRF12Formulario:
    def test_muestra_el_formulario_con_todos_sus_campos(self, ana):
        pagina = ana.get("/subir_cancion")
        assert pagina.estado == 200
        texto = pagina.html
        assert "<h1>Subir canción</h1>" in texto
        for etiqueta in ("Título *", "Artista *", "Género (opcional)", "Tono (opcional)", "Archivo MP3 *"):
            assert f">{etiqueta}</label>" in texto
        assert "Selecciona un género" in texto and "Selecciona un tono" in texto
        assert "Solo archivos .mp3 de hasta 20 MB" in texto
        assert 'enctype="multipart/form-data"' in texto
        assert 'type="file"' in texto and 'accept=".mp3,audio/mpeg"' in texto
        assert 'maxlength="100"' in texto
        assert 'name="csrf"' in texto
        assert re.search(r'<a class="boton boton-secundario boton-bloque" href="/repertorio">Cancelar</a>', texto)
        assert ">Subir canción</button>" in texto
        assert "Vuelve a seleccionar el archivo" not in texto          # solo aparece después de un error

    def test_los_catalogos_tienen_9_generos_y_24_tonos(self, ana):
        texto = ana.get("/subir_cancion").html
        genero = re.search(r'<select id="genero".*?</select>', texto, re.S).group(0)
        tono = re.search(r'<select id="tono".*?</select>', texto, re.S).group(0)
        assert len(re.findall(r'<option value="[^"]+"', genero)) == 9
        assert len(re.findall(r'<option value="[^"]+"', tono)) == 24
        for nombre in ("Rock", "Pop", "Balada", "Jazz", "Blues", "Clásica", "Folclor", "Reguetón", "Otro"):
            assert f'value="{nombre}"' in genero
        for nombre in ("C", "Am", "F#", "C#m"):
            assert f'value="{nombre}"' in tono

    def test_el_boton_dice_subiendo_al_enviar(self, ana):
        assert 'data-texto-envio="Subiendo..."' in ana.get("/subir_cancion").html

    def test_requiere_sesion(self, cliente):
        respuesta = cliente.get("/subir_cancion")
        assert respuesta.estado == 303 and respuesta.ubicacion == "/login"

    def test_subir_una_cancion_la_registra_como_pendiente(self, ana, bd, almacen_dir, sin_conversion):
        respuesta = subir(ana)
        assert respuesta.estado == 303
        fila = canciones(bd)[0]
        assert len(canciones(bd)) == 1
        assert respuesta.ubicacion == f"/estado_conversion/{fila['id_cancion']}:" + respuesta.ubicacion.split(":")[1]
        assert seguridad.validar_hash(respuesta.ubicacion.rsplit("/", 1)[1]) == fila["id_cancion"]
        assert (fila["titulo"], fila["artista"], fila["genero"], fila["tono"]) == ("Wonderwall", "Oasis", "Rock", "Em")
        assert fila["estado_conversion"] == "pendiente"
        assert fila["id_usuario"] == bd.filas("usuarios")[0]["id_usuario"]
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\+00:00)?", fila["fecha_subida"])
        assert fila["archivo_midi"] is None and fila["archivo_partitura"] is None
        assert sin_conversion == [fila["id_cancion"]]                      # RF15 se dispara una vez

    def test_el_mp3_se_guarda_con_la_ruta_de_rnt05(self, ana, bd, almacen_dir, sin_conversion):
        subir(ana)
        fila = canciones(bd)[0]
        id_usuario = fila["id_usuario"]
        assert re.fullmatch(rf"audio/{id_usuario}/\d+_[0-9a-f]{{8}}-[0-9a-f]{{4}}-4[0-9a-f]{{3}}-[89ab][0-9a-f]{{3}}-[0-9a-f]{{12}}\.mp3",
                            fila["archivo_mp3"])
        assert (almacen_dir / fila["archivo_mp3"]).read_bytes() == MP3_FALSO

    def test_genero_y_tono_son_opcionales(self, ana, bd, sin_conversion):
        respuesta = subir(ana, genero="", tono="")
        assert respuesta.estado == 303
        assert canciones(bd)[0]["genero"] is None and canciones(bd)[0]["tono"] is None

    def test_se_quitan_los_espacios_sobrantes(self, ana, bd, sin_conversion):
        subir(ana, titulo="  Hey Jude  ", artista="\tThe Beatles ")
        assert (canciones(bd)[0]["titulo"], canciones(bd)[0]["artista"]) == ("Hey Jude", "The Beatles")

    def test_dos_canciones_iguales_son_dos_filas_con_archivos_distintos(self, ana, bd, almacen_dir, sin_conversion):
        subir(ana)
        subir(ana)
        assert len(canciones(bd)) == 2 and len(mp3_guardados(almacen_dir)) == 2
        assert canciones(bd)[0]["archivo_mp3"] != canciones(bd)[1]["archivo_mp3"]

    def test_el_nombre_del_archivo_nunca_se_usa_como_ruta(self, ana, bd, almacen_dir, sin_conversion):
        subir(ana, nombre="../../../etc/passwd.mp3")
        fila = canciones(bd)[0]
        assert "passwd" not in fila["archivo_mp3"] and ".." not in fila["archivo_mp3"]
        assert [p.relative_to(almacen_dir).parts[0] for p in mp3_guardados(almacen_dir)] == ["audio"]

    def test_post_sin_token_csrf_se_rechaza(self, ana, bd, almacen_dir):
        respuesta = ana.post_multipart("/subir_cancion", {"titulo": "A", "artista": "B"},
                                       {"archivo": ("a.mp3", MP3_FALSO, "audio/mpeg")}, csrf=False)
        assert respuesta.estado == 400
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []


class TestRF12Errores:
    def test_titulo_vacio(self, ana, bd, almacen_dir):
        respuesta = subir(ana, titulo="")
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "titulo") == "El título es obligatorio"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_artista_vacio(self, ana, bd):
        respuesta = subir(ana, artista="   ")
        assert error_de(respuesta.html, "artista") == "El artista es obligatorio"
        assert canciones(bd) == []

    def test_titulo_y_artista_vacios_muestran_los_dos_mensajes(self, ana):
        html = subir(ana, titulo="", artista="").html
        assert error_de(html, "titulo") == "El título es obligatorio"
        assert error_de(html, "artista") == "El artista es obligatorio"

    def test_titulo_de_mas_de_100_caracteres(self, ana, bd):
        html = subir(ana, titulo="x" * 101).html
        assert error_de(html, "titulo") == "El título no puede tener más de 100 caracteres"
        assert canciones(bd) == []

    def test_titulo_de_100_caracteres_es_valido(self, ana, bd, sin_conversion):
        assert subir(ana, titulo="x" * 100, artista="y" * 100).estado == 303
        assert len(canciones(bd)) == 1

    def test_sin_archivo(self, ana, bd):
        respuesta = subir(ana, contenido=None)
        assert error_de(respuesta.html, "archivo") == "Selecciona un archivo MP3"
        assert canciones(bd) == []

    def test_navegador_que_manda_el_campo_sin_nombre_cuenta_como_sin_archivo(self, ana, bd):
        respuesta = subir(ana, contenido=b"", nombre="")
        assert error_de(respuesta.html, "archivo") == "Selecciona un archivo MP3"

    def test_genero_o_tono_fuera_del_catalogo(self, ana, bd):
        html = subir(ana, genero="Cumbia", tono="H#").html
        assert error_de(html, "genero") == "Selecciona una opción de la lista"
        assert error_de(html, "tono") == "Selecciona una opción de la lista"
        assert canciones(bd) == []

    def test_con_errores_conserva_los_datos_y_pide_volver_a_elegir_el_archivo(self, ana):
        html = subir(ana, titulo="", artista="Queen", genero="Rock", tono="Am").html
        assert 'value="Queen"' in html
        assert re.search(r'<option value="Rock" selected>', html) and re.search(r'<option value="Am" selected>', html)
        assert "Vuelve a seleccionar el archivo" in html

    def test_los_datos_escritos_se_escapan_en_la_pantalla(self, ana):
        html = subir(ana, titulo='"><script>alert(1)</script>', artista="").html
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;" in html

    def test_si_falla_la_base_de_datos_se_borra_el_mp3_guardado(self, ana, bd, almacen_dir, caplog, sin_conversion):
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = subir(ana)
        assert respuesta.estado == 500
        assert "No pudimos completar la operación. Código: E201. Inténtalo de nuevo." in respuesta.html
        assert mp3_guardados(almacen_dir) == []                     # RF12 alt. 4: no queda el archivo huérfano
        assert canciones(bd) == []                                  # no quedó ninguna fila
        assert "E201" in caplog.text
        assert "ana@correo.com" not in caplog.text

    def test_si_no_se_puede_escribir_el_mp3_no_se_inserta_la_fila(self, ana, bd, almacen_dir, monkeypatch):
        def sin_disco(*args, **kwargs):
            raise OSError("disco lleno")

        monkeypatch.setattr(archivos, "guardar_audio", sin_disco)
        respuesta = subir(ana)
        assert "Código: E201" in respuesta.html
        assert canciones(bd) == []


# =========================================================================== RF13
class TestRF13Formato:
    @pytest.mark.parametrize("nombre", ["cancion.MP3", "cancion.Mp3", "mi.cancion.final.mp3"])
    def test_la_extension_no_distingue_mayusculas(self, ana, bd, sin_conversion, nombre):
        assert subir(ana, nombre=nombre).estado == 303

    @pytest.mark.parametrize("nombre", ["cancion.wav", "cancion.txt", "cancion.mp3.exe", "cancion", "cancion.mp4"])
    def test_extension_que_no_es_mp3(self, ana, bd, almacen_dir, nombre):
        respuesta = subir(ana, nombre=nombre)
        assert error_de(respuesta.html, "archivo") == "El archivo debe ser un MP3 válido (.mp3)"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_extension_mp3_con_contenido_de_texto(self, ana, bd, almacen_dir):
        respuesta = subir(ana, contenido=b"Esto es un archivo de texto y no un MP3")
        assert error_de(respuesta.html, "archivo") == "El archivo debe ser un MP3 válido (.mp3)"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_un_ejecutable_renombrado_se_rechaza(self, ana, bd):
        respuesta = subir(ana, contenido=b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200)
        assert error_de(respuesta.html, "archivo") == "El archivo debe ser un MP3 válido (.mp3)"
        assert canciones(bd) == []

    def test_archivo_vacio(self, ana, bd, almacen_dir):
        respuesta = subir(ana, contenido=b"")
        assert error_de(respuesta.html, "archivo") == "El archivo está vacío"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_cabecera_id3_es_valida(self, ana, bd, sin_conversion):
        assert subir(ana, contenido=b"ID3" + b"\x00" * 100).estado == 303

    @pytest.mark.parametrize("cabecera", [b"\xff\xfb", b"\xff\xfa", b"\xff\xf3", b"\xff\xe3"])
    def test_cabecera_de_trama_mpeg_es_valida(self, ana, bd, sin_conversion, cabecera):
        assert subir(ana, contenido=cabecera + b"\x90\x00" + b"\x00" * 100).estado == 303

    @pytest.mark.parametrize("cabecera", [b"\xff\x00", b"\x00\xff\xfb", b"RIFF", b"\xff\x1f"])
    def test_cabecera_que_no_es_de_mp3(self, ana, bd, cabecera):
        respuesta = subir(ana, contenido=cabecera + b"\x00" * 100)
        assert error_de(respuesta.html, "archivo") == "El archivo debe ser un MP3 válido (.mp3)"
        assert canciones(bd) == []

    def test_mp3_real_pasa_la_validacion(self, ana, bd, mp3_escala, sin_conversion):
        assert subir(ana, contenido=mp3_escala).estado == 303


# =========================================================================== RF14
class TestRF14Tamano:
    def test_exactamente_20_mb_se_acepta(self, ana, bd, almacen_dir, sin_conversion):
        contenido = b"ID3" + b"\x00" * (LIMITE - 3)
        assert len(contenido) == 20_971_520
        assert subir(ana, contenido=contenido).estado == 303
        assert mp3_guardados(almacen_dir)[0].stat().st_size == LIMITE

    def test_un_byte_mas_se_rechaza(self, ana, bd, almacen_dir):
        contenido = b"ID3" + b"\x00" * (LIMITE - 2)
        assert len(contenido) == LIMITE + 1
        respuesta = subir(ana, contenido=contenido)
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "archivo") == "El archivo supera el límite de 20 MB"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_la_solicitud_completa_demasiado_grande_vuelve_a_mostrar_el_formulario(self, ana, bd, almacen_dir):
        """RF14 alt. 2: el cuerpo supera MAX_CONTENT_LENGTH (21 MB) y se rechaza antes de leerlo."""
        contenido = b"ID3" + b"\x00" * (22 * 1024 * 1024)
        respuesta = subir(ana, contenido=contenido)
        assert respuesta.estado == 413
        assert "<h1>Subir canción</h1>" in respuesta.html
        assert error_de(respuesta.html, "archivo") == "El archivo supera el límite de 20 MB"
        assert canciones(bd) == [] and mp3_guardados(almacen_dir) == []

    def test_el_limite_viene_de_la_configuracion(self):
        import config
        assert config.MAX_BYTES == 20_971_520 and config.MAX_MB == 20
        assert config.MAX_CONTENT_LENGTH == 21 * 1024 * 1024

    def test_el_formulario_publica_el_limite_para_el_javascript(self, ana):
        assert 'data-max-bytes="20971520"' in ana.get("/subir_cancion").html

    def test_el_script_compara_archivo_size_con_20971520(self):
        from pathlib import Path
        js = (Path(__file__).resolve().parent.parent / "static/js/subir_cancion.js").read_text(encoding="utf-8")
        assert "archivo.size > MAX_BYTES" in js and "20971520" in js
        assert "El archivo supera el límite de 20 MB" in js and "preventDefault" in js


# =========================================================================== RF17
def cancion_en_estado(bd, estado, id_usuario=None, **campos):
    """Inserta una canción directamente en la base falsa (sin pasar por la conversión)."""
    from mvc.models.model_usuarios import ModelUsuarios
    if id_usuario is None:
        id_usuario = bd.filas("usuarios")[0]["id_usuario"]
    datos = {"id_usuario": id_usuario, "titulo": "Let It Be", "artista": "The Beatles", "genero": "Rock", "tono": "C",
             "archivo_mp3": archivos.guardar_audio(id_usuario, MP3_FALSO),
             "fecha_subida": "2026-11-27T16:00:00+00:00"}
    fila = ModelListaCanciones().insertarCancion(id_usuario, datos["titulo"], datos["artista"], datos["genero"],
                                                 datos["tono"], datos["archivo_mp3"], datos["fecha_subida"])
    ModelListaCanciones().actualizarEstado(fila["id_cancion"], estado, campos.pop("mensaje_error", None), **campos)
    return ModelListaCanciones().buscarCancion(fila["id_cancion"], id_usuario)


ETAPAS = [
    ("pendiente", "En cola...", 10),
    ("convirtiendo_midi", "Separando el instrumento y convirtiendo a notas...", 40),
    ("generando_partitura", "Dibujando la partitura...", 75),
    ("lista", "La partitura está lista", 100),
]


class TestRF17Avance:
    @pytest.mark.parametrize("estado,etapa,porcentaje", ETAPAS)
    def test_la_pantalla_muestra_la_etapa_y_el_porcentaje(self, ana, bd, estado, etapa, porcentaje):
        cancion = cancion_en_estado(bd, estado)
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        assert pagina.estado == 200
        assert "<h1>Convirtiendo tu canción</h1>" in pagina.html
        assert "<strong>Let It Be</strong>" in pagina.html and "The Beatles" in pagina.html
        assert f'<span id="etapa-avance">{etapa}</span>' in pagina.html
        assert f'value="{porcentaje}"' in pagina.html
        assert f"{porcentaje} %" in pagina.html
        assert f'data-estado="{estado}"' in pagina.html
        assert f'data-url="/estado_conversion_json/{cancion["token"]}"' in pagina.html

    def test_la_pantalla_trae_el_script_que_consulta_cada_2_segundos(self, ana, bd):
        cancion = cancion_en_estado(bd, "pendiente")
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        assert re.search(r'<script src="/static/js/estado_conversion\.js\?v=\d+" defer>', pagina.html)
        from pathlib import Path
        js = (Path(__file__).resolve().parent.parent / "static/js/estado_conversion.js").read_text(encoding="utf-8")
        assert "INTERVALO_MS = 2000" in js and "FALLOS_PARA_AVISAR = 3" in js
        assert "Se perdió la conexión. Reintentando..." in pagina.html      # el aviso existe y arranca oculto
        assert re.search(r'<p id="aviso-conexion"[^>]* hidden>', pagina.html)

    def test_lista_muestra_los_botones_abrir_partitura_e_ir_al_repertorio(self, ana, bd):
        cancion = cancion_en_estado(bd, "lista")
        html = ana.get(f"/estado_conversion/{cancion['token']}").html
        panel = re.search(r'<div id="panel-lista"[^>]*>', html).group(0)
        assert "hidden" not in panel
        assert f'href="/visor/{cancion["token"]}">Ver partitura</a>' in html
        assert 'href="/repertorio">‹ Volver al repertorio</a>' in html

    def test_en_proceso_los_botones_finales_estan_ocultos(self, ana, bd):
        cancion = cancion_en_estado(bd, "convirtiendo_midi")
        html = ana.get(f"/estado_conversion/{cancion['token']}").html
        assert re.search(r'<div id="panel-lista"[^>]* hidden>', html)
        assert re.search(r'<div id="panel-error" hidden>', html)

    @pytest.mark.parametrize("estado,etapa,porcentaje", ETAPAS)
    def test_el_json_devuelve_el_estado_actual(self, ana, bd, estado, etapa, porcentaje):
        cancion = cancion_en_estado(bd, estado)
        respuesta = ana.get(f"/estado_conversion_json/{cancion['token']}")
        assert respuesta.estado == 200
        assert respuesta.cabecera("Content-Type").startswith("application/json")
        assert respuesta.json == {"ok": True, "estado": estado, "etapa": etapa, "porcentaje": porcentaje,
                                  "mensaje_error": None}

    def test_el_json_no_se_guarda_en_cache(self, ana, bd):
        cancion = cancion_en_estado(bd, "pendiente")
        assert ana.get(f"/estado_conversion_json/{cancion['token']}").cabecera("Cache-Control") == "no-store"

    def test_cancion_de_otro_usuario_es_no_encontrado(self, cliente, bd):
        ana = cliente
        ana.entrar()
        ajena = cancion_en_estado(bd, "lista")
        from conftest import Navegador
        luis = Navegador(cliente.app)
        luis.entrar("Luis Pérez", "luis@correo.com")
        pagina = luis.get(f"/estado_conversion/{ajena['token']}")
        assert pagina.estado == 404 and "No encontrado" in pagina.html
        assert "Let It Be" not in pagina.html
        json = luis.get(f"/estado_conversion_json/{ajena['token']}")
        assert json.estado == 404 and json.json == {"ok": False, "mensaje": "No encontrado"}

    def test_id_que_no_existe_es_no_encontrado(self, ana):
        token = seguridad.generar_hash(9999)
        assert ana.get(f"/estado_conversion/{token}").estado == 404
        assert ana.get(f"/estado_conversion_json/{token}").estado == 404

    @pytest.mark.parametrize("token", ["1", "1:abc", "abc", "1:" + "0" * 64, "-1:x", "../../etc/passwd", "1%3A", ""])
    def test_token_alterado_es_no_encontrado(self, ana, bd, token):
        cancion_en_estado(bd, "lista")
        assert ana.get(f"/estado_conversion/{token}").estado == 404
        assert ana.get(f"/estado_conversion_json/{token}").estado == 404

    def test_el_id_numerico_sin_firma_no_sirve(self, ana, bd):
        cancion = cancion_en_estado(bd, "lista")
        assert ana.get(f"/estado_conversion/{cancion['id_cancion']}").estado == 404

    def test_sin_sesion_va_al_login(self, cliente, bd):
        assert cliente.get("/estado_conversion/1:x").ubicacion == "/login"
        assert cliente.get("/estado_conversion_json/1:x").ubicacion == "/login"

    def test_la_pantalla_no_muestra_html_del_titulo_sin_escapar(self, ana, bd):
        usuario = bd.filas("usuarios")[0]["id_usuario"]
        fila = ModelListaCanciones().insertarCancion(usuario, "<b>negrita</b>", "<i>x</i>", "", "",
                                                     archivos.guardar_audio(usuario, MP3_FALSO), "2026-11-27T16:00:00+00:00")
        html = ana.get(f"/estado_conversion/{fila['token']}").html
        assert "<b>negrita</b>" not in html and "&lt;b&gt;negrita&lt;/b&gt;" in html

    def test_fallo_de_la_base_en_el_json_responde_con_codigo_e206(self, ana, bd):
        cancion = cancion_en_estado(bd, "pendiente")
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.get(f"/estado_conversion_json/{cancion['token']}")
        assert respuesta.estado == 500
        assert respuesta.json == {"ok": False, "codigo": "E206",
                                  "mensaje": "No pudimos completar la operación. Código: E206. Inténtalo de nuevo."}

    def test_fallo_de_la_base_en_la_pantalla_muestra_el_codigo_e206(self, ana, bd):
        cancion = cancion_en_estado(bd, "pendiente")
        bd.tablas_con_fallo.add("lista_canciones")
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        assert pagina.estado == 500 and "Código: E206" in pagina.html


# =========================================================================== RF18
class TestRF18Error:
    def test_muestra_el_aviso_rojo_el_motivo_y_los_botones(self, ana, bd):
        cancion = cancion_en_estado(bd, "error", mensaje_error=MSG_SIN_NOTAS)
        html = ana.get(f"/estado_conversion/{cancion['token']}").html
        assert re.search(r'<div class="aviso aviso-error" role="alert">\s*<strong>No se pudo procesar la canción</strong>', html)
        assert '<span id="motivo-error" class="aviso-detalle">No encontramos notas en el audio</span>' in html
        assert 'href="/subir_cancion">Subir otro archivo</a>' in html
        assert 'href="/repertorio">Volver al repertorio</a>' in html
        assert re.search(r'<div id="panel-avance" hidden>', html)                # la barra ya no se muestra
        assert not re.search(r'<div id="panel-error" hidden>', html)

    def test_el_json_incluye_el_motivo(self, ana, bd):
        cancion = cancion_en_estado(bd, "error", mensaje_error="No pudimos leer el archivo de audio")
        datos = ana.get(f"/estado_conversion_json/{cancion['token']}").json
        assert datos["estado"] == "error" and datos["mensaje_error"] == "No pudimos leer el archivo de audio"
        assert datos["etapa"] == "No se pudo procesar la canción"

    def test_el_motivo_se_escapa(self, ana, bd):
        cancion = cancion_en_estado(bd, "error", mensaje_error="<script>alert(1)</script>")
        html = ana.get(f"/estado_conversion/{cancion['token']}").html
        assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html

    def test_se_conservan_el_mp3_y_la_fila(self, ana, bd, almacen_dir):
        cancion = cancion_en_estado(bd, "error", mensaje_error=MSG_SIN_NOTAS)
        ana.get(f"/estado_conversion/{cancion['token']}")
        ana.get(f"/estado_conversion_json/{cancion['token']}")
        assert (almacen_dir / cancion["archivo_mp3"]).is_file()
        assert len(canciones(bd)) == 1

    def test_borra_el_midi_y_el_json_incompletos_y_deja_en_blanco_las_rutas(self, ana, bd, almacen_dir):
        usuario = bd.filas("usuarios")[0]["id_usuario"]
        midi, json = f"midi/{usuario}/1.mid", f"partituras/{usuario}/1.json"
        (almacen_dir / "midi" / str(usuario)).mkdir(parents=True)
        (almacen_dir / "partituras" / str(usuario)).mkdir(parents=True)
        (almacen_dir / midi).write_bytes(b"MThd")
        (almacen_dir / json).write_text("{}")
        cancion = cancion_en_estado(bd, "error", mensaje_error="Ocurrió un problema al convertir la canción",
                                    archivo_midi=midi, archivo_partitura=json)
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        assert pagina.estado == 200 and "No se pudo procesar la canción" in pagina.html
        assert not (almacen_dir / midi).exists() and not (almacen_dir / json).exists()
        fila = canciones(bd)[0]
        assert fila["archivo_midi"] is None and fila["archivo_partitura"] is None
        assert (almacen_dir / fila["archivo_mp3"]).is_file()

    def test_si_no_se_puede_borrar_un_archivo_se_registra_y_se_muestra_el_aviso(self, ana, bd, almacen_dir,
                                                                                   monkeypatch, caplog):
        """RF18, flujo alternativo 1."""
        usuario = bd.filas("usuarios")[0]["id_usuario"]
        midi = f"midi/{usuario}/1.mid"
        (almacen_dir / "midi" / str(usuario)).mkdir(parents=True)
        (almacen_dir / midi).write_bytes(b"MThd")
        cancion = cancion_en_estado(bd, "error", mensaje_error=MSG_SIN_NOTAS, archivo_midi=midi)
        from pathlib import Path
        original = Path.unlink

        def bloqueado(self, *args, **kwargs):
            if self.suffix == ".mid":
                raise PermissionError("archivo en uso")
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", bloqueado)
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        assert pagina.estado == 200 and "No se pudo procesar la canción" in pagina.html
        assert "No se pudo borrar un archivo de almacen/" in caplog.text
        assert "archivo en uso" in caplog.text

    def test_si_falla_la_base_al_limpiar_se_registra_e207_y_el_aviso_se_muestra_igual(self, ana, bd, almacen_dir,
                                                                                         monkeypatch, caplog):
        usuario = bd.filas("usuarios")[0]["id_usuario"]
        midi = f"midi/{usuario}/1.mid"
        (almacen_dir / "midi" / str(usuario)).mkdir(parents=True)
        (almacen_dir / midi).write_bytes(b"MThd")
        cancion = cancion_en_estado(bd, "error", mensaje_error=MSG_SIN_NOTAS, archivo_midi=midi)
        original = ModelListaCanciones.actualizarEstado

        def falla(self, *args, **kwargs):
            raise ConnectionError("sin red")

        monkeypatch.setattr(ModelListaCanciones, "actualizarEstado", falla)
        pagina = ana.get(f"/estado_conversion/{cancion['token']}")
        monkeypatch.setattr(ModelListaCanciones, "actualizarEstado", original)
        assert pagina.estado == 200 and "No se pudo procesar la canción" in pagina.html
        assert "E207" in caplog.text


# =========================================================================== de punta a punta
class TestPuntaAPunta:
    def test_subir_un_mp3_real_termina_con_la_partitura_lista(self, ana, bd, almacen_dir, mp3_escala, sincrona):
        respuesta = subir(ana, titulo="Escala de Do", artista="Prueba", contenido=mp3_escala)
        assert respuesta.estado == 303
        pagina = ana.get(respuesta.ubicacion)
        assert "La partitura está lista" in pagina.html and "Ver partitura" in pagina.html
        fila = canciones(bd)[0]
        assert fila["estado_conversion"] == "lista"
        for ruta in (fila["archivo_mp3"], fila["archivo_midi"], fila["archivo_partitura"]):
            assert (almacen_dir / ruta).is_file()
        assert fila["archivo_midi"] == f"midi/{fila['id_usuario']}/{fila['id_cancion']}.mid"
        assert fila["archivo_partitura"] == f"partituras/{fila['id_usuario']}/{fila['id_cancion']}.json"

    def test_un_audio_en_silencio_termina_en_error_con_su_motivo(self, ana, bd, almacen_dir, mp3_silencio, sincrona):
        respuesta = subir(ana, contenido=mp3_silencio)
        pagina = ana.get(respuesta.ubicacion)
        assert "No se pudo procesar la canción" in pagina.html
        assert "No encontramos notas en el audio" in pagina.html
        fila = canciones(bd)[0]
        assert fila["estado_conversion"] == "error" and fila["archivo_midi"] is None
        assert (almacen_dir / fila["archivo_mp3"]).is_file()

    def test_la_conversion_en_segundo_plano_avanza_hasta_lista(self, ana, bd, mp3_escala, monkeypatch):
        """RF17: la página consulta el JSON mientras el hilo trabaja."""
        monkeypatch.setattr(conversion, "SINCRONA", False)
        respuesta = subir(ana, contenido=mp3_escala)
        token = respuesta.ubicacion.rsplit("/", 1)[1]
        estados = set()
        limite = time.time() + 60
        while time.time() < limite:
            datos = ana.get(f"/estado_conversion_json/{token}").json
            estados.add(datos["estado"])
            if datos["estado"] in ("lista", "error"):
                break
            time.sleep(0.05)
        conversion.esperar(timeout=30)
        assert datos["estado"] == "lista" and datos["porcentaje"] == 100
        assert estados <= {"pendiente", "convirtiendo_midi", "generando_partitura", "lista"}

    def test_el_usuario_puede_salir_y_la_conversion_continua(self, ana, bd, mp3_escala, monkeypatch):
        """RF17.5: la conversión no depende de que la pantalla siga abierta."""
        monkeypatch.setattr(conversion, "SINCRONA", False)
        subir(ana, contenido=mp3_escala)
        ana.get("/index")                                    # el usuario se fue a otra pantalla
        conversion.esperar(timeout=60)
        assert canciones(bd)[0]["estado_conversion"] == "lista"

    def test_la_conversion_corre_aunque_el_usuario_cierre_sesion(self, ana, bd, mp3_escala, monkeypatch):
        monkeypatch.setattr(conversion, "SINCRONA", False)
        subir(ana, contenido=mp3_escala)
        ana.post("/cerrar_sesion")
        conversion.esperar(timeout=60)
        assert canciones(bd)[0]["estado_conversion"] == "lista"
