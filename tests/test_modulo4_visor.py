"""Módulo 4: visor de partitura y reproducción (RF27 a RF40). Flujos principales y alternativos.

Lo que ocurre en el navegador (RF28 a RF35, RF39 y RF40: reproductor, barra, transposición, dibujo con VexFlow)
no se puede ejecutar con pytest; aquí se comprueba lo que el servidor entrega para que funcione: la pantalla con
sus controles, las rutas protegidas de partitura, audio (con rangos) y MIDI, las tres acciones de secciones y que
visor.js contiene los textos exactos del requerimiento. El comportamiento real en el navegador se revisó con
Chrome (tests/servidor_demo.py).
"""
import json
import re
from pathlib import Path

import pytest

from conftest import Navegador
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_secciones import ModelSecciones
from mvc.services import archivos, partitura

RAIZ = Path(__file__).resolve().parent.parent
AUDIO = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(range(256)) * 20          # 5 130 bytes
MIDI = b"MThd\x00\x00\x00\x06\x00\x01\x00\x01\x01\xe0MTrk\x00\x00\x00\x04\x00\xff\x2f\x00"


@pytest.fixture
def ana(cliente):
    return cliente.entrar()


@pytest.fixture
def luis(cliente):
    """Segundo usuario, con su propio navegador."""
    return Navegador(cliente.app).entrar("Luis Pérez", "luis@correo.com")


def id_de(bd, correo):
    return next(u["id_usuario"] for u in bd.filas("usuarios") if u["correo"] == correo)


def documento(compases: int = 8, clave: str = "sol") -> dict:
    """JSON de partitura con la estructura de RTT04 (compás de 2.4 s: 100 BPM)."""
    return {
        "version": 1, "tempo_bpm": 100, "compas": "4/4", "duracion_segundos": round(compases * 2.4, 1),
        "clave": clave,
        "compases": [
            {"numero": n + 1, "inicio_s": round(n * 2.4, 3), "fin_s": round((n + 1) * 2.4, 3),
             "notas": [{"claves": ["c/4", "e/4", "g/4"], "duracion": "q"}, {"claves": ["b/4"], "duracion": "qr"},
                       {"claves": ["d/4"], "duracion": "h"}]}
            for n in range(compases)
        ],
    }


def crear(bd, correo="ana@correo.com", titulo="Wonderwall", artista="Oasis", estado="lista", compases=8,
          con_midi=True, **campos):
    """Canción en la base falsa con su MP3, su JSON de partitura y su MIDI guardados en almacen/."""
    id_usuario = id_de(bd, correo)
    modelo = ModelListaCanciones()
    fila = modelo.insertarCancion(id_usuario, titulo, artista, "Rock", "Em", archivos.guardar_audio(id_usuario, AUDIO),
                                  "2026-11-27T16:00:00+00:00")
    extra = {}
    if estado == "lista" and compases:
        ruta = archivos.ruta_relativa_partitura(id_usuario, fila["id_cancion"])
        archivos.guardar_json(ruta, documento(compases))
        extra["archivo_partitura"] = ruta
        extra["duracion_segundos"] = round(compases * 2.4, 1)
    if estado == "lista" and con_midi:
        ruta_midi = archivos.ruta_relativa_midi(id_usuario, fila["id_cancion"])
        destino = archivos.ruta_segura(ruta_midi)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(MIDI)
        extra["archivo_midi"] = ruta_midi
    extra.update(campos)
    modelo.actualizarEstado(fila["id_cancion"], estado, extra.pop("mensaje_error", None), **extra)
    return modelo.buscarCancion(fila["id_cancion"], id_usuario)


def seccion(cancion, tipo="coro", inicio=1, fin=4):
    return ModelSecciones().insertarSeccion(cancion["id_cancion"], tipo, inicio, fin)


def crear_seccion(ana, cancion, tipo="coro", inicio="1", fin="4", **kw):
    return ana.post(f"/crear_seccion/{cancion['token']}",
                    {"tipo": tipo, "compas_inicio": inicio, "compas_fin": fin}, ajax=True, **kw)


def filas_de_secciones(bd):
    return [(s["tipo"], s["compas_inicio"], s["compas_fin"]) for s in bd.filas("secciones")]


# =========================================================================== servicios
class TestRangosHttp:
    """archivos.rango_solicitado: cómo se interpreta «Range: bytes=...» (lo usa el reproductor para moverse)."""

    @pytest.mark.parametrize("cabecera,tamano,esperado", [
        (None, 1000, None),
        ("", 1000, None),
        ("bytes=0-99", 1000, (0, 99)),
        ("bytes=100-199", 1000, (100, 199)),
        ("bytes=900-", 1000, (900, 999)),
        ("bytes=0-", 1000, (0, 999)),
        ("bytes=-100", 1000, (900, 999)),
        ("bytes=-5000", 1000, (0, 999)),               # más bytes finales de los que hay: todo el archivo
        ("bytes=990-5000", 1000, (990, 999)),          # el final se recorta al tamaño del archivo
        ("bytes=999-999", 1000, (999, 999)),
        (" bytes=0-9 ", 1000, (0, 9)),
        ("bytes=0-0", 1000, (0, 0)),
    ])
    def test_rangos_validos(self, cabecera, tamano, esperado):
        assert archivos.rango_solicitado(cabecera, tamano) == esperado

    @pytest.mark.parametrize("cabecera", [
        "bytes=0-99,200-299",        # varias partes: se manda el archivo completo
        "bytes=abc-def",
        "items=0-99",
        "bytes=-",
        "bytes=",
        "0-99",
        "bytes=50-10",               # último byte menor que el primero: se ignora
    ])
    def test_rangos_que_se_ignoran(self, cabecera):
        assert archivos.rango_solicitado(cabecera, 1000) is None

    @pytest.mark.parametrize("cabecera", ["bytes=1000-", "bytes=1000-1100", "bytes=5000-", "bytes=-0",
                                          "bytes=99999999999999999999-"])
    def test_rangos_fuera_del_archivo(self, cabecera):
        with pytest.raises(archivos.RangoNoSatisfacible):
            archivos.rango_solicitado(cabecera, 1000)

    def test_archivo_vacio_no_tiene_rangos(self):
        assert archivos.rango_solicitado("bytes=0-", 0) is None

    def test_leer_en_bloques_entrega_exactamente_lo_pedido(self, tmp_path):
        archivo = tmp_path / "a.bin"
        archivo.write_bytes(bytes(range(256)) * 1000)             # 256 000 bytes: varios bloques de 64 KB
        assert b"".join(archivos.leer_en_bloques(archivo, 0, 255999)) == archivo.read_bytes()
        assert b"".join(archivos.leer_en_bloques(archivo, 70000, 70009)) == archivo.read_bytes()[70000:70010]
        assert b"".join(archivos.leer_en_bloques(archivo, 255990, 255999)) == archivo.read_bytes()[255990:]


class TestDocumentoDePartitura:
    """partitura.documento_valido y leer_documento: la estructura de RTT04 que necesita el visor."""

    def test_acepta_el_documento_de_rtt04(self):
        assert partitura.documento_valido(documento())

    def test_acepta_las_extensiones_de_silencios_y_clave(self):
        doc = documento(2, "fa")
        doc["compases"][0]["notas"] = [{"claves": ["b/4"], "duracion": "wr"}]
        assert partitura.documento_valido(doc)

    def test_acepta_la_partitura_sin_compases(self):
        assert partitura.documento_valido({"version": 1, "compases": []})

    @pytest.mark.parametrize("cambio", [
        lambda d: d.pop("compases"),
        lambda d: d.update(compases="no es lista"),
        lambda d: d.update(clave="do"),
        lambda d: d.update(duracion_segundos="largo"),
        lambda d: d["compases"][0].update(numero=0),
        lambda d: d["compases"][0].update(numero="1"),
        lambda d: d["compases"][0].update(numero=True),
        lambda d: d["compases"][0].update(inicio_s=-1),
        lambda d: d["compases"][0].update(fin_s=-5),
        lambda d: d["compases"][0].update(inicio_s=float("nan")),
        lambda d: d["compases"][0].update(notas="no"),
        lambda d: d["compases"][0]["notas"][0].update(claves=[]),
        lambda d: d["compases"][0]["notas"][0].update(claves=["h/4"]),
        lambda d: d["compases"][0]["notas"][0].update(claves=["c/44"]),
        lambda d: d["compases"][0]["notas"][0].update(claves=["c##/4"]),
        lambda d: d["compases"][0]["notas"][0].update(claves="c/4"),
        lambda d: d["compases"][0]["notas"][0].update(duracion="x"),
        lambda d: d["compases"][0]["notas"][0].update(duracion=4),
        lambda d: d["compases"][0]["notas"][0].update(duracion="rr"),
        lambda d: d["compases"].append("no es un compás"),
    ])
    def test_rechaza_estructuras_invalidas(self, cambio):
        doc = documento()
        cambio(doc)
        assert not partitura.documento_valido(doc)

    @pytest.mark.parametrize("valor", [None, [], "texto", 5])
    def test_rechaza_lo_que_no_es_un_diccionario(self, valor):
        assert not partitura.documento_valido(valor)

    def test_leer_documento_distingue_cada_falla(self, almacen_dir):
        with pytest.raises(partitura.ErrorPartitura, match="no tiene archivo"):
            partitura.leer_documento(None)
        with pytest.raises(partitura.ErrorPartitura, match="no existe"):
            partitura.leer_documento("partituras/1/99.json")
        (almacen_dir / "partituras" / "1").mkdir(parents=True)
        (almacen_dir / "partituras" / "1" / "roto.json").write_text("{no es json", encoding="utf-8")
        with pytest.raises(partitura.ErrorPartitura, match="no se puede leer"):
            partitura.leer_documento("partituras/1/roto.json")
        (almacen_dir / "partituras" / "1" / "mal.json").write_text('{"compases": 3}', encoding="utf-8")
        with pytest.raises(partitura.ErrorPartitura, match="estructura"):
            partitura.leer_documento("partituras/1/mal.json")

    def test_leer_documento_no_sale_de_almacen(self):
        with pytest.raises(partitura.ErrorPartitura):
            partitura.leer_documento("../../etc/passwd")


# =========================================================================== acceso
RUTAS_GET = ("/visor/{t}", "/partitura/{t}", "/audio/{t}", "/midi/{t}", "/secciones/{t}")
RUTAS_POST = ("/crear_seccion/{t}", "/borrar_seccion/{t}")


class TestAcceso:
    @pytest.mark.parametrize("ruta", RUTAS_GET)
    def test_sin_sesion_las_rutas_de_consulta_mandan_al_login(self, cliente, ruta):
        assert cliente.get(ruta.format(t="1:abc")).ubicacion == "/login"

    @pytest.mark.parametrize("ruta", RUTAS_POST)
    def test_sin_sesion_las_acciones_mandan_al_login(self, cliente, ruta):
        respuesta = cliente.post(ruta.format(t="1:abc"), {"tipo": "coro"}, csrf=False)
        assert respuesta.estado == 303 and respuesta.ubicacion == "/login"

    @pytest.mark.parametrize("ruta", RUTAS_GET)
    def test_un_token_alterado_o_inventado_da_no_encontrado(self, ana, bd, ruta):
        cancion = crear(bd)
        for falso in ("999", "999:firma-falsa", "x", cancion["token"][:-4] + "0000", "-1:abc"):
            respuesta = ana.get(ruta.format(t=falso))
            assert respuesta.estado == 404, (ruta, falso)

    @pytest.mark.parametrize("ruta", ("/visor/{t}", "/audio/{t}", "/midi/{t}"))
    def test_lo_de_otro_usuario_da_no_encontrado_en_pantalla(self, ana, luis, bd, ruta):
        ajena = crear(bd, correo="luis@correo.com")
        respuesta = ana.get(ruta.format(t=ajena["token"]))
        assert respuesta.estado == 404 and "No encontrado" in respuesta.html

    @pytest.mark.parametrize("ruta", ("/partitura/{t}", "/secciones/{t}"))
    def test_lo_de_otro_usuario_da_no_encontrado_en_json(self, ana, luis, bd, ruta):
        ajena = crear(bd, correo="luis@correo.com")
        respuesta = ana.get(ruta.format(t=ajena["token"]))
        assert respuesta.estado == 404
        assert respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert respuesta.cabecera("Content-Type").startswith("application/json")

    def test_las_rutas_privadas_no_se_guardan_en_cache(self, ana, bd):
        cancion = crear(bd)
        for ruta in RUTAS_GET:
            assert ana.get(ruta.format(t=cancion["token"])).cabecera("Cache-Control") == "no-store", ruta

    def test_las_acciones_solo_aceptan_post(self, ana, bd):
        cancion = crear(bd)
        for ruta in RUTAS_POST:
            respuesta = ana.get(ruta.format(t=cancion["token"]))
            assert respuesta.estado == 405 and "Método no permitido" in respuesta.html


# =========================================================================== RF27
class TestRF27Visor:
    def test_muestra_el_encabezado_la_partitura_y_los_controles(self, ana, bd):
        cancion = crear(bd, titulo="Hotel California", artista="Eagles")
        pagina = ana.get(f"/visor/{cancion['token']}")
        assert pagina.estado == 200
        html = pagina.html
        assert re.search(rf'<a class="[^"]*" href="/ver_cancion/{re.escape(cancion["token"])}" data-volver>‹ Volver</a>', html)
        assert '<h1 class="visor-titulo">Hotel California</h1>' in html
        assert '<p class="visor-artista">Eagles</p>' in html
        assert 'id="partitura"' in html and 'role="region"' in html
        assert "Dibujando la partitura..." in html

    def test_el_contenedor_de_la_partitura_llega_vacio_y_el_dibujo_lo_hace_el_navegador(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/visor/{cancion['token']}").html
        contenedor = re.search(r'<div class="partitura" id="partitura".*?</div>', html, re.S).group(0)
        assert "<svg" not in contenedor
        assert 'data-url-partitura="/partitura/' + cancion["token"] + '"' in html
        assert re.search(r'<script src="/static/js/vendor/vexflow\.js\?v=\d+" defer>', html)
        assert re.search(r'<script src="/static/js/visor\.js\?v=\d+" defer>', html)
        assert html.index("vexflow.js") < html.index("visor.js")        # VexFlow primero: visor.js lo usa
        assert "<script>" not in html                                   # RNT06: sin scripts en línea

    def test_indica_el_total_de_compases_para_validar_las_secciones(self, ana, bd):
        cancion = crear(bd, compases=11)
        assert 'data-total-compases="11"' in ana.get(f"/visor/{cancion['token']}").html

    def test_el_reproductor_trae_los_textos_y_estados_iniciales(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/visor/{cancion['token']}").html
        assert re.search(rf'<audio id="audio" preload="metadata" src="/audio/{re.escape(cancion["token"])}"></audio>', html)
        # Retroceder 5 s y Adelantar 5 s: deshabilitados hasta conocer la duración (RF30.2, RF31.2)
        assert re.search(r'<button type="button" class="[^"]*" id="btn-retroceder" disabled>.*?<span>Retroceder 5 s</span>',
                         html, re.S)
        assert re.search(r'<button type="button" class="[^"]*" id="btn-adelantar" disabled>.*?<span>Adelantar 5 s</span>',
                         html, re.S)
        # «Reproducir» siempre activo: si el audio no carga, al presionarlo se avisa (RF28, alt. 1)
        assert re.search(r'<button type="button" class="[^"]*" id="btn-reproducir">', html)
        assert re.search(r'data-modo="reproducir">.*?<span>Reproducir</span>', html, re.S)
        assert re.search(r'data-modo="pausar" hidden>.*?<span>Pausar</span>', html, re.S)
        # Barra de posición (RF33), porcentaje (RF34) y tiempo (RF35)
        assert re.search(r'<label class="solo-lectores" for="barra-progreso">Posición de la canción</label>', html)
        assert re.search(r'<input type="range" id="barra-progreso" min="0" max="1000" step="1" value="0" disabled>', html)
        assert '<span class="reproductor-porcentaje" id="porcentaje">0 %</span>' in html
        assert '<p class="reproductor-tiempo" id="tiempo">0:00 / --:--</p>' in html

    def test_el_control_de_transposicion_inicia_en_cero(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/visor/{cancion['token']}").html
        assert 'id="titulo-transposicion">Transponer (semitonos)</p>' in html
        assert re.search(r'id="btn-transponer-menos"[^>]*>−</button>', html)
        assert re.search(r'id="valor-transposicion"[^>]*>0</span>', html)
        assert re.search(r'id="btn-transponer-mas"[^>]*>\+</button>', html)

    def test_el_panel_de_secciones_trae_el_formulario_oculto_y_el_dialogo(self, ana, bd):
        cancion = crear(bd)
        html = ana.get(f"/visor/{cancion['token']}").html
        assert re.search(r'<h2 id="titulo-secciones">Secciones</h2>', html)
        assert re.search(r'id="btn-agregar-seccion" aria-expanded="false" aria-controls="form-seccion">.*?Agregar sección', html, re.S)
        assert re.search(rf'<form id="form-seccion" class="[^"]*" method="post" action="/crear_seccion/{re.escape(cancion["token"])}" novalidate hidden>', html)
        assert '<label for="tipo">Tipo *</label>' in html
        assert '<option value="" selected>Selecciona un tipo</option>' in html
        for clave, texto in (("verso", "Verso"), ("precoro", "Precoro"), ("coro", "Coro"), ("puente", "Puente"),
                             ("solo", "Solo"), ("final", "Final")):
            assert f'<option value="{clave}">{texto}</option>' in html
        assert '<label for="compas_inicio">Compás de inicio *</label>' in html
        assert '<label for="compas_fin">Compás de fin *</label>' in html
        assert 'min="1"' in html
        assert ">Guardar sección</button>" in html and 'id="btn-cancelar-seccion">Cancelar</button>' in html
        assert 'name="csrf"' in html                                    # RNT06: el formulario lleva el token
        assert re.search(r'<dialog class="dialogo" id="dialogo-borrar-seccion"', html)

    def test_una_canciion_en_proceso_manda_al_avance_de_la_conversion(self, ana, bd):
        for estado in ("pendiente", "convirtiendo_midi", "generando_partitura"):
            cancion = crear(bd, estado=estado)
            respuesta = ana.get(f"/visor/{cancion['token']}")
            assert respuesta.estado == 303, estado
            assert respuesta.ubicacion == f"/estado_conversion/{cancion['token']}"

    def test_una_cancion_con_error_muestra_el_aviso_de_rf18(self, ana, bd):
        cancion = crear(bd, estado="error", mensaje_error="No pudimos generar la partitura")
        respuesta = ana.get(f"/visor/{cancion['token']}")
        assert respuesta.ubicacion == f"/estado_conversion/{cancion['token']}"
        destino = ana.get(respuesta.ubicacion)
        assert "No se pudo procesar la canción" in destino.html
        assert "No pudimos generar la partitura" in destino.html

    @pytest.mark.parametrize("como_danar", ["sin_archivo", "borrado", "roto", "estructura", "no_utf8"])
    def test_si_el_json_no_sirve_avisa_y_ofrece_volver(self, ana, bd, almacen_dir, caplog, como_danar):
        cancion = crear(bd)
        ruta = archivos.ruta_segura(cancion["archivo_partitura"])
        if como_danar == "sin_archivo":
            ModelListaCanciones().actualizarEstado(cancion["id_cancion"], "lista", None, archivo_partitura=None)
        elif como_danar == "borrado":
            ruta.unlink()
        elif como_danar == "roto":
            ruta.write_text("{esto no es json", encoding="utf-8")
        elif como_danar == "estructura":
            ruta.write_text(json.dumps({"compases": "ninguno"}), encoding="utf-8")
        else:
            ruta.write_bytes(b"\xff\xfe\x00\x80 no es texto")
        pagina = ana.get(f"/visor/{cancion['token']}")
        assert pagina.estado == 200
        assert "No pudimos mostrar la partitura" in pagina.html
        assert re.search(r'<a class="boton" href="/repertorio">Volver al repertorio</a>', pagina.html)
        assert 'id="partitura-error" role="alert">' in pagina.html          # visible: sin el atributo hidden
        # sin la partitura no hay reproductor ni secciones (visor.js se carga, pero sale al no ver #visor-app)
        for ausente in ('id="visor-app"', 'id="btn-reproducir"', 'id="form-seccion"', 'id="audio"'):
            assert ausente not in pagina.html
        assert "E401" in caplog.text

    def test_en_el_caso_normal_el_aviso_de_error_va_oculto(self, ana, bd):
        cancion = crear(bd)
        assert re.search(r'<div class="vacio" id="partitura-error" role="alert" hidden>',
                         ana.get(f"/visor/{cancion['token']}").html)

    def test_una_partitura_sin_compases_sigue_siendo_valida(self, ana, bd):
        cancion = crear(bd, compases=1)
        archivos.guardar_json(cancion["archivo_partitura"], {"version": 1, "compases": []})
        pagina = ana.get(f"/visor/{cancion['token']}")
        assert 'id="visor-app"' in pagina.html and 'data-total-compases="0"' in pagina.html

    def test_las_secciones_llegan_ordenadas_desde_el_servidor(self, ana, bd):
        cancion = crear(bd)
        seccion(cancion, "coro", 5, 8)
        seccion(cancion, "verso", 1, 4)
        html = ana.get(f"/visor/{cancion['token']}").html
        lista = re.search(r'<ul class="lista-secciones".*?</ul>', html, re.S).group(0)     # sin el selector de tipos
        assert lista.index("Verso") < lista.index("Compases 1 a 4") < lista.index("Coro") < lista.index("Compases 5 a 8")
        datos = re.search(r'data-secciones="([^"]*)"', html).group(1)
        import html as _html
        etiquetas = [s["etiqueta"] for s in json.loads(_html.unescape(datos))]
        assert etiquetas == ["Verso", "Coro"]

    def test_fallo_de_la_base_muestra_el_codigo_e401(self, ana, bd, caplog):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.get(f"/visor/{cancion['token']}")
        assert respuesta.estado == 500
        assert "No pudimos completar la operación. Código: E401. Inténtalo de nuevo." in respuesta.html
        assert "E401" in caplog.text


# =========================================================================== /partitura, /audio y /midi
class TestPartituraProtegida:
    def test_entrega_el_json_con_su_tipo_de_contenido(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.get(f"/partitura/{cancion['token']}")
        assert respuesta.estado == 200
        assert respuesta.cabecera("Content-Type") == "application/json; charset=utf-8"
        assert respuesta.cabecera("Content-Length") == str(len(respuesta.cuerpo))
        assert respuesta.json == documento()
        assert len(respuesta.json["compases"]) == 8

    @pytest.mark.parametrize("estado", ["pendiente", "convirtiendo_midi", "error"])
    def test_sin_partitura_lista_no_hay_archivo(self, ana, bd, estado):
        cancion = crear(bd, estado=estado)
        respuesta = ana.get(f"/partitura/{cancion['token']}")
        assert respuesta.estado == 404 and respuesta.json["mensaje"] == "No encontrado"

    def test_si_el_archivo_ya_no_existe_da_no_encontrado(self, ana, bd):
        cancion = crear(bd)
        archivos.ruta_segura(cancion["archivo_partitura"]).unlink()
        assert ana.get(f"/partitura/{cancion['token']}").estado == 404

    def test_no_entrega_archivos_fuera_de_almacen(self, ana, bd):
        cancion = crear(bd)
        ModelListaCanciones().actualizarEstado(cancion["id_cancion"], "lista", None, archivo_partitura="../../etc/passwd")
        assert ana.get(f"/partitura/{cancion['token']}").estado == 404

    def test_fallo_de_la_base_responde_con_e401(self, ana, bd):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.get(f"/partitura/{cancion['token']}")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E401"


class TestAudioProtegido:
    def test_entrega_el_mp3_completo_y_anuncia_que_acepta_rangos(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.get(f"/audio/{cancion['token']}")
        assert respuesta.estado == 200
        assert respuesta.cabecera("Content-Type") == "audio/mpeg"
        assert respuesta.cabecera("Accept-Ranges") == "bytes"
        assert respuesta.cabecera("Content-Length") == str(len(AUDIO))
        assert respuesta.cuerpo == AUDIO

    def test_el_audio_no_se_entrega_sin_ser_el_dueno(self, ana, luis, bd):
        ajena = crear(bd, correo="luis@correo.com")
        assert ana.get(f"/audio/{ajena['token']}").estado == 404
        assert luis.get(f"/audio/{ajena['token']}").cuerpo == AUDIO

    @pytest.mark.parametrize("cabecera,primero,ultimo", [
        ("bytes=0-99", 0, 99),
        ("bytes=1000-1999", 1000, 1999),
        ("bytes=5000-", 5000, len(AUDIO) - 1),
        ("bytes=-130", len(AUDIO) - 130, len(AUDIO) - 1),
        ("bytes=5000-999999", 5000, len(AUDIO) - 1),
        ("bytes=0-0", 0, 0),
    ])
    def test_atiende_un_rango_con_206(self, ana, bd, cabecera, primero, ultimo):
        cancion = crear(bd)
        respuesta = ana.get(f"/audio/{cancion['token']}", cabeceras={"Range": cabecera})
        assert respuesta.estado == 206
        assert respuesta.cabecera("Content-Range") == f"bytes {primero}-{ultimo}/{len(AUDIO)}"
        assert respuesta.cabecera("Content-Length") == str(ultimo - primero + 1)
        assert respuesta.cabecera("Content-Type") == "audio/mpeg"
        assert respuesta.cabecera("Accept-Ranges") == "bytes"
        assert respuesta.cuerpo == AUDIO[primero:ultimo + 1]

    @pytest.mark.parametrize("cabecera", ["bytes=999999-", f"bytes={len(AUDIO)}-", "bytes=-0"])
    def test_un_rango_fuera_del_archivo_da_416(self, ana, bd, cabecera):
        cancion = crear(bd)
        respuesta = ana.get(f"/audio/{cancion['token']}", cabeceras={"Range": cabecera})
        assert respuesta.estado == 416
        assert respuesta.cabecera("Content-Range") == f"bytes */{len(AUDIO)}"
        assert respuesta.cuerpo == b""

    @pytest.mark.parametrize("cabecera", ["bytes=0-9,20-29", "bytes=a-b", "chunks=0-9", "bytes=50-10"])
    def test_un_rango_que_no_se_entiende_se_ignora_y_se_manda_todo(self, ana, bd, cabecera):
        cancion = crear(bd)
        respuesta = ana.get(f"/audio/{cancion['token']}", cabeceras={"Range": cabecera})
        assert respuesta.estado == 200 and respuesta.cuerpo == AUDIO

    def test_si_el_mp3_ya_no_existe_da_no_encontrado(self, ana, bd):
        cancion = crear(bd)
        archivos.ruta_segura(cancion["archivo_mp3"]).unlink()
        assert ana.get(f"/audio/{cancion['token']}").estado == 404

    def test_se_puede_pedir_el_audio_aunque_la_conversion_siga_en_proceso(self, ana, bd):
        cancion = crear(bd, estado="pendiente")
        assert ana.get(f"/audio/{cancion['token']}").cuerpo == AUDIO

    def test_fallo_de_la_base_muestra_el_codigo_e402(self, ana, bd, caplog):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("lista_canciones")
        respuesta = ana.get(f"/audio/{cancion['token']}")
        assert respuesta.estado == 500 and "Código: E402" in respuesta.html
        assert "E402" in caplog.text


class TestMidiProtegido:
    def test_entrega_el_midi_con_su_tipo_de_contenido(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.get(f"/midi/{cancion['token']}")
        assert respuesta.estado == 200
        assert respuesta.cabecera("Content-Type") == "audio/midi"
        assert respuesta.cabecera("Content-Disposition") == 'attachment; filename="cancion.mid"'
        assert respuesta.cuerpo == MIDI

    def test_sin_midi_da_no_encontrado(self, ana, bd):
        cancion = crear(bd, con_midi=False)
        assert ana.get(f"/midi/{cancion['token']}").estado == 404


# =========================================================================== RF36
class TestRF36CrearSeccion:
    def test_guarda_la_seccion_y_regresa_el_panel(self, ana, bd):
        cancion = crear(bd, compases=20)
        respuesta = crear_seccion(ana, cancion, "coro", "9", "16")
        assert respuesta.estado == 200
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Sección guardada"
        assert [s["etiqueta"] for s in datos["secciones"]] == ["Coro"]

    def test_inserta_la_fila_con_el_id_de_la_cancion(self, ana, bd):
        cancion = crear(bd, compases=20)
        respuesta = crear_seccion(ana, cancion, "coro", "9", "16")
        assert respuesta.json["mensaje"] == "Sección guardada"
        assert filas_de_secciones(bd) == [("coro", 9, 16)]
        assert bd.filas("secciones")[0]["id_cancion"] == cancion["id_cancion"]
        assert "Compases 9 a 16" in respuesta.json["html"]
        assert "<strong class=\"seccion-tipo\">Coro</strong>" in respuesta.json["html"]
        assert respuesta.cabecera("Content-Type").startswith("application/json")

    @pytest.mark.parametrize("tipo,etiqueta", [("verso", "Verso"), ("precoro", "Precoro"), ("coro", "Coro"),
                                               ("puente", "Puente"), ("solo", "Solo"), ("final", "Final")])
    def test_acepta_los_seis_tipos(self, ana, bd, tipo, etiqueta):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, tipo, "1", "2")
        assert respuesta.estado == 200 and respuesta.json["secciones"][0]["etiqueta"] == etiqueta

    def test_acepta_una_seccion_de_un_solo_compas_y_hasta_el_ultimo(self, ana, bd):
        cancion = crear(bd, compases=8)
        assert crear_seccion(ana, cancion, "solo", "3", "3").estado == 200
        assert crear_seccion(ana, cancion, "final", "8", "8").estado == 200
        assert crear_seccion(ana, cancion, "verso", "1", "8").estado == 200
        assert filas_de_secciones(bd) == [("solo", 3, 3), ("final", 8, 8), ("verso", 1, 8)]

    def test_los_espacios_alrededor_de_los_numeros_no_importan(self, ana, bd):
        cancion = crear(bd)
        assert crear_seccion(ana, cancion, " coro ", "  2 ", " 4  ").estado == 200
        assert filas_de_secciones(bd) == [("coro", 2, 4)]

    @pytest.mark.parametrize("tipo", ["", "   ", "rock", "Coro", "CORO", "verso;", "<b>coro</b>"])
    def test_tipo_sin_elegir_o_invalido(self, ana, bd, tipo):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, tipo, "1", "2")
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {"tipo": "Selecciona el tipo de sección"}
        assert respuesta.json["ok"] is False and respuesta.json["mensaje"] == "Revisa los datos de la sección"
        assert filas_de_secciones(bd) == []

    @pytest.mark.parametrize("inicio", ["", "   ", "0", "-3", "1.5", "abc", "1e2", "1,5", "٣", "12345678901"])
    def test_compas_de_inicio_vacio_menor_que_uno_o_no_entero(self, ana, bd, inicio):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, "coro", inicio, "4")
        assert respuesta.estado == 400
        assert respuesta.json["errores"]["compas_inicio"] == "El compás de inicio debe ser un número entero mayor o igual que 1"
        assert filas_de_secciones(bd) == []

    @pytest.mark.parametrize("fin", ["", "   ", "x", "2.5", "1e1", "99999999999"])
    def test_compas_de_fin_vacio_o_no_entero(self, ana, bd, fin):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, "coro", "1", fin)
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {"compas_fin": "El compás de fin debe ser un número entero"}
        assert filas_de_secciones(bd) == []

    @pytest.mark.parametrize("inicio,fin", [("5", "4"), ("8", "1"), ("3", "0"), ("3", "-2")])
    def test_compas_de_fin_menor_que_el_de_inicio(self, ana, bd, inicio, fin):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, "coro", inicio, fin)
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {
            "compas_fin": "El compás de fin debe ser mayor o igual que el compás de inicio"}
        assert filas_de_secciones(bd) == []

    @pytest.mark.parametrize("inicio,fin,campos", [
        ("9", "9", {"compas_inicio", "compas_fin"}),
        ("1", "9", {"compas_fin"}),
        ("8", "100", {"compas_fin"}),
        ("9", "10", {"compas_inicio", "compas_fin"}),
    ])
    def test_compas_mayor_que_el_total_de_la_partitura(self, ana, bd, inicio, fin, campos):
        cancion = crear(bd, compases=8)
        respuesta = crear_seccion(ana, cancion, "coro", inicio, fin)
        assert respuesta.estado == 400
        assert set(respuesta.json["errores"]) == campos
        assert all(m == "La canción solo tiene 8 compases" for m in respuesta.json["errores"].values())
        assert filas_de_secciones(bd) == []

    def test_el_total_sale_de_la_partitura_de_cada_cancion(self, ana, bd):
        corta = crear(bd, titulo="Corta", compases=3)
        larga = crear(bd, titulo="Larga", compases=40)
        assert crear_seccion(ana, corta, "coro", "1", "4").json["errores"]["compas_fin"] == "La canción solo tiene 3 compases"
        assert crear_seccion(ana, larga, "coro", "1", "4").estado == 200

    def test_varios_errores_se_informan_a_la_vez_y_no_se_inserta_nada(self, ana, bd):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, "", "", "")
        assert respuesta.estado == 400
        assert set(respuesta.json["errores"]) == {"tipo", "compas_inicio", "compas_fin"}
        assert filas_de_secciones(bd) == []

    def test_un_formulario_incompleto_tambien_se_rechaza(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.post(f"/crear_seccion/{cancion['token']}", {}, ajax=True)
        assert respuesta.estado == 400 and set(respuesta.json["errores"]) == {"tipo", "compas_inicio", "compas_fin"}

    def test_el_panel_regresa_ordenado_por_inicio_y_luego_por_fin(self, ana, bd):
        cancion = crear(bd, compases=30)
        for tipo, inicio, fin in (("coro", "9", "16"), ("verso", "1", "8"), ("puente", "9", "12"), ("final", "17", "20")):
            ultima = crear_seccion(ana, cancion, tipo, inicio, fin)
        orden = [(s["etiqueta"], s["compas_inicio"], s["compas_fin"]) for s in ultima.json["secciones"]]
        assert orden == [("Verso", 1, 8), ("Puente", 9, 12), ("Coro", 9, 16), ("Final", 17, 20)]

    def test_permite_secciones_repetidas_o_que_se_traslapan(self, ana, bd):
        cancion = crear(bd)
        assert crear_seccion(ana, cancion, "coro", "1", "4").estado == 200
        assert crear_seccion(ana, cancion, "coro", "1", "4").estado == 200
        assert crear_seccion(ana, cancion, "solo", "3", "6").estado == 200
        assert len(bd.filas("secciones")) == 3

    def test_no_se_crea_en_una_cancion_de_otro_usuario(self, ana, luis, bd):
        ajena = crear(bd, correo="luis@correo.com")
        respuesta = crear_seccion(ana, ajena)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert filas_de_secciones(bd) == []

    def test_no_se_crea_en_una_cancion_sin_partitura(self, ana, bd):
        for estado in ("pendiente", "error"):
            cancion = crear(bd, estado=estado)
            assert crear_seccion(ana, cancion).estado == 404
        assert filas_de_secciones(bd) == []

    def test_un_token_alterado_da_no_encontrado(self, ana, bd):
        crear(bd)
        respuesta = ana.post("/crear_seccion/999:falso", {"tipo": "coro", "compas_inicio": "1", "compas_fin": "2"}, ajax=True)
        assert respuesta.estado == 404 and filas_de_secciones(bd) == []

    def test_sin_token_csrf_se_rechaza_y_no_se_inserta(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.post(f"/crear_seccion/{cancion['token']}",
                             {"tipo": "coro", "compas_inicio": "1", "compas_fin": "2"}, csrf=False, ajax=True)
        assert respuesta.estado == 400 and respuesta.json["ok"] is False
        assert filas_de_secciones(bd) == []

    def test_con_un_csrf_incorrecto_tampoco(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.post(f"/crear_seccion/{cancion['token']}",
                             {"tipo": "coro", "compas_inicio": "1", "compas_fin": "2"}, csrf="falso", ajax=True)
        assert respuesta.estado == 400 and filas_de_secciones(bd) == []

    def test_si_la_partitura_no_se_puede_leer_responde_e410(self, ana, bd, caplog):
        cancion = crear(bd)
        archivos.ruta_segura(cancion["archivo_partitura"]).write_text("{roto", encoding="utf-8")
        respuesta = crear_seccion(ana, cancion)
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E410"
        assert filas_de_secciones(bd) == []
        assert "E410" in caplog.text

    def test_fallo_de_la_base_responde_con_e410_y_sin_guardar(self, ana, bd):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("secciones")
        respuesta = crear_seccion(ana, cancion)
        assert respuesta.estado == 500
        assert respuesta.json["codigo"] == "E410"
        assert respuesta.json["mensaje"] == "No pudimos completar la operación. Código: E410. Inténtalo de nuevo."

    def test_el_texto_escrito_no_se_vuelve_html(self, ana, bd):
        cancion = crear(bd)
        respuesta = crear_seccion(ana, cancion, "<script>alert(1)</script>", "1", "2")
        assert "<script>" not in respuesta.cuerpo.decode()


# =========================================================================== RF37
class TestRF37Secciones:
    def test_sin_secciones_muestra_el_aviso_para_agregar_la_primera(self, ana, bd):
        cancion = crear(bd)
        respuesta = ana.get(f"/secciones/{cancion['token']}")
        assert respuesta.estado == 200
        assert respuesta.json["ok"] is True and respuesta.json["secciones"] == []
        assert "Aún no hay secciones. Agrega la primera" in respuesta.json["html"]
        assert "Aún no hay secciones. Agrega la primera" in ana.get(f"/visor/{cancion['token']}").html

    def test_una_fila_por_seccion_con_tipo_rango_y_boton_eliminar(self, ana, bd):
        cancion = crear(bd, compases=20)
        seccion(cancion, "coro", 9, 16)
        html = ana.get(f"/secciones/{cancion['token']}").json["html"]
        assert '<strong class="seccion-tipo">Coro</strong>' in html
        assert '<span class="seccion-rango">Compases 9 a 16</span>' in html
        assert re.search(r'<button type="button" class="[^"]*" data-borrar-seccion aria-label="Eliminar la sección Coro, compases 9 a 16">',
                         html)
        assert "<span>Eliminar</span>" in html
        assert "Aún no hay secciones" not in html

    def test_ordena_por_inicio_y_si_coinciden_por_fin(self, ana, bd):
        cancion = crear(bd, compases=30)
        for tipo, inicio, fin in (("final", 17, 20), ("coro", 9, 16), ("verso", 1, 8), ("puente", 9, 12), ("solo", 1, 2)):
            seccion(cancion, tipo, inicio, fin)
        orden = [(s["etiqueta"], s["compas_inicio"], s["compas_fin"]) for s in
                 ana.get(f"/secciones/{cancion['token']}").json["secciones"]]
        assert orden == [("Solo", 1, 2), ("Verso", 1, 8), ("Puente", 9, 12), ("Coro", 9, 16), ("Final", 17, 20)]

    def test_cada_fila_lleva_un_token_firmado_para_eliminar(self, ana, bd):
        cancion = crear(bd)
        creada = seccion(cancion)
        datos = ana.get(f"/secciones/{cancion['token']}").json["secciones"][0]
        assert datos["token"] == creada["token"]
        assert f'data-token="{creada["token"]}"' in ana.get(f"/secciones/{cancion['token']}").json["html"]

    def test_solo_muestra_las_secciones_de_esa_cancion(self, ana, bd):
        una = crear(bd, titulo="Una")
        otra = crear(bd, titulo="Otra")
        seccion(una, "verso", 1, 2)
        seccion(otra, "coro", 3, 4)
        assert [s["etiqueta"] for s in ana.get(f"/secciones/{una['token']}").json["secciones"]] == ["Verso"]
        assert [s["etiqueta"] for s in ana.get(f"/secciones/{otra['token']}").json["secciones"]] == ["Coro"]

    def test_el_nombre_de_la_seccion_sale_de_un_catalogo_fijo(self, ana, bd):
        cancion = crear(bd)
        seccion(cancion, "precoro", 1, 2)
        assert ana.get(f"/secciones/{cancion['token']}").json["secciones"][0]["etiqueta"] == "Precoro"

    def test_fallo_de_la_base_responde_con_e411(self, ana, bd, caplog):
        cancion = crear(bd)
        bd.tablas_con_fallo.add("secciones")
        respuesta = ana.get(f"/secciones/{cancion['token']}")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E411"
        assert "E411" in caplog.text


# =========================================================================== RF38
class TestRF38BorrarSeccion:
    def borrar(self, ana, creada, **kw):
        return ana.post(f"/borrar_seccion/{creada['token']}", {}, ajax=True, **kw)

    def test_elimina_la_fila_y_regresa_el_panel_actualizado(self, ana, bd):
        cancion = crear(bd, compases=20)
        coro = seccion(cancion, "coro", 9, 16)
        seccion(cancion, "verso", 1, 8)
        respuesta = self.borrar(ana, coro)
        assert respuesta.estado == 200
        assert respuesta.json["ok"] is True and respuesta.json["mensaje"] == "Sección eliminada"
        assert [s["etiqueta"] for s in respuesta.json["secciones"]] == ["Verso"]
        assert "Coro" not in respuesta.json["html"]
        assert filas_de_secciones(bd) == [("verso", 1, 8)]

    def test_al_eliminar_la_ultima_el_panel_vuelve_al_estado_vacio(self, ana, bd):
        cancion = crear(bd)
        respuesta = self.borrar(ana, seccion(cancion))
        assert respuesta.json["secciones"] == []
        assert "Aún no hay secciones. Agrega la primera" in respuesta.json["html"]

    def test_ya_no_aparece_en_el_panel_ni_en_la_consulta(self, ana, bd):
        cancion = crear(bd)
        creada = seccion(cancion)
        self.borrar(ana, creada)
        assert ana.get(f"/secciones/{cancion['token']}").json["secciones"] == []
        assert "Compases 1 a 4" not in ana.get(f"/visor/{cancion['token']}").html

    def test_eliminar_dos_veces_da_no_encontrado(self, ana, bd):
        cancion = crear(bd)
        creada = seccion(cancion)
        assert self.borrar(ana, creada).estado == 200
        segunda = self.borrar(ana, creada)
        assert segunda.estado == 404 and segunda.json == {"ok": False, "mensaje": "No encontrado"}

    def test_no_elimina_la_seccion_de_otro_usuario(self, ana, luis, bd):
        ajena = crear(bd, correo="luis@correo.com")
        suya = seccion(ajena)
        respuesta = self.borrar(ana, suya)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert filas_de_secciones(bd) == [("coro", 1, 4)]

    def test_un_token_alterado_o_inventado_da_no_encontrado(self, ana, bd):
        cancion = crear(bd)
        creada = seccion(cancion)
        for falso in ("999:falso", "x", creada["token"][:-4] + "0000", f"{creada['id_seccion']}:"):
            assert ana.post(f"/borrar_seccion/{falso}", {}, ajax=True).estado == 404, falso
        assert len(bd.filas("secciones")) == 1

    def test_solo_borra_esa_seccion(self, ana, bd):
        una, otra = crear(bd, titulo="Una"), crear(bd, titulo="Otra")
        primera = seccion(una, "verso", 1, 2)
        seccion(una, "coro", 3, 4)
        seccion(otra, "coro", 3, 4)
        self.borrar(ana, primera)
        assert filas_de_secciones(bd) == [("coro", 3, 4), ("coro", 3, 4)]

    def test_sin_token_csrf_se_rechaza_y_no_se_borra(self, ana, bd):
        creada = seccion(crear(bd))
        respuesta = ana.post(f"/borrar_seccion/{creada['token']}", {}, csrf=False, ajax=True)
        assert respuesta.estado == 400 and len(bd.filas("secciones")) == 1

    def test_fallo_de_la_base_responde_con_e412(self, ana, bd, caplog):
        creada = seccion(crear(bd))
        bd.tablas_con_fallo.add("secciones")
        respuesta = self.borrar(ana, creada)
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E412"
        assert "E412" in caplog.text

    def test_las_secciones_se_eliminan_junto_con_la_cancion(self, ana, bd):
        cancion = crear(bd)
        seccion(cancion, "verso", 1, 2)
        seccion(cancion, "coro", 3, 4)
        ana.post(f"/borrar_cancion/{cancion['token']}", {})
        assert bd.filas("secciones") == []


# =========================================================================== lo que corre en el navegador
class TestContratoDelJavaScript:
    """visor.js debe contener los textos exactos del requerimiento (no se puede ejecutar aquí)."""

    @pytest.fixture(scope="class")
    def js(self):
        return (RAIZ / "static" / "js" / "visor.js").read_text(encoding="utf-8")

    @pytest.mark.parametrize("texto", [
        "No se pudo reproducir el audio. Inténtalo de nuevo",                                    # RF28
        "Límite de transposición: +6", "Límite de transposición: -6",                            # RF39 y RF40
        "Se eliminará la sección «", "Esta acción no se puede deshacer",                         # RF38
        "Selecciona el tipo de sección",                                                         # RF36
        "El compás de inicio debe ser un número entero mayor o igual que 1",
        "El compás de fin debe ser un número entero",
        "El compás de fin debe ser mayor o igual que el compás de inicio",
        "La canción solo tiene ",
        "--:--",                                                                                 # RF35
        "Sección guardada", "Sección eliminada", "No encontrado",
    ])
    def test_trae_los_textos_del_requerimiento(self, js, texto):
        assert texto in js

    def test_usa_los_eventos_y_propiedades_del_requerimiento(self, js):
        for pieza in ("'timeupdate'", "'ended'", "audio.play()", "audio.pause()", "currentTime", "duration",
                      "Math.floor(fraccion * 100)", "SALTO_SEGUNDOS = 5", "LIMITE_TRANSPOSICION = 6",
                      "/ 1000) * duracion()"):
            assert pieza in js, pieza

    def test_los_mismos_limites_que_el_servidor(self, js):
        assert "[0-9]{1,9}" in js                                  # a_entero acepta hasta 9 dígitos

    def test_no_define_colores(self, js):
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", js)

    def test_no_usa_eval_ni_html_en_linea_con_datos_del_usuario(self, js):
        assert "eval(" not in js and "new Function" not in js
        assert "document.write" not in js
        # el único innerHTML con contenido dinámico es el HTML que ya escapó el servidor
        usos = re.findall(r"\.innerHTML\s*=\s*([^;]+);", js)
        assert sorted(usos) == sorted(["''", "''", "respuesta.html"]), usos
