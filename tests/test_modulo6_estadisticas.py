"""Módulo 6: estadísticas e historial de práctica (RF56 a RF61).

Lo que ocurre en el navegador (Chart.js dibujando las barras y su globo con «45 min») no se puede ejecutar con
pytest. Aquí se comprueba lo que el servidor entrega para que funcione: las tarjetas con sus cálculos (pandas), los 7
valores y etiquetas de la gráfica en la zona horaria de México, el historial con su paginación, el detalle de cada
sesión, el aislamiento entre usuarios, los códigos de error E601 a E606 y que estadisticas.js contiene lo que pide el
requerimiento. La gráfica real se revisó con Chrome (tests/servidor_demo.py).
"""
import html as _html
import json
import logging
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import pytest
from postgrest.exceptions import APIError

import fake_supabase
from conftest import Navegador
from mvc.models import model_sesiones_practica as modelo_sesiones
from mvc.models.model_rutinas import ModelRutinas
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import estadisticas, formato, seguridad

RAIZ = Path(__file__).resolve().parent.parent
UTC = timezone.utc


# =========================================================================== apoyo
@pytest.fixture
def ana(cliente):
    return cliente.entrar()


@pytest.fixture
def luis(cliente):
    """Segundo usuario, con su propio navegador."""
    return Navegador(cliente.app).entrar("Luis Pérez", "luis@correo.com")


@pytest.fixture
def reloj(monkeypatch):
    """Reloj controlable: `reloj.ahora` es la hora del servidor. Por defecto, viernes 27/11/2026 10:00 en México."""
    class Reloj:
        ahora = datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC)

    r = Reloj()
    monkeypatch.setattr(formato, "ahora_utc", lambda: r.ahora)
    return r


def id_de(bd, correo):
    return next(u["id_usuario"] for u in bd.filas("usuarios") if u["correo"] == correo)


def crear_rutina(bd, correo="ana@correo.com", nombre="Calentamiento"):
    return ModelRutinas().insertarRutina(id_de(bd, correo), nombre, "", "2026-11-27T16:00:00+00:00")


def iso(momento: datetime) -> str:
    return momento.astimezone(UTC).isoformat(timespec="seconds")


def sesion_de(bd, rutina, estado, correo="ana@correo.com", meta=None, **campos):
    """Sesión insertada con el modelo y completada directamente en la base falsa."""
    id_usuario = id_de(bd, correo)
    nueva = ModelSesionesPractica().insertarSesion(id_usuario, rutina["id_rutina"] if rutina else None,
                                                   rutina["nombre"] if rutina else "Rutina eliminada", meta, estado)
    fila = next(f for f in bd.filas("sesiones_practica") if f["id_sesion"] == nueva["id_sesion"])
    if estado != "preparada":
        campos = {"fecha_inicio": formato.ahora_iso_preciso(), **campos}
    fila.update(campos)
    return ModelSesionesPractica().buscarSesion(nueva["id_sesion"], id_usuario)


def sesion_finalizada(bd, rutina=None, correo="ana@correo.com", inicio="2026-11-27T16:00:00+00:00", segundos=1500,
                      completados=3, totales=5, meta=None, notas=None, nombre=None, **extra):
    """Sesión `finalizada` con sus datos de cierre. `inicio` es ISO 8601 en UTC (None = sin fecha)."""
    comienzo = formato.a_datetime(inicio)                  # None si falta o es ilegible
    fin = iso(comienzo + timedelta(seconds=segundos)) if comienzo and segundos is not None else None
    campos = {"fecha_inicio": inicio, "fecha_fin": fin, "duracion_segundos": segundos,
              "bloques_completados": completados, "bloques_totales": totales, "notas_personales": notas}
    if nombre is not None:
        campos["nombre_rutina"] = nombre
    campos.update(extra)
    return sesion_de(bd, rutina, "finalizada", correo, meta, **campos)


def insertar_en_bloque(bd, cantidad, correo="ana@correo.com", segundos=60, estado="finalizada"):
    """Muchas sesiones directo en la base falsa (sin validar cada una) para las pruebas de volumen."""
    id_usuario = id_de(bd, correo)
    base = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    for i in range(cantidad):
        bd.contadores["sesiones_practica"] += 1
        fila = {c: None for c in fake_supabase.COLUMNAS["sesiones_practica"]}
        inicio = base + timedelta(minutes=i)
        fila.update(id_sesion=bd.contadores["sesiones_practica"], id_usuario=id_usuario,
                    nombre_rutina=f"Sesión {i + 1}", estado=estado, fecha_inicio=iso(inicio),
                    fecha_fin=iso(inicio + timedelta(seconds=segundos)), duracion_segundos=segundos,
                    bloques_completados=1, bloques_totales=2)
        bd.filas("sesiones_practica").append(fila)


def historial_de(bd, cantidad, correo="ana@correo.com"):
    """`cantidad` sesiones «Sesión 01», «Sesión 02»...: una por día y la más reciente es la de número más alto.
    Se insertan desordenadas para que el orden salga de la fecha y no del id."""
    primera = datetime(2026, 9, 1, 15, 0, tzinfo=UTC)
    numeros = list(range(1, cantidad + 1))
    random.Random(7).shuffle(numeros)
    for n in numeros:
        sesion_finalizada(bd, correo=correo, nombre=f"Sesión {n:02d}", inicio=iso(primera + timedelta(days=n)),
                          segundos=600 + n)


def lanzar(error):
    """Función que siempre levanta `error`; sustituye a un método con monkeypatch."""
    def funcion(*args, **kwargs):
        raise error
    return funcion


def fallo_de_la_base(codigo="57014", mensaje="canceling statement due to statement timeout"):
    return APIError({"message": mensaje, "code": codigo, "hint": None, "details": None})


def foto(bd):
    import copy
    return copy.deepcopy(bd.filas("sesiones_practica"))


def mensaje_de_fallo(codigo):
    return f"No pudimos completar la operación. Código: {codigo}. Inténtalo de nuevo."


# ---------------------------------------------------------------- lectura del HTML
def texto(fragmento: str) -> str:
    return _html.unescape(re.sub(r"<[^>]+>", "", fragmento)).strip()


def dato(html, ident):
    """Valor de una tarjeta de «Mis estadísticas» por su id, o None si la tarjeta no lo muestra."""
    m = re.search(rf'<p class="dato-valor" id="{ident}">(.*?)</p>', html, re.S)
    return texto(m.group(1)) if m else None


def avisos_de_tarjetas(html):
    """Mensajes de error que muestran las tarjetas y la gráfica (p.dato-error)."""
    return [texto(m) for m in re.findall(r'<p class="dato-error" role="alert">(.*?)</p>', html, re.S)]


def atributo_json(html, nombre):
    """Lista JSON de un atributo data-* del <canvas> de la gráfica."""
    m = re.search(rf'<canvas[^>]*\s{nombre}="([^"]*)"', html)
    assert m, f"el canvas no trae {nombre}"
    return json.loads(_html.unescape(m.group(1)))


def grafica(html):
    """(etiquetas, valores) que el servidor entrega a Chart.js."""
    return atributo_json(html, "data-etiquetas"), atributo_json(html, "data-valores")


def tarjetas(html):
    """Tarjetas del historial: href, fecha, rutina, duración y bloques."""
    resultado = []
    for m in re.finditer(r'<a class="tarjeta tarjeta-sesion" href="([^"]+)">(.*?)</a>', html, re.S):
        cuerpo = m.group(2)
        datos = re.findall(r'<span class="rutina-dato">(.*?)</span>', cuerpo, re.S)
        resultado.append({
            "href": m.group(1),
            "fecha": texto(re.search(r'<strong class="sesion-fecha">(.*?)</strong>', cuerpo, re.S).group(1)),
            "rutina": texto(re.search(r'<span class="sesion-rutina">(.*?)</span>', cuerpo, re.S).group(1)),
            "duracion": texto(datos[0]),
            "bloques": texto(datos[1]),
        })
    return resultado


def paginacion(html):
    """Estado de la navegación del historial: botones «Anterior» y «Siguiente» y el texto de la página."""
    nav = re.search(r'<nav class="paginacion"[^>]*>(.*?)</nav>', html, re.S)
    if not nav:
        return None

    def boton(nombre):
        m = re.search(rf'<(a|button)([^>]*)>{nombre}</\1>', nav.group(1))
        assert m, f"falta el botón {nombre}"
        if m.group(1) == "button":
            assert "disabled" in m.group(2)
            return "deshabilitado"
        return re.search(r'href="([^"]+)"', m.group(2)).group(1)

    pagina = re.search(r'<p class="paginacion-texto">(.*?)</p>', nav.group(1), re.S)
    return {"anterior": boton("Anterior"), "siguiente": boton("Siguiente"), "texto": texto(pagina.group(1))}


def detalle(html):
    """Pares (rótulo, valor) del detalle de una sesión, en el orden en que aparecen."""
    pares = re.findall(r'<dt>(.*?)</dt>\s*<dd(?: class="texto-largo")?>(.*?)</dd>', html, re.S)
    return [(texto(rotulo), _html.unescape(valor)) for rotulo, valor in pares]


def bloque_media(css, ancho):
    """Texto de la regla `@media (min-width: <ancho>) { ... }` del CSS (con las llaves bien emparejadas)."""
    inicio = re.search(rf"@media \(min-width: {ancho}\)\s*\{{", css).end()
    profundidad = 1
    for posicion in range(inicio, len(css)):
        profundidad += {"{": 1, "}": -1}.get(css[posicion], 0)
        if profundidad == 0:
            return css[inicio:posicion]
    raise AssertionError("la regla @media no cierra")


def titulo_de_la_pagina(html):
    return _html.unescape(re.search(r"<title>(.*?)</title>", html, re.S).group(1))


@pytest.fixture
def semana(bd, ana, reloj):
    """Seis sesiones de Ana alrededor del viernes 27/11/2026 (hora de México).

    Lun 23: 45 min (18:30) + 15 min (08:00) = 60 min · Mié 25: 59 s (0 min) · Jue 26: 30 min · Vie 27: 20 min ·
    y una de 100 min el viernes 20, fuera de la gráfica pero dentro del total.
    """
    rutina = crear_rutina(bd)
    for inicio, segundos in (("2026-11-24T00:30:00+00:00", 2700), ("2026-11-23T14:00:00+00:00", 900),
                             ("2026-11-25T18:00:00+00:00", 59), ("2026-11-26T16:00:00+00:00", 1800),
                             ("2026-11-27T13:00:00+00:00", 1200), ("2026-11-20T16:00:00+00:00", 6000)):
        sesion_finalizada(bd, rutina, inicio=inicio, segundos=segundos)
    return rutina


ETIQUETAS_DE_LA_SEMANA = ["Sáb 21", "Dom 22", "Lun 23", "Mar 24", "Mié 25", "Jue 26", "Vie 27"]


# =========================================================================== acceso
PANTALLAS = ("/estadisticas", "/historial", "/ver_sesion/{t}")
TOKENS_FALSOS = ("999", "999:firma-falsa", "x", "-1:abc", "1:" + "0" * 64)


class TestAcceso:
    @pytest.mark.parametrize("ruta", PANTALLAS)
    def test_sin_sesion_las_pantallas_mandan_al_login(self, cliente, ruta):
        respuesta = cliente.get(ruta.format(t="1:abc"))
        assert respuesta.estado == 303 and respuesta.ubicacion == "/login"

    @pytest.mark.parametrize("ruta", PANTALLAS)
    def test_son_pantallas_de_solo_lectura_y_no_aceptan_post(self, ana, bd, ruta):
        sesion = sesion_finalizada(bd)
        respuesta = ana.post(ruta.format(t=sesion["token"]))
        assert respuesta.estado == 405 and "Método no permitido" in respuesta.html

    def test_un_token_alterado_o_inventado_da_no_encontrado(self, ana, bd):
        sesion = sesion_finalizada(bd)
        for falso in TOKENS_FALSOS + (sesion["token"][:-4] + "0000", ""):
            respuesta = ana.get(f"/ver_sesion/{falso}")
            assert respuesta.estado == 404 and "No encontrado" in respuesta.html, falso

    def test_ver_sesion_sin_token_no_existe(self, ana):
        assert ana.get("/ver_sesion").estado == 404

    def test_la_sesion_de_otro_usuario_da_el_mismo_no_encontrado_que_una_inexistente(self, ana, luis, bd):
        ajena = sesion_finalizada(bd, correo="luis@correo.com", nombre="Rutina de Luis", notas="secreto de Luis",
                                  meta="meta de Luis")
        antes = foto(bd)
        de_otro = ana.get(f"/ver_sesion/{ajena['token']}")
        inexistente = ana.get(f"/ver_sesion/{seguridad.generar_hash(9999)}")
        assert de_otro.estado == inexistente.estado == 404
        assert de_otro.html == inexistente.html                         # no se puede saber si existe (RNT02.3)
        for filtrado in ("secreto de Luis", "meta de Luis", "Rutina de Luis"):
            assert filtrado not in de_otro.html
        assert foto(bd) == antes

    @pytest.mark.parametrize("estado", ("preparada", "en_curso"))
    def test_una_sesion_que_no_ha_terminado_no_tiene_detalle(self, ana, bd, estado):
        rutina = crear_rutina(bd)
        sesion = sesion_de(bd, rutina, estado, meta="Meta secreta")
        respuesta = ana.get(f"/ver_sesion/{sesion['token']}")
        assert respuesta.estado == 404 and "No encontrado" in respuesta.html
        assert "Meta secreta" not in respuesta.html

    def test_las_pantallas_privadas_no_se_guardan_en_cache(self, ana, bd):
        sesion = sesion_finalizada(bd)
        for ruta in ("/estadisticas", "/historial", f"/ver_sesion/{sesion['token']}"):
            assert ana.get(ruta).cabecera("Cache-Control") == "no-store", ruta

    def test_consultar_no_modifica_nada(self, ana, bd, semana):
        antes = foto(bd)
        token = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))[0]["token"]
        bd.consultas.clear()
        for ruta in ("/estadisticas", "/historial", "/historial?pagina=9", f"/ver_sesion/{token}"):
            assert ana.get(ruta).estado == 200
        assert {operacion for operacion, _tabla in bd.consultas} == {"select"}
        assert foto(bd) == antes

    def test_cada_pantalla_lee_las_sesiones_una_sola_vez(self, ana, bd, semana):
        token = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))[0]["token"]
        for ruta in ("/estadisticas", "/historial", f"/ver_sesion/{token}"):
            bd.consultas.clear()
            assert ana.get(ruta).estado == 200
            assert bd.consultas.count(("select", "sesiones_practica")) == 1, ruta

    def test_estadisticas_e_historial_no_traen_las_notas_ni_la_meta(self, ana, bd, semana, monkeypatch):
        pedidas = []
        original = ModelSesionesPractica.obtenerFinalizadas

        def espia(self, id_usuario, columnas="*"):
            pedidas.append(columnas)
            return original(self, id_usuario, columnas)

        monkeypatch.setattr(ModelSesionesPractica, "obtenerFinalizadas", espia)
        ana.get("/estadisticas")
        ana.get("/historial")
        assert pedidas == [estadisticas.COLUMNAS_ESTADISTICAS, estadisticas.COLUMNAS_HISTORIAL]
        for columnas in pedidas:
            assert "notas_personales" not in columnas and "meta" not in columnas.split(",")

    @pytest.mark.parametrize("ruta", ("/estadisticas", "/historial"))
    def test_la_barra_de_navegacion_marca_estadisticas(self, ana, ruta):
        html = ana.get(ruta).html
        assert '<a class="nav-enlace" href="/estadisticas" aria-current="page">' in html
        assert html.count('aria-current="page"') == 1

    def test_el_detalle_tambien_marca_estadisticas(self, ana, bd):
        sesion = sesion_finalizada(bd)
        html = ana.get(f"/ver_sesion/{sesion['token']}").html
        assert '<a class="nav-enlace" href="/estadisticas" aria-current="page">' in html

    def test_los_titulos_de_las_pestanas(self, ana, bd):
        sesion = sesion_finalizada(bd)
        assert titulo_de_la_pagina(ana.get("/estadisticas").html) == "Mis estadísticas · ChordVault"
        assert titulo_de_la_pagina(ana.get("/historial").html) == "Historial de práctica · ChordVault"
        assert titulo_de_la_pagina(ana.get(f"/ver_sesion/{sesion['token']}").html) == "Detalle de la sesión · ChordVault"


# =========================================================================== pantalla «Mis estadísticas»
class TestPantallaEstadisticas:
    def test_muestra_el_titulo_y_las_tarjetas_en_orden(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        piezas = ["<h1>Mis estadísticas</h1>", "Tiempo total de práctica", "Sesiones realizadas",
                  "Promedio por sesión", "Minutos por día (últimos 7 días)", ">Ver historial</a>"]
        posiciones = [html.index(pieza) for pieza in piezas]
        assert posiciones == sorted(posiciones)

    def test_las_tarjetas_son_una_lista_con_su_titulo_y_su_dato(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        tarjetas_dato = re.findall(r'<li class="tarjeta tarjeta-dato">\s*<h2 class="dato-titulo">(.*?)</h2>', html, re.S)
        assert tarjetas_dato == ["Tiempo total de práctica", "Sesiones realizadas", "Promedio por sesión"]
        assert '<ul class="rejilla-datos">' in html

    def test_ver_historial_lleva_al_historial(self, ana):
        assert '<a class="boton boton-secundario" href="/historial">Ver historial</a>' in ana.get("/estadisticas").html

    def test_carga_chart_js_antes_que_estadisticas_js(self, ana):
        html = ana.get("/estadisticas").html
        scripts = re.findall(r'<script src="/static/(js/[^"?]+)\?v=\d+" defer></script>', html)
        assert scripts == ["js/script.js", "js/vendor/chart.umd.js", "js/estadisticas.js"]

    def test_el_historial_y_el_detalle_no_cargan_chart_js(self, ana, bd):
        sesion = sesion_finalizada(bd)
        for ruta in ("/historial", f"/ver_sesion/{sesion['token']}"):
            assert "chart.umd.js" not in ana.get(ruta).html

    def test_ejemplo_completo_de_la_semana(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        assert dato(html, "dato-total") == "3 h 30 min"            # 12 659 s = 210 min y 59 s
        assert dato(html, "dato-sesiones") == "6"
        assert dato(html, "dato-promedio") == "35 min"             # 12 659 / 6 = 2 109.8 s = 35.2 min
        assert grafica(html) == (ETIQUETAS_DE_LA_SEMANA, [0, 0, 60, 0, 0, 30, 20])

    def test_usa_solo_las_sesiones_finalizadas_del_usuario(self, ana, luis, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_finalizada(bd, rutina, segundos=1200)
        sesion_finalizada(bd, correo="luis@correo.com", segundos=7200)
        sesion_de(bd, rutina, "en_curso", duracion_segundos=900)
        sesion_de(bd, None, "preparada")
        html = ana.get("/estadisticas").html
        assert (dato(html, "dato-total"), dato(html, "dato-sesiones"), dato(html, "dato-promedio")) == ("20 min", "1", "20 min")
        assert grafica(html)[1][-1] == 20
        html_de_luis = luis.get("/estadisticas").html
        assert (dato(html_de_luis, "dato-total"), dato(html_de_luis, "dato-sesiones")) == ("2 h 0 min", "1")

    def test_los_cambios_de_una_sesion_nueva_se_ven_al_recargar(self, ana, bd, reloj):
        assert dato(ana.get("/estadisticas").html, "dato-sesiones") == "0"
        sesion_finalizada(bd, segundos=600)
        html = ana.get("/estadisticas").html
        assert (dato(html, "dato-sesiones"), dato(html, "dato-total")) == ("1", "10 min")


# =========================================================================== RF56
class TestRF56TiempoTotal:
    @pytest.mark.parametrize("segundos,esperado", [
        ([0], "0 min"),
        ([59], "0 min"),
        ([60], "1 min"),
        ([2400], "40 min"),
        ([3599], "59 min"),
        ([3600], "1 h 0 min"),
        ([20000, 20000, 5600], "12 h 40 min"),
        ([90, 90], "3 min"),                                  # primero se suma y al final se redondea hacia abajo
        ([1500, 2400, 4500], "2 h 20 min"),
        ([360000], "100 h 0 min"),
    ])
    def test_suma_las_duraciones_y_las_muestra_en_horas_y_minutos(self, ana, bd, reloj, segundos, esperado):
        for s in segundos:
            sesion_finalizada(bd, segundos=s)
        assert dato(ana.get("/estadisticas").html, "dato-total") == esperado

    def test_una_sesion_sin_duracion_cuenta_como_cero(self, ana, bd, reloj):
        sesion_finalizada(bd, segundos=1200)
        sesion_finalizada(bd, segundos=None)
        html = ana.get("/estadisticas").html
        assert (dato(html, "dato-total"), dato(html, "dato-sesiones")) == ("20 min", "2")

    def test_sin_sesiones_muestra_cero_minutos_y_el_mensaje_de_primera_sesion(self, ana):
        html = ana.get("/estadisticas").html
        assert dato(html, "dato-total") == "0 min"
        assert '<p class="vacio-titulo">Aún no tienes sesiones. Completa tu primera sesión de práctica</p>' in html
        assert '<a class="boton" href="/rutinas">Ir a mis rutinas</a>' in html

    def test_con_sesiones_no_muestra_el_mensaje_de_primera_sesion(self, ana, bd, reloj):
        sesion_finalizada(bd)
        html = ana.get("/estadisticas").html
        assert "Completa tu primera sesión de práctica" not in html and "Ir a mis rutinas" not in html

    def test_si_solo_hay_sesiones_sin_terminar_se_muestra_como_si_no_hubiera(self, ana, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_de(bd, rutina, "en_curso")
        html = ana.get("/estadisticas").html
        assert dato(html, "dato-total") == "0 min" and "Completa tu primera sesión de práctica" in html

    def test_el_total_incluye_todo_el_historial_aunque_la_gráfica_solo_muestre_siete_días(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="2026-01-05T16:00:00+00:00", segundos=3600)
        html = ana.get("/estadisticas").html
        assert dato(html, "dato-total") == "1 h 0 min" and sum(grafica(html)[1]) == 0


# =========================================================================== RF57
class TestRF57NumeroDeSesiones:
    def test_cuenta_las_sesiones_finalizadas(self, ana, bd, reloj):
        insertar_en_bloque(bd, 27)
        assert dato(ana.get("/estadisticas").html, "dato-sesiones") == "27"

    def test_sin_sesiones_muestra_cero(self, ana):
        assert dato(ana.get("/estadisticas").html, "dato-sesiones") == "0"

    def test_no_cuenta_las_de_otros_usuarios_ni_las_que_no_terminaron(self, ana, luis, bd, reloj):
        insertar_en_bloque(bd, 3)
        insertar_en_bloque(bd, 5, correo="luis@correo.com")
        insertar_en_bloque(bd, 2, estado="en_curso")
        insertar_en_bloque(bd, 4, estado="preparada")
        assert dato(ana.get("/estadisticas").html, "dato-sesiones") == "3"
        assert dato(luis.get("/estadisticas").html, "dato-sesiones") == "5"

    def test_es_un_numero_entero_sin_formato(self, ana, bd, reloj):
        insertar_en_bloque(bd, 1234)
        assert dato(ana.get("/estadisticas").html, "dato-sesiones") == "1234"


# =========================================================================== RF58
class TestRF58Promedio:
    @pytest.mark.parametrize("segundos,esperado", [
        ([1500, 1800, 1740], "28 min"),                       # 5 040 / 3 = 1 680 s
        ([3900], "1 h 5 min"),
        ([1770, 1770], "30 min"),                             # 29.5 min sube al minuto más cercano
        ([1769], "29 min"),                                   # 29.48 min baja
        ([1799], "30 min"),                                   # 29.98 min: se redondea, no se corta
        ([29], "0 min"),
        ([30], "1 min"),                                      # 0.5 sube
        ([90], "2 min"),                                      # 1.5 sube
        ([0, 0], "0 min"),
        ([3600, 7200], "1 h 30 min"),
        ([100, 200, 400], "4 min"),                           # 233.3 s = 3.9 min
    ])
    def test_media_redondeada_al_minuto_mas_cercano(self, ana, bd, reloj, segundos, esperado):
        for s in segundos:
            sesion_finalizada(bd, segundos=s)
        assert dato(ana.get("/estadisticas").html, "dato-promedio") == esperado

    def test_sin_sesiones_muestra_una_raya_y_no_divide(self, ana):
        html = ana.get("/estadisticas").html
        assert dato(html, "dato-promedio") == "—"
        assert avisos_de_tarjetas(html) == []                 # no hubo ningún error de división

    def test_el_promedio_usa_todas_las_sesiones_no_solo_las_de_la_semana(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="2026-02-01T16:00:00+00:00", segundos=600)
        sesion_finalizada(bd, inicio="2026-11-27T16:00:00+00:00", segundos=1800)
        assert dato(ana.get("/estadisticas").html, "dato-promedio") == "20 min"


# =========================================================================== RF59
class TestRF59Grafica:
    def test_entrega_los_siete_dias_hasta_hoy_y_sus_minutos(self, ana, bd, semana):
        etiquetas, valores = grafica(ana.get("/estadisticas").html)
        assert etiquetas == ETIQUETAS_DE_LA_SEMANA
        assert valores == [0, 0, 60, 0, 0, 30, 20]
        assert len(etiquetas) == len(valores) == 7

    def test_el_titulo_y_el_lienzo(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        assert '<h2 id="titulo-grafica">Minutos por día (últimos 7 días)</h2>' in html
        assert '<section class="tarjeta panel" aria-labelledby="titulo-grafica">' in html
        assert re.search(r'<div class="grafica" id="grafica-contenedor">\s*<canvas id="grafica-minutos" role="img"', html)

    def test_el_lienzo_lleva_un_texto_alternativo_con_los_siete_valores(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        etiqueta = _html.unescape(re.search(r'<canvas[^>]*aria-label="([^"]*)"', html).group(1))
        assert etiqueta == ("Minutos practicados en los últimos 7 días. Sáb 21: 0 min; Dom 22: 0 min; Lun 23: 60 min; "
                            "Mar 24: 0 min; Mié 25: 0 min; Jue 26: 30 min; Vie 27: 20 min")

    def test_un_dia_suma_todas_sus_sesiones_y_se_redondea_hacia_abajo_al_final(self, ana, bd, reloj):
        for hora in (13, 14, 15):
            sesion_finalizada(bd, inicio=f"2026-11-26T{hora}:00:00+00:00", segundos=59)    # 177 s = 2 min y 57 s
        sesion_finalizada(bd, inicio="2026-11-25T13:00:00+00:00", segundos=20)
        sesion_finalizada(bd, inicio="2026-11-25T14:00:00+00:00", segundos=20)
        sesion_finalizada(bd, inicio="2026-11-25T15:00:00+00:00", segundos=20)             # 60 s = 1 min exacto
        etiquetas, valores = grafica(ana.get("/estadisticas").html)
        assert dict(zip(etiquetas, valores)) == {"Sáb 21": 0, "Dom 22": 0, "Lun 23": 0, "Mar 24": 0, "Mié 25": 1,
                                                 "Jue 26": 2, "Vie 27": 0}

    @pytest.mark.parametrize("inicio,dia", [
        ("2026-11-22T05:59:59+00:00", "Sáb 21"),              # 23:59:59 del sábado en México
        ("2026-11-22T06:00:00+00:00", "Dom 22"),              # medianoche en México
        ("2026-11-27T05:59:59+00:00", "Jue 26"),
        ("2026-11-28T05:59:59+00:00", "Vie 27"),              # 23:59:59 del viernes en México (ya es sábado en UTC)
        ("2026-11-27T20:00:00+00:00", "Vie 27"),
    ])
    def test_el_dia_de_cada_sesion_se_cuenta_en_la_zona_horaria_de_mexico(self, ana, bd, reloj, inicio, dia):
        sesion_finalizada(bd, inicio=inicio, segundos=600)
        etiquetas, valores = grafica(ana.get("/estadisticas").html)
        assert valores[etiquetas.index(dia)] == 10 and sum(valores) == 10

    @pytest.mark.parametrize("inicio", [
        "2026-11-21T05:59:59+00:00",                          # 23:59:59 del jueves 20: un día antes de la ventana
        "2026-11-28T06:00:00+00:00",                          # 00:00 del sábado 28: todavía no es hoy
        "2026-10-01T12:00:00+00:00",
        "2025-11-27T16:00:00+00:00",
    ])
    def test_lo_que_cae_fuera_de_los_siete_dias_no_aparece(self, ana, bd, reloj, inicio):
        sesion_finalizada(bd, inicio=inicio, segundos=3000)
        html = ana.get("/estadisticas").html
        assert grafica(html)[1] == [0] * 7
        assert "No practicaste en los últimos 7 días" in html

    def test_la_ventana_se_mueve_con_el_dia_de_hoy_en_mexico(self, ana, bd, reloj):
        reloj.ahora = datetime(2026, 11, 28, 5, 59, 59, tzinfo=UTC)         # todavía viernes 27 en México
        assert grafica(ana.get("/estadisticas").html)[0][-1] == "Vie 27"
        reloj.ahora = datetime(2026, 11, 28, 6, 0, 0, tzinfo=UTC)           # ya es sábado 28
        etiquetas = grafica(ana.get("/estadisticas").html)[0]
        assert etiquetas == ["Dom 22", "Lun 23", "Mar 24", "Mié 25", "Jue 26", "Vie 27", "Sáb 28"]

    def test_la_ventana_cruza_el_cambio_de_mes_y_de_año(self, ana, reloj):
        reloj.ahora = datetime(2027, 1, 3, 18, 0, tzinfo=UTC)
        etiquetas = grafica(ana.get("/estadisticas").html)[0]
        assert etiquetas == ["Lun 28", "Mar 29", "Mié 30", "Jue 31", "Vie 1", "Sáb 2", "Dom 3"]

    def test_sin_practica_reciente_las_siete_barras_valen_cero_y_lo_dice(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="2026-10-01T12:00:00+00:00", segundos=600)
        html = ana.get("/estadisticas").html
        assert grafica(html) == (ETIQUETAS_DE_LA_SEMANA, [0] * 7)
        assert '<p class="grafica-vacia">No practicaste en los últimos 7 días</p>' in html
        assert "Completa tu primera sesión de práctica" not in html         # sí tiene sesiones, solo que viejas

    def test_sin_ninguna_sesion_la_grafica_tambien_se_dibuja_en_ceros(self, ana, reloj):
        html = ana.get("/estadisticas").html
        assert grafica(html) == (ETIQUETAS_DE_LA_SEMANA, [0] * 7)
        assert "No practicaste en los últimos 7 días" in html

    def test_con_practica_reciente_no_muestra_el_aviso_de_sin_practica(self, ana, bd, semana):
        assert "No practicaste en los últimos 7 días" not in ana.get("/estadisticas").html

    def test_una_sesion_de_cero_minutos_cuenta_como_practica_reciente(self, ana, bd, reloj):
        sesion_finalizada(bd, segundos=30)
        html = ana.get("/estadisticas").html
        assert grafica(html)[1] == [0] * 7 and "No practicaste en los últimos 7 días" not in html

    def test_solo_cuenta_las_sesiones_finalizadas_del_usuario(self, ana, luis, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_finalizada(bd, rutina, segundos=600)
        sesion_finalizada(bd, correo="luis@correo.com", segundos=6000)
        sesion_de(bd, rutina, "en_curso", duracion_segundos=1800)
        assert grafica(ana.get("/estadisticas").html)[1][-1] == 10
        assert grafica(luis.get("/estadisticas").html)[1][-1] == 100

    def test_una_sesion_sin_fecha_cuenta_en_las_tarjetas_pero_no_en_la_grafica(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio=None, segundos=1800)
        html = ana.get("/estadisticas").html
        assert (dato(html, "dato-total"), dato(html, "dato-sesiones")) == ("30 min", "1")
        assert grafica(html)[1] == [0] * 7

    def test_una_fecha_ilegible_no_tira_la_pantalla(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="no-es-una-fecha", segundos=1800)
        sesion_finalizada(bd, inicio="2026-11-27T13:00:00+00:00", segundos=600)
        respuesta = ana.get("/estadisticas")
        assert respuesta.estado == 200
        assert (dato(respuesta.html, "dato-total"), grafica(respuesta.html)[1][-1]) == ("40 min", 10)

    def test_entiende_fechas_con_y_sin_milisegundos_y_con_z(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="2026-11-27T13:00:00.123+00:00", segundos=600)
        sesion_finalizada(bd, inicio="2026-11-27T14:00:00+00:00", segundos=600)
        sesion_finalizada(bd, inicio="2026-11-27T15:00:00Z", segundos=600)
        sesion_finalizada(bd, inicio="2026-11-27T15:30:00", segundos=600)                  # sin zona: se toma como UTC
        assert grafica(ana.get("/estadisticas").html)[1][-1] == 40

    def test_el_html_de_respaldo_trae_la_lista_de_texto_y_el_aviso_ocultos(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        assert '<p class="aviso aviso-error" id="grafica-error" role="alert" hidden>No se pudo dibujar la gráfica</p>' in html
        alternativa = re.search(r'<div id="grafica-alternativa" hidden>(.*?)</div>', html, re.S).group(1)
        assert [texto(li) for li in re.findall(r"<li>(.*?)</li>", alternativa)] == [
            "Sáb 21: 0 min", "Dom 22: 0 min", "Lun 23: 60 min", "Mar 24: 0 min", "Mié 25: 0 min", "Jue 26: 30 min",
            "Vie 27: 20 min"]

    def test_sin_javascript_se_ve_el_aviso_y_la_lista(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        sin_js = re.search(r"<noscript>(.*?)</noscript>", html, re.S).group(1)
        assert "No se pudo dibujar la gráfica" in sin_js
        assert len(re.findall(r"<li>", sin_js)) == 7 and "Lun 23: 60 min" in sin_js

    def test_el_contenedor_de_la_grafica_no_esta_oculto_de_inicio(self, ana, bd, semana):
        html = ana.get("/estadisticas").html
        assert '<div class="grafica" id="grafica-contenedor">' in html and 'id="grafica-contenedor" hidden' not in html

    def test_el_servicio_usa_pandas(self):
        assert estadisticas.pd is pd
        assert isinstance(estadisticas.tabla_de([]), pd.DataFrame)


# =========================================================================== errores de RF56 a RF59 (E601 a E604)
class TestErroresDeLasEstadisticas:
    @pytest.mark.parametrize("funcion,codigo,ident", [
        ("total_segundos", "E601", "dato-total"),
        ("cantidad_de_sesiones", "E602", "dato-sesiones"),
        ("promedio_segundos", "E603", "dato-promedio"),
    ])
    def test_una_tarjeta_que_falla_muestra_su_codigo_y_las_demas_siguen(self, ana, bd, semana, monkeypatch, caplog,
                                                                         funcion, codigo, ident):
        monkeypatch.setattr(estadisticas, funcion, lanzar(ZeroDivisionError("division by zero")))
        caplog.set_level(logging.ERROR)
        respuesta = ana.get("/estadisticas")
        assert respuesta.estado == 200
        assert avisos_de_tarjetas(respuesta.html) == [mensaje_de_fallo(codigo)]
        assert dato(respuesta.html, ident) is None
        for otra in {"dato-total", "dato-sesiones", "dato-promedio"} - {ident}:
            assert dato(respuesta.html, otra) is not None, otra
        assert grafica(respuesta.html)[1] == [0, 0, 60, 0, 0, 30, 20]
        assert f"{codigo} | usuario=" in caplog.text and "ZeroDivisionError: division by zero" in caplog.text

    def test_si_falla_la_grafica_muestra_e604_y_las_tarjetas_siguen(self, ana, bd, semana, monkeypatch, caplog):
        monkeypatch.setattr(estadisticas, "minutos_por_dia", lanzar(ValueError("columna inexistente")))
        caplog.set_level(logging.ERROR)
        html = ana.get("/estadisticas").html
        assert avisos_de_tarjetas(html) == [mensaje_de_fallo("E604")]
        assert "<canvas" not in html and "grafica-alternativa" not in html
        assert '<h2 id="titulo-grafica">Minutos por día (últimos 7 días)</h2>' in html
        assert (dato(html, "dato-total"), dato(html, "dato-sesiones"), dato(html, "dato-promedio")) == (
            "3 h 30 min", "6", "35 min")
        assert "E604 | usuario=" in caplog.text and "ValueError: columna inexistente" in caplog.text

    def test_pueden_fallar_los_cuatro_datos_a_la_vez(self, ana, bd, semana, monkeypatch):
        for funcion in ("total_segundos", "cantidad_de_sesiones", "promedio_segundos", "minutos_por_dia"):
            monkeypatch.setattr(estadisticas, funcion, lanzar(RuntimeError("falla")))
        respuesta = ana.get("/estadisticas")
        assert respuesta.estado == 200
        assert avisos_de_tarjetas(respuesta.html) == [mensaje_de_fallo(c) for c in ("E601", "E602", "E603", "E604")]
        assert "<h1>Mis estadísticas</h1>" in respuesta.html and 'href="/historial"' in respuesta.html

    def test_si_no_se_pueden_leer_las_sesiones_toda_la_pantalla_responde_e601(self, ana, bd, semana, caplog):
        bd.tablas_con_fallo.add("sesiones_practica")
        caplog.set_level(logging.ERROR)
        respuesta = ana.get("/estadisticas")
        assert respuesta.estado == 500
        assert mensaje_de_fallo("E601") in respuesta.html
        assert "fallo simulado" not in respuesta.html and "ConnectionError" not in respuesta.html
        assert 'id="dato-total"' not in respuesta.html
        assert "E601 | usuario=" in caplog.text and "ConnectionError" in caplog.text

    def test_el_mensaje_de_error_de_una_tarjeta_no_revela_el_detalle_tecnico(self, ana, bd, semana, monkeypatch):
        monkeypatch.setattr(estadisticas, "total_segundos", lanzar(RuntimeError("password=secreta host=10.0.0.5")))
        html = ana.get("/estadisticas").html
        assert "secreta" not in html and "10.0.0.5" not in html and "RuntimeError" not in html

    def test_el_registro_no_guarda_correos(self, ana, bd, semana, monkeypatch, caplog):
        monkeypatch.setattr(estadisticas, "total_segundos", lanzar(RuntimeError("fallo con ana@correo.com")))
        caplog.set_level(logging.ERROR)
        ana.get("/estadisticas")
        assert "ana@correo.com" not in caplog.text and "[correo]" in caplog.text


# =========================================================================== RF60
class TestRF60Historial:
    def test_muestra_el_titulo_y_una_tarjeta_por_sesion(self, ana, bd, reloj):
        sesion_finalizada(bd, nombre="Escalas", inicio="2026-11-24T00:30:00+00:00", segundos=1500,
                          completados=3, totales=5)
        html = ana.get("/historial").html
        assert "<h1>Historial de práctica</h1>" in html
        assert tarjetas(html) == [{"href": tarjetas(html)[0]["href"], "fecha": "23/11/2026 18:30",
                                   "rutina": "Escalas", "duracion": "25 min", "bloques": "3 de 5 bloques"}]

    def test_la_tarjeta_enlaza_al_detalle_de_su_sesion(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, nombre="Escalas")
        assert tarjetas(ana.get("/historial").html)[0]["href"] == f"/ver_sesion/{sesion['token']}"

    @pytest.mark.parametrize("segundos,esperado", [
        (0, "menos de 1 min"), (59, "menos de 1 min"), (60, "1 min"), (119, "1 min"), (1500, "25 min"),
        (3600, "1 h 0 min"), (3900, "1 h 5 min"), (45600, "12 h 40 min"),
    ])
    def test_la_duracion_de_cada_tarjeta(self, ana, bd, reloj, segundos, esperado):
        sesion_finalizada(bd, segundos=segundos)
        assert tarjetas(ana.get("/historial").html)[0]["duracion"] == esperado

    @pytest.mark.parametrize("completados,totales,esperado", [
        (3, 5, "3 de 5 bloques"), (1, 1, "1 de 1 bloque"), (0, 4, "0 de 4 bloques"), (5, 5, "5 de 5 bloques"),
        (0, 0, "0 de 0 bloques"),
    ])
    def test_los_bloques_completados_de_cada_tarjeta(self, ana, bd, reloj, completados, totales, esperado):
        sesion_finalizada(bd, completados=completados, totales=totales)
        assert tarjetas(ana.get("/historial").html)[0]["bloques"] == esperado

    def test_la_hora_se_muestra_en_la_zona_horaria_de_mexico(self, ana, bd, reloj):
        sesion_finalizada(bd, inicio="2026-12-01T03:05:00+00:00", nombre="Noche")             # 30/11/2026 21:05 en México
        assert tarjetas(ana.get("/historial").html)[0]["fecha"] == "30/11/2026 21:05"

    def test_ordena_de_la_mas_reciente_a_la_mas_antigua_sin_importar_el_orden_de_captura(self, ana, bd, reloj):
        sesion_finalizada(bd, nombre="B", inicio="2026-11-10T16:00:00+00:00")
        sesion_finalizada(bd, nombre="C", inicio="2026-11-20T16:00:00+00:00")
        sesion_finalizada(bd, nombre="A", inicio="2026-11-01T16:00:00+00:00")
        sesion_finalizada(bd, nombre="D", inicio="2026-11-25T16:00:00+00:00")
        assert [t["rutina"] for t in tarjetas(ana.get("/historial").html)] == ["D", "C", "B", "A"]

    def test_con_la_misma_fecha_de_inicio_va_primero_la_de_id_mas_alto(self, ana, bd, reloj):
        for nombre in ("Primera", "Segunda", "Tercera"):
            sesion_finalizada(bd, nombre=nombre, inicio="2026-11-20T16:00:00+00:00")
        assert [t["rutina"] for t in tarjetas(ana.get("/historial").html)] == ["Tercera", "Segunda", "Primera"]

    def test_una_sesion_sin_fecha_va_al_final_y_no_tira_la_pantalla(self, ana, bd, reloj):
        sesion_finalizada(bd, nombre="Sin fecha", inicio=None, segundos=600)
        sesion_finalizada(bd, nombre="Con fecha", inicio="2026-11-20T16:00:00+00:00")
        respuesta = ana.get("/historial")
        assert respuesta.estado == 200
        assert [(t["rutina"], t["fecha"]) for t in tarjetas(respuesta.html)] == [
            ("Con fecha", "20/11/2026 10:00"), ("Sin fecha", "—")]

    def test_solo_muestra_las_sesiones_finalizadas_del_usuario(self, ana, luis, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_finalizada(bd, rutina, nombre="Mía")
        sesion_finalizada(bd, correo="luis@correo.com", nombre="De Luis")
        sesion_de(bd, rutina, "en_curso", nombre_rutina="En curso")
        sesion_de(bd, rutina, "preparada")
        assert [t["rutina"] for t in tarjetas(ana.get("/historial").html)] == ["Mía"]
        assert [t["rutina"] for t in tarjetas(luis.get("/historial").html)] == ["De Luis"]

    def test_el_nombre_se_escapa(self, ana, bd, reloj):
        sesion_finalizada(bd, nombre='<img src=x onerror="alert(1)"> & Cía')
        html = ana.get("/historial").html
        assert "<img src=x" not in html and "&lt;img src=x" in html
        assert tarjetas(html)[0]["rutina"] == '<img src=x onerror="alert(1)"> & Cía'

    def test_la_sesion_de_una_rutina_eliminada_conserva_su_nombre(self, ana, bd, reloj):
        rutina = crear_rutina(bd, nombre="Calentamiento")
        sesion_finalizada(bd, rutina, nombre="Calentamiento")
        assert ana.post(f"/borrar_rutina/{rutina['token']}").estado == 303
        assert [t["rutina"] for t in tarjetas(ana.get("/historial").html)] == ["Calentamiento"]

    # ------------------------------------------------------------------ paginación
    def test_veinte_sesiones_por_pagina_y_la_navegacion_de_la_primera(self, ana, bd, reloj):
        historial_de(bd, 45)
        html = ana.get("/historial").html
        assert [t["rutina"] for t in tarjetas(html)] == [f"Sesión {n:02d}" for n in range(45, 25, -1)]
        assert paginacion(html) == {"anterior": "deshabilitado", "siguiente": "/historial?pagina=2",
                                    "texto": "Página 1 de 3"}

    def test_la_pagina_de_en_medio_tiene_los_dos_enlaces(self, ana, bd, reloj):
        historial_de(bd, 45)
        html = ana.get("/historial?pagina=2").html
        assert [t["rutina"] for t in tarjetas(html)] == [f"Sesión {n:02d}" for n in range(25, 5, -1)]
        assert paginacion(html) == {"anterior": "/historial?pagina=1", "siguiente": "/historial?pagina=3",
                                    "texto": "Página 2 de 3"}

    def test_la_ultima_pagina_trae_el_resto_y_deshabilita_siguiente(self, ana, bd, reloj):
        historial_de(bd, 45)
        html = ana.get("/historial?pagina=3").html
        assert [t["rutina"] for t in tarjetas(html)] == [f"Sesión {n:02d}" for n in range(5, 0, -1)]
        assert paginacion(html) == {"anterior": "/historial?pagina=2", "siguiente": "deshabilitado",
                                    "texto": "Página 3 de 3"}

    @pytest.mark.parametrize("cantidad,paginas,en_la_ultima", [
        (1, 1, 1), (19, 1, 19), (20, 1, 20), (21, 2, 1), (40, 2, 20), (41, 3, 1),
    ])
    def test_cuantas_paginas_hay_segun_el_numero_de_sesiones(self, ana, bd, reloj, cantidad, paginas, en_la_ultima):
        insertar_en_bloque(bd, cantidad)
        primera = ana.get("/historial").html
        assert paginacion(primera)["texto"] == f"Página 1 de {paginas}"
        assert len(tarjetas(primera)) == min(20, cantidad)
        ultima = ana.get(f"/historial?pagina={paginas}").html
        assert len(tarjetas(ultima)) == en_la_ultima
        assert paginacion(ultima)["siguiente"] == "deshabilitado"

    def test_con_una_sola_pagina_los_dos_botones_estan_deshabilitados(self, ana, bd, reloj):
        insertar_en_bloque(bd, 3)
        assert paginacion(ana.get("/historial").html) == {"anterior": "deshabilitado", "siguiente": "deshabilitado",
                                                          "texto": "Página 1 de 1"}

    def test_una_sesion_no_se_repite_ni_se_pierde_entre_paginas(self, ana, bd, reloj):
        historial_de(bd, 45)
        vistas = [t["rutina"] for pagina in (1, 2, 3) for t in tarjetas(ana.get(f"/historial?pagina={pagina}").html)]
        assert sorted(vistas) == [f"Sesión {n:02d}" for n in range(1, 46)]

    @pytest.mark.parametrize("pedida,esperada", [
        ("", 1), ("abc", 1), ("1.5", 1), ("2abc", 1), ("٣", 1), ("²", 1), ("1e3", 1), ("2;DROP TABLE x", 1),
        ("%20", 1),
        ("1", 1), ("2", 2), ("3", 3), ("%202%20", 2), ("0002", 2),
        ("4", 3), ("99", 3), ("0", 3), ("-1", 3), ("-0", 3), ("9" * 18, 3), ("9" * 19, 3), ("9" * 400, 3),
        ("-" + "9" * 30, 3),
    ])
    def test_el_numero_de_pagina_de_la_direccion(self, ana, bd, reloj, pedida, esperada):
        historial_de(bd, 45)
        respuesta = ana.get(f"/historial?pagina={quote(pedida, safe='%')}")
        assert respuesta.estado == 200
        assert paginacion(respuesta.html)["texto"] == f"Página {esperada} de 3"

    def test_sin_el_parametro_pagina_o_vacio(self, ana, bd, reloj):
        historial_de(bd, 45)
        assert paginacion(ana.get("/historial?otra=2").html)["texto"] == "Página 1 de 3"
        assert paginacion(ana.get("/historial?pagina=").html)["texto"] == "Página 1 de 3"

    # ------------------------------------------------------------------ sin sesiones
    def test_sin_sesiones_muestra_el_mensaje_y_el_boton_sin_paginacion(self, ana):
        html = ana.get("/historial").html
        assert '<p class="vacio-titulo">Aún no tienes sesiones registradas</p>' in html
        assert '<a class="boton" href="/rutinas">Ir a mis rutinas</a>' in html
        assert tarjetas(html) == [] and paginacion(html) is None

    def test_sin_sesiones_cualquier_pagina_pedida_muestra_lo_mismo(self, ana):
        for pedida in ("1", "5", "0", "-3", "abc"):
            html = ana.get(f"/historial?pagina={pedida}").html
            assert "Aún no tienes sesiones registradas" in html and paginacion(html) is None

    def test_las_sesiones_sin_terminar_no_cuentan_como_historial(self, ana, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_de(bd, rutina, "en_curso")
        assert "Aún no tienes sesiones registradas" in ana.get("/historial").html

    def test_con_sesiones_no_muestra_el_mensaje_de_vacio(self, ana, bd, reloj):
        sesion_finalizada(bd)
        assert "Aún no tienes sesiones registradas" not in ana.get("/historial").html

    # ------------------------------------------------------------------ error E605
    def test_si_falla_la_lectura_responde_e605(self, ana, bd, reloj, monkeypatch, caplog):
        sesion_finalizada(bd)
        monkeypatch.setattr(ModelSesionesPractica, "obtenerFinalizadas", lanzar(fallo_de_la_base()))
        caplog.set_level(logging.ERROR)
        respuesta = ana.get("/historial")
        assert respuesta.estado == 500 and mensaje_de_fallo("E605") in respuesta.html
        assert "statement timeout" not in respuesta.html
        assert "E605 | usuario=" in caplog.text and "statement timeout" in caplog.text

    def test_si_la_tabla_no_responde_responde_e605(self, ana, bd, reloj):
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = ana.get("/historial")
        assert respuesta.estado == 500 and mensaje_de_fallo("E605") in respuesta.html


# =========================================================================== RF61
class TestRF61DetalleDeSesion:
    @pytest.fixture
    def completa(self, bd, ana, reloj):
        rutina = crear_rutina(bd, nombre="Escalas mayores")
        return sesion_finalizada(bd, rutina, inicio="2026-11-24T00:30:00+00:00", segundos=1500, completados=3,
                                 totales=5, meta="Llegar a 80 bpm", notas="Me costó el cambio de Sol a Do",
                                 nombre="Escalas mayores")

    def test_muestra_el_nombre_de_la_rutina_y_los_siete_datos_en_orden(self, ana, completa):
        html = ana.get(f"/ver_sesion/{completa['token']}").html
        assert '<h1 class="sesion-titulo">Escalas mayores</h1>' in html
        assert detalle(html) == [
            ("Fecha", "23/11/2026"),
            ("Hora de inicio", "18:30"),
            ("Hora de fin", "18:55"),
            ("Duración", "25 min"),
            ("Meta", "Llegar a 80 bpm"),
            ("Bloques completados", "3 de 5"),
            ("Notas", "Me costó el cambio de Sol a Do"),
        ]

    def test_trae_el_boton_volver_al_historial(self, ana, completa):
        html = ana.get(f"/ver_sesion/{completa['token']}").html
        assert '<a class="boton boton-secundario" href="/historial">Volver al historial</a>' in html

    def test_se_abre_desde_la_tarjeta_del_historial_y_se_regresa(self, ana, completa):
        enlace = tarjetas(ana.get("/historial").html)[0]["href"]
        respuesta = ana.get(enlace)
        assert respuesta.estado == 200 and "Escalas mayores" in respuesta.html
        assert ana.get("/historial").estado == 200

    @pytest.mark.parametrize("meta,notas", [(None, None), ("", "")])
    def test_sin_meta_y_sin_notas(self, ana, bd, reloj, meta, notas):
        sesion = sesion_finalizada(bd, meta=meta, notas=notas)
        datos = dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))
        assert (datos["Meta"], datos["Notas"]) == ("Sin meta", "Sin notas")

    def test_solo_la_meta_o_solo_las_notas(self, ana, bd, reloj):
        con_meta = sesion_finalizada(bd, meta="Subir el tempo", notas=None)
        con_notas = sesion_finalizada(bd, meta=None, notas="Salió bien")
        assert [dict(detalle(ana.get(f"/ver_sesion/{s['token']}").html))[campo]
                for s, campo in ((con_meta, "Meta"), (con_meta, "Notas"), (con_notas, "Meta"), (con_notas, "Notas"))] == [
            "Subir el tempo", "Sin notas", "Sin meta", "Salió bien"]

    def test_las_notas_con_varias_lineas_conservan_los_saltos_y_se_escapan(self, ana, bd, reloj):
        notas = "Primera línea\nSegunda línea <b>negrita</b> & más\n\nTercera"
        sesion = sesion_finalizada(bd, notas=notas, meta="Meta <i>x</i>")
        html = ana.get(f"/ver_sesion/{sesion['token']}").html
        assert "<b>negrita</b>" not in html and "&lt;b&gt;negrita&lt;/b&gt;" in html and "<i>x</i>" not in html
        assert re.search(r'<dd class="texto-largo">Primera línea\nSegunda línea', html)
        assert dict(detalle(html))["Notas"] == notas
        assert dict(detalle(html))["Meta"] == "Meta <i>x</i>"

    def test_el_nombre_de_la_rutina_se_escapa(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, nombre="<script>alert(1)</script>")
        html = ana.get(f"/ver_sesion/{sesion['token']}").html
        assert "<script>alert(1)</script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    @pytest.mark.parametrize("segundos,esperado", [(0, "menos de 1 min"), (45, "menos de 1 min"), (60, "1 min"),
                                                   (3900, "1 h 5 min")])
    def test_la_duracion_usa_horas_y_minutos(self, ana, bd, reloj, segundos, esperado):
        sesion = sesion_finalizada(bd, segundos=segundos)
        assert dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))["Duración"] == esperado

    def test_las_horas_se_muestran_en_la_zona_horaria_de_mexico(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, inicio="2026-12-01T03:50:00+00:00", segundos=1200)     # 21:50 del 30/11 en México
        datos = dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))
        assert (datos["Fecha"], datos["Hora de inicio"], datos["Hora de fin"]) == ("30/11/2026", "21:50", "22:10")

    def test_cuando_la_sesion_cruza_la_medianoche_la_fecha_es_la_del_inicio(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, inicio="2026-11-24T05:50:00+00:00", segundos=1200)     # 23:50 del 23/11
        datos = dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))
        assert (datos["Fecha"], datos["Hora de inicio"], datos["Hora de fin"]) == ("23/11/2026", "23:50", "00:10")

    def test_si_falta_alguna_fecha_se_muestra_una_raya(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, inicio=None, segundos=600)
        datos = dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))
        assert (datos["Fecha"], datos["Hora de inicio"], datos["Hora de fin"]) == ("—", "—", "—")

    def test_si_la_rutina_ya_no_existe_se_conserva_su_nombre(self, ana, bd, reloj):
        rutina = crear_rutina(bd, nombre="Rutina vieja")
        sesion = sesion_finalizada(bd, rutina, nombre="Rutina vieja")
        assert ana.post(f"/borrar_rutina/{rutina['token']}").estado == 303
        html = ana.get(f"/ver_sesion/{sesion['token']}").html
        assert '<h1 class="sesion-titulo">Rutina vieja</h1>' in html

    def test_los_bloques_se_muestran_como_completados_de_totales(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, completados=0, totales=0)
        assert dict(detalle(ana.get(f"/ver_sesion/{sesion['token']}").html))["Bloques completados"] == "0 de 0"

    def test_las_notas_largas_usan_la_clase_que_conserva_los_saltos_de_linea(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd, notas="a\nb", meta="m")
        html = ana.get(f"/ver_sesion/{sesion['token']}").html
        assert html.count('<dd class="texto-largo">') == 2                  # meta y notas
        css = (RAIZ / "static" / "css" / "style.css").read_text(encoding="utf-8")
        assert re.search(r"\.dato-sesion dd\.texto-largo\s*\{[^}]*white-space:\s*pre-wrap", css)

    def test_si_falla_la_lectura_responde_e606(self, ana, bd, reloj, monkeypatch, caplog):
        sesion = sesion_finalizada(bd)
        monkeypatch.setattr(ModelSesionesPractica, "buscarSesion", lanzar(fallo_de_la_base()))
        caplog.set_level(logging.ERROR)
        respuesta = ana.get(f"/ver_sesion/{sesion['token']}")
        assert respuesta.estado == 500 and mensaje_de_fallo("E606") in respuesta.html
        assert "E606 | usuario=" in caplog.text and "statement timeout" in caplog.text

    def test_si_la_tabla_no_responde_responde_e606(self, ana, bd, reloj):
        sesion = sesion_finalizada(bd)
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = ana.get(f"/ver_sesion/{sesion['token']}")
        assert respuesta.estado == 500 and mensaje_de_fallo("E606") in respuesta.html

    def test_un_token_alterado_no_cae_en_el_error_general_sino_en_no_encontrado(self, ana, bd, reloj, caplog):
        caplog.set_level(logging.ERROR)
        assert ana.get("/ver_sesion/x:y").estado == 404
        assert "E606" not in caplog.text


# =========================================================================== el servicio estadisticas.py
class TestServicioEstadisticas:
    HOY = date(2026, 11, 27)                              # viernes

    def test_tabla_de_sin_sesiones(self):
        tabla = estadisticas.tabla_de([])
        assert tabla.empty and list(tabla.columns) == ["duracion_segundos", "inicio"]
        assert estadisticas.total_segundos(tabla) == 0 and estadisticas.cantidad_de_sesiones(tabla) == 0
        assert estadisticas.promedio_segundos(tabla) is None

    def test_tabla_de_convierte_la_duracion_a_entero_y_la_fecha_a_la_zona_de_mexico(self):
        tabla = estadisticas.tabla_de([
            {"duracion_segundos": 90, "fecha_inicio": "2026-11-24T00:30:00+00:00"},
            {"duracion_segundos": None, "fecha_inicio": "2026-11-24T00:30:00.250+00:00"},
            {"duracion_segundos": "120", "fecha_inicio": "2026-11-24T00:30:00Z"},
            {"duracion_segundos": 5, "fecha_inicio": "basura"},
            {"duracion_segundos": 5, "fecha_inicio": None},
            {"duracion_segundos": 5},
        ])
        assert list(tabla["duracion_segundos"]) == [90, 0, 120, 5, 5, 5]
        assert str(tabla["duracion_segundos"].dtype) == "int64"
        assert [momento.strftime("%d/%m %H:%M") for momento in tabla["inicio"][:3]] == ["23/11 18:30"] * 3
        assert tabla["inicio"][3:].isna().all()

    def test_calculos_basicos(self):
        tabla = estadisticas.tabla_de([{"duracion_segundos": s, "fecha_inicio": None} for s in (60, 120, 600)])
        assert estadisticas.total_segundos(tabla) == 780
        assert estadisticas.cantidad_de_sesiones(tabla) == 3
        assert estadisticas.promedio_segundos(tabla) == 260.0

    def test_los_calculos_regresan_tipos_de_python(self):
        tabla = estadisticas.tabla_de([{"duracion_segundos": 61, "fecha_inicio": None}])
        assert type(estadisticas.total_segundos(tabla)) is int
        assert type(estadisticas.cantidad_de_sesiones(tabla)) is int
        assert type(estadisticas.promedio_segundos(tabla)) is float

    @pytest.mark.parametrize("segundos,esperado", [(0, "0 min"), (59, "0 min"), (2400, "40 min"), (3600, "1 h 0 min"),
                                                   (45600, "12 h 40 min")])
    def test_texto_total(self, segundos, esperado):
        assert estadisticas.texto_total(segundos) == esperado

    def test_texto_cantidad(self):
        assert [estadisticas.texto_cantidad(n) for n in (0, 1, 27)] == ["0", "1", "27"]

    @pytest.mark.parametrize("segundos,esperado", [(None, "—"), (0.0, "0 min"), (1680.0, "28 min"), (3900.0, "1 h 5 min"),
                                                   (29.9, "0 min"), (30.0, "1 min"), (1769.9, "29 min")])
    def test_texto_promedio(self, segundos, esperado):
        assert estadisticas.texto_promedio(segundos) == esperado

    def test_las_fechas_de_la_grafica_terminan_hoy(self):
        fechas = estadisticas.fechas_de_la_grafica(self.HOY)
        assert fechas[0] == date(2026, 11, 21) and fechas[-1] == self.HOY and len(fechas) == 7
        assert all(b - a == timedelta(days=1) for a, b in zip(fechas, fechas[1:]))

    @pytest.mark.parametrize("dia,esperado", [(date(2026, 11, 23), "Lun 23"), (date(2026, 12, 1), "Mar 1"),
                                              (date(2027, 1, 3), "Dom 3"), (date(2026, 11, 28), "Sáb 28"),
                                              (date(2026, 11, 25), "Mié 25")])
    def test_etiqueta_de_dia(self, dia, esperado):
        assert estadisticas.etiqueta_de_dia(dia) == esperado

    def test_minutos_por_dia_completa_con_ceros(self):
        tabla = estadisticas.tabla_de([{"duracion_segundos": 3000, "fecha_inicio": "2026-11-24T00:30:00+00:00"}])
        resultado = estadisticas.minutos_por_dia(tabla, self.HOY)
        assert resultado.fechas == estadisticas.fechas_de_la_grafica(self.HOY)
        assert resultado.etiquetas == ETIQUETAS_DE_LA_SEMANA
        assert resultado.minutos == [0, 0, 50, 0, 0, 0, 0] and resultado.sesiones == 1 and resultado.hubo_practica

    def test_minutos_por_dia_sin_sesiones(self):
        resultado = estadisticas.minutos_por_dia(estadisticas.tabla_de([]), self.HOY)
        assert resultado.minutos == [0] * 7 and resultado.sesiones == 0 and not resultado.hubo_practica
        assert type(resultado.minutos[0]) is int

    def test_minutos_por_dia_ignora_lo_que_no_tiene_fecha_o_cae_fuera(self):
        tabla = estadisticas.tabla_de([
            {"duracion_segundos": 600, "fecha_inicio": None},
            {"duracion_segundos": 600, "fecha_inicio": "2026-11-20T16:00:00+00:00"},
            {"duracion_segundos": 600, "fecha_inicio": "2026-11-28T16:00:00+00:00"},
            {"duracion_segundos": 600, "fecha_inicio": "2026-11-27T16:00:00+00:00"},
        ])
        resultado = estadisticas.minutos_por_dia(tabla, self.HOY)
        assert resultado.minutos == [0, 0, 0, 0, 0, 0, 10] and resultado.sesiones == 1

    def test_los_valores_de_minutos_son_enteros_de_python_y_serializan_a_json(self):
        tabla = estadisticas.tabla_de([{"duracion_segundos": 125, "fecha_inicio": "2026-11-27T16:00:00+00:00"}])
        resultado = estadisticas.minutos_por_dia(tabla, self.HOY)
        assert json.dumps(resultado.minutos) == "[0, 0, 0, 0, 0, 0, 2]"

    def test_lista_de_textos_y_resumen_para_lectores(self):
        tabla = estadisticas.tabla_de([{"duracion_segundos": 2700, "fecha_inicio": "2026-11-24T00:30:00+00:00"}])
        resultado = estadisticas.minutos_por_dia(tabla, self.HOY)
        assert resultado.lista_de_textos()[2] == "Lun 23: 45 min" and len(resultado.lista_de_textos()) == 7
        assert resultado.resumen_para_lectores().startswith("Minutos practicados en los últimos 7 días. Sáb 21: 0 min; ")
        assert resultado.resumen_para_lectores().endswith("Vie 27: 0 min")

    @pytest.mark.parametrize("cantidad,esperadas", [(0, 1), (1, 1), (19, 1), (20, 1), (21, 2), (40, 2), (41, 3),
                                                    (2350, 118)])
    def test_total_de_paginas(self, cantidad, esperadas):
        assert estadisticas.total_de_paginas(cantidad) == esperadas

    @pytest.mark.parametrize("pedida,total,esperada", [
        (None, 3, 1), ("", 3, 1), (" ", 3, 1), ("abc", 3, 1), ("1.5", 3, 1), ("٣", 3, 1), ("²", 3, 1), ("1e3", 3, 1),
        ("--2", 3, 1), ("+2", 3, 1), ("2 3", 3, 1),
        ("1", 3, 1), ("2", 3, 2), ("3", 3, 3), (" 2 ", 3, 2), (2, 3, 2), ("0002", 3, 2),
        ("4", 3, 3), ("0", 3, 3), ("-1", 3, 3), ("-0", 3, 3), ("9" * 18, 3, 3), ("9" * 19, 3, 3), ("-" + "9" * 30, 3, 3),
        ("1", 1, 1), ("5", 1, 1), ("0", 1, 1),
    ])
    def test_pagina_pedida(self, pedida, total, esperada):
        assert estadisticas.pagina_pedida(pedida, total) == esperada

    def test_constantes_del_requerimiento(self):
        assert estadisticas.DIAS_DE_LA_GRAFICA == 7 and estadisticas.SESIONES_POR_PAGINA == 20
        assert estadisticas.MSG_SIN_SESIONES == "Aún no tienes sesiones. Completa tu primera sesión de práctica"
        assert estadisticas.MSG_SIN_SESIONES_HISTORIAL == "Aún no tienes sesiones registradas"
        assert estadisticas.MSG_SIN_PRACTICA_RECIENTE == "No practicaste en los últimos 7 días"
        assert estadisticas.MSG_GRAFICA_FALLIDA == "No se pudo dibujar la gráfica" and estadisticas.SIN_DATO == "—"


class TestFormatoDeHoy:
    @pytest.mark.parametrize("ahora,fecha,dia", [
        (datetime(2026, 11, 27, 16, 0, tzinfo=UTC), date(2026, 11, 27), 5),
        (datetime(2026, 11, 28, 5, 59, 59, tzinfo=UTC), date(2026, 11, 27), 5),       # todavía viernes en México
        (datetime(2026, 11, 28, 6, 0, 0, tzinfo=UTC), date(2026, 11, 28), 6),         # sábado en México
        (datetime(2026, 11, 29, 5, 59, tzinfo=UTC), date(2026, 11, 28), 6),
        (datetime(2026, 11, 29, 6, 0, tzinfo=UTC), date(2026, 11, 29), 7),
        (datetime(2027, 1, 1, 5, 59, tzinfo=UTC), date(2026, 12, 31), 4),             # cambio de año
    ])
    def test_hoy_local_y_dia_de_hoy_siguen_la_zona_de_mexico(self, reloj, ahora, fecha, dia):
        reloj.ahora = ahora
        assert formato.hoy_local() == fecha and formato.dia_de_hoy() == dia


# =========================================================================== el modelo
class TestModeloObtenerFinalizadas:
    def test_solo_las_finalizadas_del_usuario_de_la_mas_reciente_a_la_mas_antigua(self, ana, luis, bd, reloj):
        rutina = crear_rutina(bd)
        sesion_finalizada(bd, nombre="vieja", inicio="2026-11-01T16:00:00+00:00")
        sesion_finalizada(bd, nombre="nueva", inicio="2026-11-20T16:00:00+00:00")
        sesion_finalizada(bd, correo="luis@correo.com", nombre="ajena")
        sesion_de(bd, rutina, "en_curso", nombre_rutina="en curso")
        sesion_de(bd, rutina, "preparada")
        resultado = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))
        assert [f["nombre_rutina"] for f in resultado] == ["nueva", "vieja"]
        assert all(f["estado"] == "finalizada" and "token" in f for f in resultado)

    def test_un_usuario_sin_sesiones_recibe_una_lista_vacia(self, ana, bd):
        assert ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com")) == []

    def test_las_columnas_pedidas_se_respetan_y_siempre_vienen_el_id_y_la_fecha(self, ana, bd, reloj):
        sesion_finalizada(bd, notas="nota larga", meta="meta")
        fila = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"), "duracion_segundos")[0]
        assert set(fila) == {"id_sesion", "fecha_inicio", "duracion_segundos", "token"}
        fila = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"), "id_sesion, nombre_rutina")[0]
        assert set(fila) == {"id_sesion", "fecha_inicio", "nombre_rutina", "token"}

    def test_las_columnas_de_las_pantallas_no_incluyen_notas_ni_meta(self, ana, bd, reloj):
        sesion_finalizada(bd, notas="nota larga", meta="meta")
        for columnas in (estadisticas.COLUMNAS_ESTADISTICAS, estadisticas.COLUMNAS_HISTORIAL):
            fila = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"), columnas)[0]
            assert "notas_personales" not in fila and "meta" not in fila and "id_usuario" not in fila

    def test_con_asterisco_trae_todas_las_columnas(self, ana, bd, reloj):
        sesion_finalizada(bd, notas="nota larga", meta="meta")
        fila = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))[0]
        assert set(fake_supabase.COLUMNAS["sesiones_practica"]) | {"token"} == set(fila)

    def test_una_columna_inexistente_falla_en_vez_de_ignorarse(self, ana, bd):
        with pytest.raises(APIError):
            ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"), "no_existe")

    def test_pide_las_sesiones_por_lotes_y_las_junta_todas(self, ana, bd, reloj, monkeypatch):
        monkeypatch.setattr(modelo_sesiones, "LOTE", 7)
        insertar_en_bloque(bd, 20)
        bd.consultas.clear()
        resultado = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))
        assert len(resultado) == 20 and len({f["id_sesion"] for f in resultado}) == 20
        assert bd.consultas.count(("select", "sesiones_practica")) == 3            # 7 + 7 + 6

    @pytest.mark.parametrize("cantidad,consultas", [(0, 1), (6, 1), (7, 2), (14, 3), (15, 3)])
    def test_cuantas_consultas_hace_segun_el_tamano_del_lote(self, ana, bd, monkeypatch, cantidad, consultas):
        monkeypatch.setattr(modelo_sesiones, "LOTE", 7)
        insertar_en_bloque(bd, cantidad)
        bd.consultas.clear()
        assert len(ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))) == cantidad
        assert bd.consultas.count(("select", "sesiones_practica")) == consultas

    def test_el_orden_por_fecha_se_aplica_a_todos_los_lotes_juntos(self, ana, bd, monkeypatch):
        monkeypatch.setattr(modelo_sesiones, "LOTE", 4)
        historial_de(bd, 13)
        nombres = [f["nombre_rutina"] for f in ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))]
        assert nombres == [f"Sesión {n:02d}" for n in range(13, 0, -1)]

    def test_con_la_misma_fecha_gana_el_id_mas_alto_y_sin_fecha_va_al_final(self, ana, bd, reloj):
        a = sesion_finalizada(bd, nombre="a", inicio="2026-11-20T16:00:00+00:00")
        b = sesion_finalizada(bd, nombre="b", inicio="2026-11-20T16:00:00+00:00")
        sin = sesion_finalizada(bd, nombre="sin", inicio=None)
        c = sesion_finalizada(bd, nombre="c", inicio="2026-11-21T16:00:00+00:00")
        resultado = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"))
        assert [f["id_sesion"] for f in resultado] == [c["id_sesion"], b["id_sesion"], a["id_sesion"], sin["id_sesion"]]

    def test_con_el_lote_real_trae_mas_de_mil_sesiones(self, ana, bd):
        assert modelo_sesiones.LOTE == 1000
        insertar_en_bloque(bd, 2350)
        bd.consultas.clear()
        resultado = ModelSesionesPractica().obtenerFinalizadas(id_de(bd, "ana@correo.com"), "duracion_segundos")
        assert len(resultado) == 2350 and bd.consultas.count(("select", "sesiones_practica")) == 3

    def test_las_pantallas_cuentan_todas_las_sesiones_aunque_pasen_de_mil(self, ana, bd, reloj):
        insertar_en_bloque(bd, 2350)                                             # 60 s cada una
        estadisticas_html = ana.get("/estadisticas").html
        assert dato(estadisticas_html, "dato-sesiones") == "2350"
        assert dato(estadisticas_html, "dato-total") == "39 h 10 min"
        assert dato(estadisticas_html, "dato-promedio") == "1 min"
        historial_html = ana.get("/historial").html
        assert paginacion(historial_html)["texto"] == "Página 1 de 118" and len(tarjetas(historial_html)) == 20
        assert len(tarjetas(ana.get("/historial?pagina=118").html)) == 10


# =========================================================================== la base de datos falsa (order y range)
class TestFakeOrdenYRango:
    @pytest.fixture
    def tres(self, ana, bd, reloj):
        for nombre, segundos in (("b", 300), ("a", 100), ("c", None), ("d", 200)):
            sesion_finalizada(bd, nombre=nombre, segundos=segundos)
        return bd

    def consulta(self):
        return ModelSesionesPractica().supabase.table("sesiones_practica").select("nombre_rutina,duracion_segundos")

    def nombres(self, consulta):
        return [f["nombre_rutina"] for f in consulta.execute().data]

    def test_order_ascendente_deja_los_nulos_al_final_como_postgresql(self, tres):
        assert self.nombres(self.consulta().order("duracion_segundos")) == ["a", "d", "b", "c"]

    def test_order_descendente_pone_los_nulos_primero_como_postgresql(self, tres):
        assert self.nombres(self.consulta().order("duracion_segundos", desc=True)) == ["c", "b", "d", "a"]

    def test_varios_criterios_se_aplican_en_el_orden_dado(self, tres):
        consulta = self.consulta().order("estado").order("nombre_rutina", desc=True)
        assert self.nombres(consulta) == ["d", "c", "b", "a"]

    def test_range_incluye_los_dos_extremos(self, tres):
        assert self.nombres(self.consulta().order("nombre_rutina").range(1, 2)) == ["b", "c"]
        assert self.nombres(self.consulta().order("nombre_rutina").range(0, 0)) == ["a"]

    def test_range_mas_alla_del_final(self, tres):
        assert self.nombres(self.consulta().order("nombre_rutina").range(2, 9)) == ["c", "d"]
        assert self.nombres(self.consulta().order("nombre_rutina").range(4, 9)) == []

    def test_range_se_aplica_despues_de_ordenar_y_filtrar(self, tres):
        consulta = self.consulta().eq("estado", "finalizada").order("duracion_segundos", desc=True).range(1, 2)
        assert self.nombres(consulta) == ["b", "d"]

    def test_ordenar_por_una_columna_inexistente_falla(self, tres):
        with pytest.raises(APIError):
            self.consulta().order("no_existe").execute()


# =========================================================================== estadisticas.js y el estilo
class TestContratoDelJavaScript:
    @pytest.fixture(scope="class")
    def js(self):
        return (RAIZ / "static" / "js" / "estadisticas.js").read_text(encoding="utf-8")

    @pytest.fixture(scope="class")
    def css(self):
        return (RAIZ / "static" / "css" / "style.css").read_text(encoding="utf-8")

    @pytest.mark.parametrize("pieza", [
        "'grafica-minutos'", "'grafica-contenedor'", "'grafica-error'", "'grafica-alternativa'",
        "'data-etiquetas'", "'data-valores'",                                                 # lo que entrega el servidor
        "type: 'bar'", "label: 'Minutos'", "text: 'Minutos'", "' min'",                      # RF59.3 y RF59.4
        "'--acento'", "'--grafica-barra'", "'--grafica-eje'", "'--grafica-rejilla'",         # colores desde style.css
        "beginAtZero: true", "precision: 0", "mode: 'index'", "intersect: false",
        "animation: false", "!window.Chart", "Array.isArray",                               # sin animación de entrada
        "autoSkip: false", "maxRotation: 0", "getLabelForValue", "split(' ')",               # etiquetas legibles en celular
    ])
    def test_trae_lo_que_pide_el_requerimiento(self, js, pieza):
        assert pieza in js

    def test_si_cambia_el_tema_con_la_pantalla_abierta_la_grafica_se_pinta_de_nuevo(self, js):
        assert "new window.MutationObserver(aplicarColores)" in js and "attributeFilter: ['data-tema']" in js
        funcion = re.search(r"function aplicarColores\(\)\s*\{(.*?)\n  \}", js, re.S).group(1)
        for propiedad in ("datasets[0].backgroundColor = coloresDeBarras(grafica.data.datasets[0].data.length)",
                          "scales.x.ticks.color = colorEjes", "scales.y.ticks.color = colorEjes",
                          "scales.y.title.color = colorEjes", "scales.y.grid.color = variable('--grafica-rejilla')",
                          "grafica.update('none')"):
            assert propiedad in funcion, propiedad

    def test_las_etiquetas_se_parten_en_dos_lineas_solo_en_pantallas_angostas(self, js):
        assert "ANCHO_PARA_UNA_LINEA = 520" in js
        assert "this.chart.width < ANCHO_PARA_UNA_LINEA ? etiqueta.split(' ') : etiqueta" in js

    def test_si_algo_falla_al_dibujar_muestra_la_alternativa(self, js):
        assert re.search(r"try\s*\{\s*dibujar\(\);\s*\}\s*catch\s*\(error\)\s*\{\s*mostrarAlternativa\(\);", js)
        assert re.search(r"function mostrarAlternativa\(\)\s*\{.*?contenedor\.hidden = true.*?"
                         r"mensajeError\.hidden = false.*?alternativa\.hidden = false", js, re.S)

    def test_no_define_colores(self, js):
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", js)

    def test_no_usa_eval_ni_html_en_linea(self, js):
        assert "eval(" not in js and "new Function" not in js and "document.write" not in js
        assert "innerHTML" not in js and "insertAdjacentHTML" not in js

    def test_es_un_script_normal_sin_modulos(self, js):
        assert not re.search(r"^\s*(import|export)\s", js, re.M)
        assert js.rstrip().endswith("})();") and "'use strict'" in js

    def test_chart_js_esta_incluido_en_la_aplicacion_con_su_licencia(self):
        vendor = RAIZ / "static" / "js" / "vendor"
        assert "Chart.js v4" in (vendor / "chart.umd.js").read_text(encoding="utf-8")[:300]
        assert "MIT" in (vendor / "LICENSE-chartjs.txt").read_text(encoding="utf-8")

    def test_los_colores_de_los_ejes_existen_en_el_tema_claro_y_en_el_oscuro(self, css):
        claro = re.search(r"^:root\s*\{(.*?)^\}", css, re.S | re.M).group(1)
        oscuro = re.search(r'^:root\[data-tema="oscuro"\]\s*\{(.*?)^\}', css, re.S | re.M).group(1)
        for bloque in (claro, oscuro):
            assert "--grafica-eje:" in bloque and "--grafica-rejilla:" in bloque

    def test_las_tarjetas_pasan_a_tres_columnas_desde_768_px(self, css):
        assert re.search(r"\.rejilla-datos\s*\{[^}]*display:\s*grid", css)
        assert "repeat(3" not in re.search(r"\.rejilla-datos\s*\{[^}]*\}", css).group(0)     # en celular, una columna
        assert re.search(r"\.rejilla-datos\s*\{\s*grid-template-columns:\s*repeat\(3,", bloque_media(css, "768px"))

    def test_sin_javascript_se_oculta_el_lienzo_vacio(self, css):
        assert re.search(r"@media \(scripting: none\)\s*\{\s*\.grafica\s*\{\s*display:\s*none;\s*\}\s*\}", css)

    def test_la_grafica_tiene_un_alto_fijo_para_que_chart_js_no_crezca(self, css):
        assert re.search(r"\.grafica\s*\{[^}]*position:\s*relative;[^}]*height:\s*16rem", css)
