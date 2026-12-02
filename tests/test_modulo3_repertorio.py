"""Módulo 3: repertorio (RF19 a RF26). Flujos principales y alternativos."""
import re
from pathlib import Path

import pytest

from conftest import Navegador, aviso, error_de
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_secciones import ModelSecciones
from mvc.services import archivos, catalogos

MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100


@pytest.fixture
def ana(cliente):
    return cliente.entrar()


@pytest.fixture
def luis(cliente):
    """Segundo usuario, con su propio navegador."""
    return Navegador(cliente.app).entrar("Luis Pérez", "luis@correo.com")


def id_de(bd, correo):
    return next(u["id_usuario"] for u in bd.filas("usuarios") if u["correo"] == correo)


def crear(bd, correo="ana@correo.com", titulo="Wonderwall", artista="Oasis", genero="Rock", tono="Em",
          estado="lista", **campos):
    """Canción directamente en la base falsa, con su MP3 guardado."""
    id_usuario = id_de(bd, correo)
    modelo = ModelListaCanciones()
    fila = modelo.insertarCancion(id_usuario, titulo, artista, genero, tono, archivos.guardar_audio(id_usuario, MP3),
                                  "2026-11-27T16:00:00+00:00")
    modelo.actualizarEstado(fila["id_cancion"], estado, campos.pop("mensaje_error", None), **campos)
    return modelo.buscarCancion(fila["id_cancion"], id_usuario)


def titulos(html):
    """Títulos de las tarjetas, en el orden en que aparecen."""
    import html as _html
    return [_html.unescape(t) for t in re.findall(r'<strong class="cancion-titulo">(.*?)</strong>', html)]


def opciones(html, nombre):
    """(valor, texto, seleccionada) de cada <option> de un <select>."""
    import html as _html
    bloque = re.search(rf'<select id="{nombre}".*?</select>', html, re.S).group(0)
    return [(_html.unescape(v), _html.unescape(t), bool(s)) for v, s, t in
            re.findall(r'<option value="([^"]*)"( selected)?>(.*?)</option>', bloque)
            ] if False else [(_html.unescape(v), _html.unescape(t), bool(s.strip())) for v, s, t in
                             re.findall(r'<option value="([^"]*)"([^>]*)>(.*?)</option>', bloque)]


def consulta(ana, ruta="/buscar_cancion", **parametros):
    from urllib.parse import urlencode
    return ana.get(f"{ruta}?{urlencode(parametros)}")


# =========================================================================== RF19
class TestRF19Lista:
    def test_muestra_titulo_boton_y_contador(self, ana, bd):
        crear(bd, titulo="Uno")
        crear(bd, titulo="Dos")
        pagina = ana.get("/repertorio")
        assert pagina.estado == 200
        assert "<h1>Mi repertorio</h1>" in pagina.html
        assert re.search(r'<a class="boton boton-bloque" href="/subir_cancion">.*?Subir canción</a>', pagina.html, re.S)
        assert re.search(r'<p class="contador" id="contador-canciones" role="status">2 canciones</p>', pagina.html)

    @pytest.mark.parametrize("cantidad,texto", [(0, "0 canciones"), (1, "1 canción"), (2, "2 canciones"),
                                                (12, "12 canciones")])
    def test_el_contador_usa_singular_y_plural(self, ana, bd, cantidad, texto):
        for n in range(cantidad):
            crear(bd, titulo=f"Canción {n}")
        assert f'role="status">{texto}</p>' in ana.get("/repertorio").html

    def test_ordena_por_titulo_sin_distinguir_mayusculas(self, ana, bd):
        for titulo in ["banana", "Apple", "cherry", "apple pie", "Banana split", "AARÓN"]:
            crear(bd, titulo=titulo)
        assert titulos(ana.get("/repertorio").html) == ["AARÓN", "Apple", "apple pie", "banana", "Banana split", "cherry"]

    def test_solo_muestra_las_canciones_del_usuario(self, ana, luis, bd):
        crear(bd, titulo="De Ana")
        crear(bd, correo="luis@correo.com", titulo="De Luis")
        assert titulos(ana.get("/repertorio").html) == ["De Ana"]
        assert titulos(luis.get("/repertorio").html) == ["De Luis"]

    def test_cada_tarjeta_lleva_titulo_artista_etiquetas_y_duracion(self, ana, bd):
        cancion = crear(bd, titulo="Hey Jude", artista="The Beatles", genero="Rock", tono="F", duracion_segundos=225)
        html = ana.get("/repertorio").html
        assert f'<a class="tarjeta tarjeta-cancion" href="/ver_cancion/{cancion["token"]}">' in html
        assert '<strong class="cancion-titulo">Hey Jude</strong>' in html
        assert '<span class="cancion-artista">The Beatles</span>' in html
        assert '<span class="etiqueta etiqueta-neutra">Rock</span>' in html
        assert '<span class="etiqueta etiqueta-neutra">F</span>' in html
        assert '<span class="cancion-duracion">3:45</span>' in html

    def test_sin_genero_tono_ni_duracion_no_se_muestran_esas_etiquetas(self, ana, bd):
        crear(bd, genero="", tono="", estado="pendiente")
        html = ana.get("/repertorio").html
        assert "etiqueta-neutra" not in html and "cancion-duracion" not in html

    @pytest.mark.parametrize("estado,texto,clase", [
        ("lista", "Lista", "ok"), ("pendiente", "Convirtiendo...", "espera"),
        ("convirtiendo_midi", "Convirtiendo...", "espera"), ("generando_partitura", "Convirtiendo...", "espera"),
        ("error", "Error", "error")])
    def test_etiqueta_de_estado(self, ana, bd, estado, texto, clase):
        crear(bd, estado=estado, mensaje_error="x" if estado == "error" else None)
        assert f'<span class="etiqueta etiqueta-{clase}">{texto}</span>' in ana.get("/repertorio").html

    def test_sin_canciones_invita_a_subir_la_primera(self, ana):
        html = ana.get("/repertorio").html
        assert "Aún no tienes canciones. Sube tu primera canción" in html
        assert re.search(r'<a class="boton" href="/subir_cancion">Subir canción</a>', html)
        assert "cancion-titulo" not in html and "Sin resultados" not in html

    def test_datos_con_html_se_escapan(self, ana, bd):
        crear(bd, titulo='<img src=x onerror=alert(1)>', artista="<script>x</script>")
        html = ana.get("/repertorio").html
        assert "<img src=x" not in html and "<script>x</script>" not in html
        assert "&lt;img src=x onerror=alert(1)&gt;" in html

    def test_requiere_sesion(self, cliente):
        assert cliente.get("/repertorio").ubicacion == "/login"
        assert cliente.get("/buscar_cancion?q=a").ubicacion == "/login"
        assert cliente.get("/filtrar_artista?artista=a").ubicacion == "/login"
        assert cliente.get("/filtrar_genero?genero=Rock").ubicacion == "/login"
        assert cliente.get("/filtrar_tono?tono=C").ubicacion == "/login"

    def test_fallo_de_la_base_muestra_el_codigo_e301(self, ana, bd, caplog):
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.get("/repertorio")
        assert respuesta.estado == 500
        assert "No pudimos completar la operación. Código: E301. Inténtalo de nuevo." in respuesta.html
        assert "E301" in caplog.text

    def test_trae_el_script_de_busqueda_y_no_usa_scripts_en_linea(self, ana):
        html = ana.get("/repertorio").html
        assert re.search(r'<script src="/static/js/repertorio\.js\?v=\d+" defer>', html)
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)


# =========================================================================== RF20
class TestRF20Busqueda:
    def test_el_campo_de_busqueda_tiene_ayuda_y_limite(self, ana):
        html = ana.get("/repertorio").html
        campo = re.search(r'<input id="q"[^>]*>', html).group(0)
        assert 'type="search"' in campo and 'maxlength="100"' in campo
        assert 'placeholder="Buscar por título o artista"' in campo
        assert '<label for="q" class="solo-lectores">Buscar por título o artista</label>' in html

    def test_busca_en_titulo_y_en_artista_sin_distinguir_mayusculas(self, ana, bd):
        crear(bd, titulo="Wonderwall", artista="Oasis")
        crear(bd, titulo="Champagne Supernova", artista="Oasis")
        crear(bd, titulo="Yesterday", artista="The Beatles")
        crear(bd, titulo="Wonder", artista="Stevie")
        datos = consulta(ana, q="WONDER").json
        assert datos["ok"] is True and datos["total"] == 2 and datos["contador"] == "2 canciones"
        assert titulos(datos["html"]) == ["Wonder", "Wonderwall"]
        assert titulos(consulta(ana, q="oasis").json["html"]) == ["Champagne Supernova", "Wonderwall"]
        assert titulos(consulta(ana, q="beat").json["html"]) == ["Yesterday"]

    def test_una_sola_coincidencia_usa_el_singular(self, ana, bd):
        crear(bd, titulo="Yesterday")
        crear(bd, titulo="Hey Jude")
        assert consulta(ana, q="yes").json["contador"] == "1 canción"

    def test_percent_y_guion_bajo_son_letras_normales(self, ana, bd):
        crear(bd, titulo="100% Real")
        crear(bd, titulo="Real")
        crear(bd, titulo="mi_cancion")
        crear(bd, titulo="mi cancion")
        assert titulos(consulta(ana, q="%").json["html"]) == ["100% Real"]
        assert titulos(consulta(ana, q="_").json["html"]) == ["mi_cancion"]
        assert titulos(consulta(ana, q="mi_c").json["html"]) == ["mi_cancion"]

    def test_comillas_y_sql_en_la_busqueda_no_rompen_nada(self, ana, bd):
        crear(bd, titulo="Normal")
        for texto in ["'", '"', "'; DROP TABLE lista_canciones;--", "\\", "%%", "<script>alert(1)</script>"]:
            datos = consulta(ana, q=texto).json
            assert datos["ok"] is True and datos["total"] == 0
        assert len(bd.filas("lista_canciones")) == 1

    def test_el_texto_buscado_se_escapa_en_el_mensaje_de_sin_resultados(self, ana, bd):
        crear(bd)
        html = consulta(ana, q="<b>x</b>").json["html"]
        assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html

    def test_sin_coincidencias_muestra_sin_resultados_y_el_texto(self, ana, bd):
        crear(bd)
        datos = consulta(ana, q="zzz").json
        assert datos["total"] == 0 and datos["contador"] == "0 canciones"
        assert "<p class=\"vacio-titulo\">Sin resultados</p>" in datos["html"]
        assert "No encontramos canciones con «zzz»" in datos["html"]
        assert "Aún no tienes canciones" not in datos["html"]

    def test_campo_vacio_o_solo_espacios_muestra_todas(self, ana, bd):
        crear(bd, titulo="Uno")
        crear(bd, titulo="Dos")
        assert consulta(ana, q="").json["total"] == 2
        assert consulta(ana, q="     ").json["total"] == 2
        assert consulta(ana).json["total"] == 2

    def test_quita_los_espacios_alrededor_del_texto(self, ana, bd):
        crear(bd, titulo="Hey Jude")
        assert titulos(consulta(ana, q="  jude  ").json["html"]) == ["Hey Jude"]

    def test_un_texto_de_mas_de_100_caracteres_se_recorta(self, ana, bd):
        crear(bd, titulo="a" * 100)
        assert consulta(ana, q="a" * 150).json["total"] == 1
        assert consulta(ana, q="a" * 100 + "b").json["total"] == 1       # solo cuentan los primeros 100

    def test_nunca_muestra_canciones_de_otro_usuario(self, ana, luis, bd):
        crear(bd, correo="luis@correo.com", titulo="Secreta de Luis")
        assert consulta(ana, q="secreta").json["total"] == 0
        assert consulta(ana, q="").json["total"] == 0

    def test_la_respuesta_es_json_sin_cache(self, ana, bd):
        crear(bd)
        respuesta = consulta(ana, q="a")
        assert respuesta.cabecera("Content-Type").startswith("application/json")
        assert respuesta.cabecera("Cache-Control") == "no-store"

    def test_fallo_de_la_base_responde_con_e302(self, ana, bd):
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = consulta(ana, q="a")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E302"


# =========================================================================== RF21, RF22 y RF23
class TestFiltros:
    def preparar(self, bd):
        crear(bd, titulo="Wonderwall", artista="Oasis", genero="Rock", tono="Em")
        crear(bd, titulo="Champagne Supernova", artista="Oasis", genero="Rock", tono="F#")
        crear(bd, titulo="Yesterday", artista="The Beatles", genero="Balada", tono="F")
        crear(bd, titulo="Imagine", artista="John Lennon", genero="Pop", tono="C")
        crear(bd, titulo="Sin datos", artista="Anónimo", genero="", tono="")

    # --- RF21
    def test_el_filtro_de_artista_empieza_en_todos_y_lista_los_artistas_sin_repetir_ordenados(self, ana, bd):
        self.preparar(bd)
        crear(bd, correo="ana@correo.com", titulo="Otra", artista="Oasis")
        crear(bd, titulo="x", artista="abba")
        datos = opciones(ana.get("/repertorio").html, "artista")
        assert datos[0] == ("", "Todos", True)
        assert [t for _, t, _ in datos[1:]] == ["abba", "Anónimo", "John Lennon", "Oasis", "The Beatles"]
        assert sum(1 for _, _, s in datos if s) == 1

    def test_el_filtro_de_artista_no_muestra_artistas_de_otros_usuarios(self, ana, luis, bd):
        crear(bd, titulo="a", artista="Mío")
        crear(bd, correo="luis@correo.com", titulo="b", artista="Ajeno")
        assert [t for _, t, _ in opciones(ana.get("/repertorio").html, "artista")] == ["Todos", "Mío"]

    def test_sin_canciones_el_filtro_de_artista_solo_tiene_todos(self, ana):
        assert opciones(ana.get("/repertorio").html, "artista") == [("", "Todos", True)]

    def test_filtrar_por_artista(self, ana, bd):
        self.preparar(bd)
        datos = consulta(ana, "/filtrar_artista", artista="Oasis").json
        assert datos["total"] == 2 and datos["contador"] == "2 canciones"
        assert titulos(datos["html"]) == ["Champagne Supernova", "Wonderwall"]

    def test_todos_quita_el_filtro_de_artista(self, ana, bd):
        self.preparar(bd)
        assert consulta(ana, "/filtrar_artista", artista="").json["total"] == 5

    def test_el_artista_se_compara_completo_y_con_exactitud(self, ana, bd):
        self.preparar(bd)
        assert consulta(ana, "/filtrar_artista", artista="Oas").json["total"] == 0
        assert consulta(ana, "/filtrar_artista", artista="oasis").json["total"] == 0

    # --- RF22
    def test_el_filtro_de_genero_tiene_todos_y_los_9_generos(self, ana):
        datos = opciones(ana.get("/repertorio").html, "genero")
        assert datos[0] == ("", "Todos", True)
        assert [t for _, t, _ in datos[1:]] == catalogos.GENEROS and len(datos) == 10

    def test_filtrar_por_genero(self, ana, bd):
        self.preparar(bd)
        assert titulos(consulta(ana, "/filtrar_genero", genero="Rock").json["html"]) == \
            ["Champagne Supernova", "Wonderwall"]
        assert titulos(consulta(ana, "/filtrar_genero", genero="Pop").json["html"]) == ["Imagine"]

    def test_un_genero_fuera_del_catalogo_se_ignora(self, ana, bd):
        self.preparar(bd)
        assert consulta(ana, "/filtrar_genero", genero="Cumbia").json["total"] == 5
        assert consulta(ana, "/filtrar_genero", genero="rock").json["total"] == 5       # distingue mayúsculas: no es del catálogo

    # --- RF23
    def test_el_filtro_de_tono_tiene_todos_y_los_24_tonos(self, ana):
        datos = opciones(ana.get("/repertorio").html, "tono")
        assert datos[0] == ("", "Todos", True)
        assert [t for _, t, _ in datos[1:]] == catalogos.TONOS and len(datos) == 25

    def test_filtrar_por_tono(self, ana, bd):
        self.preparar(bd)
        assert titulos(consulta(ana, "/filtrar_tono", tono="F").json["html"]) == ["Yesterday"]      # F no es F#
        assert titulos(consulta(ana, "/filtrar_tono", tono="F#").json["html"]) == ["Champagne Supernova"]

    def test_un_tono_fuera_del_catalogo_se_ignora(self, ana, bd):
        self.preparar(bd)
        assert consulta(ana, "/filtrar_tono", tono="H").json["total"] == 5

    # --- combinación (RF20 a RF23 a la vez)
    def test_busqueda_y_filtros_se_combinan(self, ana, bd):
        self.preparar(bd)
        datos = consulta(ana, "/filtrar_genero", q="wonder", artista="Oasis", genero="Rock", tono="Em").json
        assert titulos(datos["html"]) == ["Wonderwall"]
        assert consulta(ana, "/buscar_cancion", q="super", artista="Oasis", genero="Rock", tono="").json["total"] == 1
        assert consulta(ana, "/filtrar_tono", q="wonder", artista="Oasis", genero="Rock", tono="F#").json["total"] == 0

    def test_si_ninguna_cancion_cumple_todo_se_muestra_sin_resultados(self, ana, bd):
        self.preparar(bd)
        for ruta, params in [("/filtrar_artista", dict(artista="The Beatles", genero="Rock")),
                             ("/filtrar_genero", dict(genero="Rock", tono="C")),
                             ("/filtrar_tono", dict(tono="C", q="wonder"))]:
            datos = consulta(ana, ruta, **params).json
            assert datos["total"] == 0 and "Sin resultados" in datos["html"]

    def test_con_filtros_sin_texto_el_mensaje_no_menciona_un_texto(self, ana, bd):
        self.preparar(bd)
        html = consulta(ana, "/filtrar_genero", genero="Rock", tono="C").json["html"]
        assert "Sin resultados" in html and "No encontramos canciones con" not in html

    def test_los_cuatro_endpoints_aceptan_los_mismos_parametros(self, ana, bd):
        self.preparar(bd)
        params = dict(q="o", artista="Oasis", genero="Rock", tono="Em")
        resultados = [consulta(ana, ruta, **params).json["total"] for ruta in
                      ("/buscar_cancion", "/filtrar_artista", "/filtrar_genero", "/filtrar_tono")]
        assert resultados == [1, 1, 1, 1]

    def test_sin_javascript_la_pantalla_aplica_los_mismos_filtros(self, ana, bd):
        self.preparar(bd)
        pagina = ana.get("/repertorio?q=o&artista=Oasis&genero=Rock&tono=F%23")
        assert titulos(pagina.html) == ["Champagne Supernova"]
        assert 'role="status">1 canción</p>' in pagina.html
        assert 'value="o"' in pagina.html
        assert [v for v, _, s in opciones(pagina.html, "artista") if s] == ["Oasis"]
        assert [v for v, _, s in opciones(pagina.html, "genero") if s] == ["Rock"]
        assert [v for v, _, s in opciones(pagina.html, "tono") if s] == ["F#"]
        assert "<noscript><button" in pagina.html

    def test_sin_resultados_en_la_pantalla_completa(self, ana, bd):
        self.preparar(bd)
        pagina = ana.get("/repertorio?q=nada")
        assert "Sin resultados" in pagina.html and "No encontramos canciones con «nada»" in pagina.html

    def test_los_selectores_publican_a_que_ruta_llamar(self, ana):
        html = ana.get("/repertorio").html
        for ruta in ("/buscar_cancion", "/filtrar_artista", "/filtrar_genero", "/filtrar_tono"):
            assert f'data-url="{ruta}"' in html


# =========================================================================== RF24
class TestRF24Ver:
    def test_muestra_todos_los_datos(self, ana, bd):
        cancion = crear(bd, titulo="Hey Jude", artista="The Beatles", genero="Rock", tono="F",
                        duracion_segundos=225, tempo_bpm=96)
        pagina = ana.get(f"/ver_cancion/{cancion['token']}")
        assert pagina.estado == 200
        html = pagina.html
        assert "<h1>Hey Jude</h1>" in html
        for etiqueta, valor in [("Artista", "The Beatles"), ("Género", "Rock"), ("Tono", "F"), ("Duración", "3:45"),
                                ("Tempo", "96 BPM"), ("Subida el", "27/11/2026")]:
            assert re.search(rf"<dt>{etiqueta}</dt>\s*<dd>{re.escape(valor)}</dd>", html), etiqueta
        assert re.search(r'<dt>Estado</dt>\s*<dd><span class="etiqueta etiqueta-ok">Lista</span></dd>', html)

    def test_la_fecha_se_muestra_en_la_zona_horaria_de_mexico(self, ana, bd):
        cancion = crear(bd)
        ModelListaCanciones().supabase.table("lista_canciones").update(
            {"fecha_subida": "2026-11-28T03:30:00+00:00"}).eq("id_cancion", cancion["id_cancion"]).execute()
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        assert "<dd>27/11/2026</dd>" in html            # 03:30 UTC es 21:30 del día 27 en la Ciudad de México

    def test_sin_genero_tono_duracion_ni_tempo(self, ana, bd):
        cancion = crear(bd, genero="", tono="", estado="pendiente")
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        assert re.search(r"<dt>Género</dt>\s*<dd>Sin especificar</dd>", html)
        assert re.search(r"<dt>Tono</dt>\s*<dd>Sin especificar</dd>", html)
        assert re.search(r"<dt>Duración</dt>\s*<dd>—</dd>", html)
        assert re.search(r"<dt>Tempo</dt>\s*<dd>—</dd>", html)

    def test_lista_tiene_los_cuatro_botones(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        token = cancion["token"]
        assert f'<a class="boton" href="/visor/{token}">Abrir partitura</a>' in html
        assert re.search(rf'href="/editar_cancion/{token}">.*?Editar</a>', html, re.S)
        assert re.search(rf'href="/borrar_cancion/{token}">.*?Eliminar</a>', html, re.S)
        assert '<a class="boton boton-secundario" href="/repertorio">Volver al repertorio</a>' in html
        assert "La partitura aún no está lista" not in html and "No se pudo procesar" not in html

    @pytest.mark.parametrize("estado", ["pendiente", "convirtiendo_midi", "generando_partitura"])
    def test_en_proceso_el_boton_abrir_partitura_esta_deshabilitado(self, ana, bd, estado):
        cancion = crear(bd, estado=estado)
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        assert re.search(r'<button type="button" class="boton" disabled aria-disabled="true">'
                         r'La partitura aún no está lista</button>', html)
        assert "Abrir partitura" not in html
        assert f'href="/estado_conversion/{cancion["token"]}"' in html           # y se puede ver el avance

    def test_con_error_muestra_el_aviso_el_motivo_y_subir_otro_archivo(self, ana, bd):
        cancion = crear(bd, estado="error", mensaje_error="No encontramos notas en el audio")
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        assert re.search(r'<div class="aviso aviso-error" role="alert">\s*<strong>No se pudo procesar la canción</strong>',
                         html)
        assert '<span class="aviso-detalle">No encontramos notas en el audio</span>' in html
        assert '<a class="boton" href="/subir_cancion">Subir otro archivo</a>' in html
        assert "La partitura aún no está lista" in html
        assert re.search(r'<span class="etiqueta etiqueta-error">Error</span>', html)

    def test_cancion_de_otro_usuario_es_no_encontrado(self, ana, luis, bd):
        ajena = crear(bd, correo="luis@correo.com", titulo="Secreta")
        pagina = ana.get(f"/ver_cancion/{ajena['token']}")
        assert pagina.estado == 404 and "No encontrado" in pagina.html and "Secreta" not in pagina.html

    @pytest.mark.parametrize("token", ["1", "999:abc", "x", "1:" + "a" * 64, "0:0", "-5:z", "%00", "1:2:3"])
    def test_ids_inventados_o_alterados_son_no_encontrado(self, ana, bd, token):
        crear(bd)
        assert ana.get(f"/ver_cancion/{token}").estado == 404

    def test_el_id_de_otra_cancion_no_sirve_con_la_firma_de_la_mia(self, ana, bd):
        mia = crear(bd, titulo="Mía")
        otra = crear(bd, titulo="Otra")
        firma = mia["token"].split(":")[1]
        assert ana.get(f"/ver_cancion/{otra['id_cancion']}:{firma}").estado == 404

    def test_los_datos_se_escapan(self, ana, bd):
        cancion = crear(bd, titulo="<script>alert(1)</script>", estado="error", mensaje_error="<b>x</b>")
        html = ana.get(f"/ver_cancion/{cancion['token']}").html
        assert "<script>alert(1)</script>" not in html and "<b>x</b>" not in html

    def test_fallo_de_la_base_responde_con_e306(self, ana, bd):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("lista_canciones")
        assert "Código: E306" in ana.get(f"/ver_cancion/{cancion['token']}").html

    def test_tocar_una_tarjeta_lleva_a_la_misma_pantalla(self, ana, bd):
        cancion = crear(bd, titulo="Yesterday")
        enlace = re.search(r'href="(/ver_cancion/[^"]+)"', ana.get("/repertorio").html).group(1)
        assert enlace == f"/ver_cancion/{cancion['token']}"
        assert "<h1>Yesterday</h1>" in ana.get(enlace).html


# =========================================================================== RF25
class TestRF25Editar:
    def test_el_formulario_aparece_lleno_con_los_datos_actuales(self, ana, bd):
        cancion = crear(bd, titulo="Hey Jude", artista="The Beatles", genero="Rock", tono="F")
        html = ana.get(f"/editar_cancion/{cancion['token']}").html
        assert "<h1>Editar canción</h1>" in html
        assert 'value="Hey Jude"' in html and 'value="The Beatles"' in html
        assert '<option value="Rock" selected>' in html and '<option value="F" selected>' in html
        assert "Para cambiar el audio, sube la canción de nuevo" in html
        assert ">Guardar cambios</button>" in html
        assert f'<a class="boton boton-secundario" href="/ver_cancion/{cancion["token"]}">Cancelar</a>' in html

    def test_guardar_actualiza_la_fila_y_vuelve_a_ver_cancion(self, ana, bd):
        cancion = crear(bd, titulo="Hey Jude", artista="The Beatles", genero="Rock", tono="F")
        respuesta = ana.post(f"/editar_cancion/{cancion['token']}",
                             {"titulo": "  Let It Be ", "artista": "Beatles", "genero": "Pop", "tono": "C"})
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/ver_cancion/{cancion['token']}"
        fila = bd.filas("lista_canciones")[0]
        assert (fila["titulo"], fila["artista"], fila["genero"], fila["tono"]) == ("Let It Be", "Beatles", "Pop", "C")
        assert aviso(ana.get(respuesta.ubicacion).html) == "Canción actualizada correctamente"

    def test_se_pueden_vaciar_el_genero_y_el_tono(self, ana, bd):
        cancion = crear(bd)
        ana.post(f"/editar_cancion/{cancion['token']}", {"titulo": "A", "artista": "B", "genero": "", "tono": ""})
        fila = bd.filas("lista_canciones")[0]
        assert fila["genero"] is None and fila["tono"] is None

    def test_no_cambia_el_audio_ni_el_estado_ni_el_propietario(self, ana, luis, bd):
        cancion = crear(bd, duracion_segundos=100)
        antes = dict(bd.filas("lista_canciones")[0])
        ana.post(f"/editar_cancion/{cancion['token']}",
                 {"titulo": "Nuevo", "artista": "Nuevo", "genero": "", "tono": "", "id_usuario": "99",
                  "archivo_mp3": "audio/otro.mp3", "estado_conversion": "error", "duracion_segundos": "1",
                  "id_cancion": "7"})
        despues = bd.filas("lista_canciones")[0]
        for campo in ("id_usuario", "archivo_mp3", "estado_conversion", "duracion_segundos", "id_cancion",
                      "archivo_midi", "archivo_partitura", "fecha_subida"):
            assert despues[campo] == antes[campo], campo

    @pytest.mark.parametrize("campos,campo,mensaje", [
        ({"titulo": ""}, "titulo", "El título es obligatorio"),
        ({"titulo": "   "}, "titulo", "El título es obligatorio"),
        ({"titulo": "x" * 101}, "titulo", "El título no puede tener más de 100 caracteres"),
        ({"artista": ""}, "artista", "El artista es obligatorio"),
        ({"artista": "y" * 101}, "artista", "El artista no puede tener más de 100 caracteres"),
        ({"genero": "Cumbia"}, "genero", "Selecciona una opción de la lista"),
        ({"tono": "Z"}, "tono", "Selecciona una opción de la lista"),
    ])
    def test_errores_de_validacion_no_modifican_la_fila_y_conservan_lo_escrito(self, ana, bd, campos, campo, mensaje):
        cancion = crear(bd, titulo="Original", artista="Artista", genero="Rock", tono="C")
        antes = dict(bd.filas("lista_canciones")[0])
        datos = {"titulo": "Escrito", "artista": "Otro artista", "genero": "Pop", "tono": "D"}
        datos.update(campos)
        respuesta = ana.post(f"/editar_cancion/{cancion['token']}", datos)
        assert respuesta.estado == 200
        assert error_de(respuesta.html, campo) == mensaje
        assert bd.filas("lista_canciones")[0] == antes
        if campo != "titulo":
            assert 'value="Escrito"' in respuesta.html          # lo que el usuario escribió se conserva

    def test_cancion_de_otro_usuario_no_se_puede_ver_ni_modificar(self, ana, luis, bd):
        ajena = crear(bd, correo="luis@correo.com", titulo="Original")
        assert ana.get(f"/editar_cancion/{ajena['token']}").estado == 404
        respuesta = ana.post(f"/editar_cancion/{ajena['token']}", {"titulo": "Hackeada", "artista": "x"})
        assert respuesta.estado == 404
        assert bd.filas("lista_canciones")[0]["titulo"] == "Original"

    def test_sin_token_csrf_se_rechaza(self, ana, bd):
        cancion = crear(bd, titulo="Original")
        respuesta = ana.post(f"/editar_cancion/{cancion['token']}", {"titulo": "X", "artista": "Y"}, csrf=False)
        assert respuesta.estado == 400 and bd.filas("lista_canciones")[0]["titulo"] == "Original"

    def test_fallo_de_la_base_responde_con_e307(self, ana, bd):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("lista_canciones")
        assert "Código: E307" in ana.post(f"/editar_cancion/{cancion['token']}", {"titulo": "A", "artista": "B"}).html

    def test_el_formulario_valida_en_el_navegador_los_campos_obligatorios(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/editar_cancion/{cancion['token']}").html
        assert "data-validar" in html and 'data-msg="El título es obligatorio"' in html
        assert 'data-msg="El artista es obligatorio"' in html


# =========================================================================== RF26
class TestRF26Eliminar:
    def archivos_de(self, almacen_dir):
        return sorted(str(p.relative_to(almacen_dir)) for p in almacen_dir.rglob("*") if p.is_file())

    def con_todos_los_archivos(self, bd, almacen_dir, **datos):
        cancion = crear(bd, **datos)
        usuario = cancion["id_usuario"]
        midi = archivos.ruta_relativa_midi(usuario, cancion["id_cancion"])
        json = archivos.ruta_relativa_partitura(usuario, cancion["id_cancion"])
        (almacen_dir / "midi" / str(usuario)).mkdir(parents=True, exist_ok=True)
        (almacen_dir / "partituras" / str(usuario)).mkdir(parents=True, exist_ok=True)
        (almacen_dir / midi).write_bytes(b"MThd")
        (almacen_dir / json).write_text("{}")
        ModelListaCanciones().actualizarEstado(cancion["id_cancion"], "lista", archivo_midi=midi, archivo_partitura=json)
        return ModelListaCanciones().buscarCancion(cancion["id_cancion"], usuario)

    def test_la_confirmacion_muestra_la_cancion_el_aviso_y_los_botones(self, ana, bd):
        cancion = crear(bd, titulo="Hey Jude", artista="The Beatles")
        pagina = ana.get(f"/borrar_cancion/{cancion['token']}")
        assert pagina.estado == 200
        html = pagina.html
        assert "<h1>Eliminar canción</h1>" in html
        assert "<strong>Hey Jude</strong>" in html and "The Beatles" in html
        assert "Se eliminarán la canción, sus secciones y sus archivos. Esta acción no se puede deshacer" in html
        assert '<button type="submit" class="boton boton-peligro">Eliminar</button>' in html
        assert f'<a class="boton boton-secundario" href="/ver_cancion/{cancion["token"]}">Cancelar</a>' in html
        assert 'method="post"' in html and 'name="csrf"' in html

    def test_ver_la_confirmacion_no_borra_nada(self, ana, bd, almacen_dir):
        cancion = self.con_todos_los_archivos(bd, almacen_dir)
        ana.get(f"/borrar_cancion/{cancion['token']}")
        assert len(bd.filas("lista_canciones")) == 1 and len(self.archivos_de(almacen_dir)) == 3

    def test_eliminar_borra_la_fila_las_secciones_y_los_tres_archivos(self, ana, bd, almacen_dir):
        cancion = self.con_todos_los_archivos(bd, almacen_dir)
        otra = crear(bd, titulo="Otra")
        ModelSecciones().insertarSeccion(cancion["id_cancion"], "coro", 1, 4)
        ModelSecciones().insertarSeccion(cancion["id_cancion"], "verso", 5, 8)
        ModelSecciones().insertarSeccion(otra["id_cancion"], "coro", 1, 2)
        respuesta = ana.post(f"/borrar_cancion/{cancion['token']}")
        assert respuesta.estado == 303 and respuesta.ubicacion == "/repertorio"
        assert [f["titulo"] for f in bd.filas("lista_canciones")] == ["Otra"]
        assert [(s["id_cancion"], s["tipo"]) for s in bd.filas("secciones")] == [(otra["id_cancion"], "coro")]
        assert self.archivos_de(almacen_dir) == [otra["archivo_mp3"]]            # solo queda el MP3 de la otra canción

    def test_despues_de_eliminar_se_muestra_el_aviso_y_la_cancion_ya_no_esta_en_la_lista(self, ana, bd):
        cancion = crear(bd, titulo="Se va")
        crear(bd, titulo="Se queda")
        respuesta = ana.post(f"/borrar_cancion/{cancion['token']}")
        pagina = ana.get(respuesta.ubicacion)
        assert aviso(pagina.html) == "Canción eliminada correctamente"
        assert titulos(pagina.html) == ["Se queda"] and 'role="status">1 canción</p>' in pagina.html
        assert ana.get(f"/ver_cancion/{cancion['token']}").estado == 404

    def test_eliminar_una_cancion_con_error_o_a_medias_tambien_limpia_sus_archivos(self, ana, bd, almacen_dir):
        cancion = crear(bd, estado="convirtiendo_midi")
        usuario = cancion["id_usuario"]
        (almacen_dir / "midi" / str(usuario)).mkdir(parents=True)
        (almacen_dir / archivos.ruta_relativa_midi(usuario, cancion["id_cancion"])).write_bytes(b"MThd")  # la fila aún no lo registra
        ana.post(f"/borrar_cancion/{cancion['token']}")
        assert self.archivos_de(almacen_dir) == []

    def test_cancion_de_otro_usuario_no_se_elimina(self, ana, luis, bd, almacen_dir):
        ajena = crear(bd, correo="luis@correo.com", titulo="De Luis")
        assert ana.get(f"/borrar_cancion/{ajena['token']}").estado == 404
        assert ana.post(f"/borrar_cancion/{ajena['token']}").estado == 404
        assert len(bd.filas("lista_canciones")) == 1 and (almacen_dir / ajena["archivo_mp3"]).is_file()

    def test_id_inexistente_o_alterado_no_elimina_nada(self, ana, bd, almacen_dir):
        cancion = crear(bd)
        for token in ("999", "999:abc", cancion["token"][:-1] + "0", ""):
            assert ana.post(f"/borrar_cancion/{token}").estado == 404
        assert len(bd.filas("lista_canciones")) == 1

    def test_sin_token_csrf_no_elimina(self, ana, bd, almacen_dir):
        cancion = crear(bd)
        assert ana.post(f"/borrar_cancion/{cancion['token']}", csrf=False).estado == 400
        assert ana.post(f"/borrar_cancion/{cancion['token']}", csrf="falso").estado == 400
        assert len(bd.filas("lista_canciones")) == 1 and (almacen_dir / cancion["archivo_mp3"]).is_file()

    def test_si_un_archivo_no_se_puede_borrar_se_registra_y_el_usuario_no_lo_ve(self, ana, bd, almacen_dir,
                                                                                 monkeypatch, caplog):
        cancion = self.con_todos_los_archivos(bd, almacen_dir)
        original = Path.unlink

        def bloqueado(self, *args, **kwargs):
            if self.suffix == ".mid":
                raise PermissionError("archivo en uso")
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", bloqueado)
        respuesta = ana.post(f"/borrar_cancion/{cancion['token']}")
        assert respuesta.estado == 303 and respuesta.ubicacion == "/repertorio"      # sigue como si nada
        assert aviso(ana.get("/repertorio").html) == "Canción eliminada correctamente"
        assert bd.filas("lista_canciones") == []
        assert "No se pudo borrar un archivo de almacen/" in caplog.text and "archivo en uso" in caplog.text

    def test_si_falla_la_base_no_se_borra_ningun_archivo(self, ana, bd, almacen_dir):
        cancion = self.con_todos_los_archivos(bd, almacen_dir)
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.post(f"/borrar_cancion/{cancion['token']}")
        assert respuesta.estado == 500 and "Código: E308" in respuesta.html
        bd.tablas_con_fallo.clear()
        assert len(self.archivos_de(almacen_dir)) == 3 and len(bd.filas("lista_canciones")) == 1

    def test_la_eliminacion_de_una_cancion_no_toca_las_de_otro_usuario(self, ana, luis, bd, almacen_dir):
        mia = crear(bd, titulo="Mía")
        ajena = crear(bd, correo="luis@correo.com", titulo="De Luis")
        ana.post(f"/borrar_cancion/{mia['token']}")
        assert [f["titulo"] for f in bd.filas("lista_canciones")] == ["De Luis"]
        assert (almacen_dir / ajena["archivo_mp3"]).is_file()
