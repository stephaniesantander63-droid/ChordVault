"""Estilo formal de ChordVault: ojito de la contraseña, tabla de tonalidades del inicio, tono del repertorio y del visor,
paleta (contraste y uso del naranja), tipografías propias, logotipo, ausencia de adornos de juego y barra de reproducción ágil.

Lo que depende de ver la pantalla (cómo luce, el toque en el celular, los cuadros por segundo) se revisó con Chrome
(tests/servidor_demo.py). Aquí está lo que sí se puede asegurar sin navegador: el HTML que entrega el servidor, la hoja de
estilos, los archivos y el JavaScript (este último con tests/ojo_clave.js, que necesita Node y se salta solo si no está instalado).
"""
import colorsys
import html as _html
import json
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

import pytest

from conftest import Navegador
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, catalogos, plantillas

RAIZ = Path(__file__).resolve().parent.parent
AUDIO = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100


# ============================================================================ ayudantes
def leer(relativa: str) -> str:
    return (RAIZ / relativa).read_text(encoding="utf-8")


class Arbol(HTMLParser):
    """Las etiquetas de una página con sus atributos y su padre, y las que quedaron mal cerradas.

    Solo vigila las etiquetas que siempre deben cerrarse (div, section, form...). Las que HTML deja cerrar
    solas (li, p, option) pueden omitir su cierre sin que sea un error.
    """
    SIN_CIERRE = {"input", "meta", "link", "br", "hr", "img", "source", "area", "base", "col", "embed", "wbr"}
    DEBEN_CERRARSE = {"div", "section", "form", "ul", "ol", "a", "button", "span", "main", "header", "nav", "footer",
                      "label", "select", "table", "svg", "details", "summary", "dl", "article", "aside", "fieldset"}

    def __init__(self, texto: str) -> None:
        super().__init__(convert_charrefs=True)
        self.nodos: list[dict] = []
        self.sobrantes: list[str] = []          # cierres que no corresponden a nada abierto
        self.sin_cerrar: list[str] = []         # aperturas que se quedaron sin cierre
        self._pila: list[dict] = []
        self.feed(texto)
        self.close()
        self.sin_cerrar += [n["etiqueta"] for n in self._pila if n["etiqueta"] in self.DEBEN_CERRARSE]

    def handle_starttag(self, etiqueta, atributos):
        nodo = {"etiqueta": etiqueta, "atributos": dict(atributos), "texto": "",
                "padre": self._pila[-1] if self._pila else None}
        self.nodos.append(nodo)
        if etiqueta not in self.SIN_CIERRE:
            self._pila.append(nodo)

    def handle_endtag(self, etiqueta):
        for lugar in range(len(self._pila) - 1, -1, -1):
            if self._pila[lugar]["etiqueta"] == etiqueta:
                self.sin_cerrar += [n["etiqueta"] for n in self._pila[lugar + 1:] if n["etiqueta"] in self.DEBEN_CERRARSE]
                del self._pila[lugar:]
                return
        if etiqueta in self.DEBEN_CERRARSE:
            self.sobrantes.append(etiqueta)

    def handle_data(self, dato):
        for nodo in self._pila:
            nodo["texto"] += dato

    def buscar(self, etiqueta=None, clase=None, **atributos) -> list[dict]:
        encontrados = []
        for nodo in self.nodos:
            if etiqueta and nodo["etiqueta"] != etiqueta:
                continue
            if clase and clase not in (nodo["atributos"].get("class") or "").split():
                continue
            if any(nodo["atributos"].get(nombre.replace("_", "-")) != valor for nombre, valor in atributos.items()):
                continue
            encontrados.append(nodo)
        return encontrados


def cancion(bd, titulo="Wonderwall", tono="Em", correo="ana@correo.com", genero="Rock"):
    """Canción lista, directamente en la base falsa (con su MP3 guardado)."""
    id_usuario = next(u["id_usuario"] for u in bd.filas("usuarios") if u["correo"] == correo)
    modelo = ModelListaCanciones()
    fila = modelo.insertarCancion(id_usuario, titulo, "Oasis", genero, tono, archivos.guardar_audio(id_usuario, AUDIO),
                                  "2026-11-27T16:00:00+00:00")
    modelo.actualizarEstado(fila["id_cancion"], "lista", None)
    return modelo.buscarCancion(fila["id_cancion"], id_usuario)


def cancion_con_partitura(bd, titulo="Wonderwall", tono="Em"):
    """Canción lista con un JSON de partitura válido (el visor la dibuja completa)."""
    fila = cancion(bd, titulo, tono)
    ruta = archivos.ruta_relativa_partitura(fila["id_usuario"], fila["id_cancion"])
    compases = [{"numero": n + 1, "inicio_s": round(n * 2.4, 3), "fin_s": round((n + 1) * 2.4, 3),
                 "notas": [{"claves": ["c/4", "e/4", "g/4"], "duracion": "q"}, {"claves": ["b/4"], "duracion": "qr"},
                           {"claves": ["d/4"], "duracion": "h"}]} for n in range(4)]
    archivos.guardar_json(ruta, {"version": 1, "tempo_bpm": 100, "compas": "4/4", "duracion_segundos": 9.6,
                                 "clave": "sol", "compases": compases})
    ModelListaCanciones().actualizarEstado(fila["id_cancion"], "lista", None, archivo_partitura=ruta,
                                           duracion_segundos=9.6)
    return ModelListaCanciones().buscarCancion(fila["id_cancion"], fila["id_usuario"])


def titulos(texto: str) -> list[str]:
    return [_html.unescape(t) for t in re.findall(r'<strong class="cancion-titulo">(.*?)</strong>', texto)]


@pytest.fixture
def ana(cliente):
    return cliente.entrar()


# ============================================================================ el ojito de la contraseña
CAMPOS_DE_CONTRASENA_SIN_SESION = [("/login", ["password"]), ("/registro", ["password", "confirmar"])]
CAMPOS_DE_CONTRASENA_CON_SESION = [("/cambiar_password", ["actual", "nueva", "confirmar"]),
                                   ("/eliminar_cuenta", ["password"])]


def revisar_ojitos(pagina: str, campos: list[str]) -> None:
    arbol = Arbol(pagina)
    contrasenas = arbol.buscar("input", type="password")
    assert sorted(c["atributos"]["id"] for c in contrasenas) == sorted(campos)
    botones = arbol.buscar("button", clase="ver-clave")
    assert len(botones) == len(campos), "un ojito por cada campo de contraseña, ni uno más"
    for campo in contrasenas:
        identificador = campo["atributos"]["id"]
        atributos = campo["atributos"]
        # No se corrige ni se escribe con mayúscula sola, y el navegador no la guarda como texto normal
        assert "data-clave" in atributos
        assert (atributos.get("autocapitalize"), atributos.get("autocorrect"), atributos.get("spellcheck")) == ("none", "off", "false")
        assert atributos.get("value") == "", "la contraseña nunca vuelve escrita en la página"
        # El ojito está junto al campo, dentro del mismo contenedor
        contenedor = campo["padre"]
        assert "campo-clave" in contenedor["atributos"]["class"].split()
        boton = next(b for b in botones if b["atributos"].get("data-ver-clave") == identificador)
        assert boton["padre"] is contenedor
        ficha = boton["atributos"]
        assert ficha["type"] == "button", "el ojito no envía el formulario"
        assert ficha["aria-controls"] == identificador
        assert ficha["aria-pressed"] == "false" and ficha["aria-label"] == "Mostrar contraseña"
        assert "hidden" in ficha, "sin JavaScript el botón no debe verse (de nada serviría)"
        # Dos dibujos (ojo y ojo tachado), los dos decorativos: el nombre lo da el aria-label del botón
        dibujos = [n for n in arbol.nodos if n["etiqueta"] == "svg" and n["padre"] is boton]
        assert sorted(d["atributos"]["class"] for d in dibujos) == ["icono ver-clave-ojo", "icono ver-clave-tachado"]
        assert all(d["atributos"]["aria-hidden"] == "true" for d in dibujos)
        # La etiqueta del campo sigue apuntando al campo, no al botón
        assert arbol.buscar("label", **{"for": identificador})


class TestOjitoDeLaContrasena:
    @pytest.mark.parametrize("ruta,campos", CAMPOS_DE_CONTRASENA_SIN_SESION)
    def test_cada_contrasena_tiene_su_ojito_antes_de_iniciar_sesion(self, cliente, ruta, campos):
        revisar_ojitos(cliente.get(ruta).html, campos)

    @pytest.mark.parametrize("ruta,campos", CAMPOS_DE_CONTRASENA_CON_SESION)
    def test_cada_contrasena_tiene_su_ojito_con_la_sesion_iniciada(self, ana, ruta, campos):
        revisar_ojitos(ana.get(ruta).html, campos)

    def test_los_demas_campos_no_llevan_ojito(self, cliente):
        arbol = Arbol(cliente.get("/registro").html)
        otros = [c for c in arbol.nodos if c["etiqueta"] in ("input", "select", "textarea")
                 and c["atributos"].get("type") not in ("password", "hidden", "checkbox")]
        assert {c["atributos"].get("name") for c in otros} >= {"nombre", "correo", "instrumento"}
        for campo in otros:
            assert "campo-clave" not in (campo["padre"]["atributos"].get("class") or "").split(), campo["atributos"]
            assert "data-clave" not in campo["atributos"]

    def test_la_contrasena_escrita_no_se_devuelve_en_la_pagina_si_algo_falla(self, cliente):
        """Si el formulario regresa con errores, los campos de contraseña quedan vacíos (y siguen con su ojito)."""
        respuesta = cliente.registrar(password="Clave1234", confirmar="Otra1234")
        assert respuesta.estado == 200
        assert "Clave1234" not in respuesta.html and "Otra1234" not in respuesta.html
        revisar_ojitos(respuesta.html, ["password", "confirmar"])
        fallido = cliente.post("/login", {"correo": "nadie@correo.com", "password": "Secreta99"})
        assert "Secreta99" not in fallido.html
        revisar_ojitos(fallido.html, ["password"])

    @pytest.mark.parametrize("ruta", ["/login", "/registro"])
    def test_el_script_que_maneja_el_ojito_se_carga_en_las_pantallas_con_contrasena(self, cliente, ruta):
        assert re.search(r'<script src="/static/js/script\.js(?:\?[^"]*)?" defer>', cliente.get(ruta).html)

    def test_el_ojito_toca_con_el_dedo_y_tiene_su_estilo(self):
        css = leer("static/css/style.css")
        regla = re.search(r"\n\.ver-clave\s*\{([^}]*)\}", css).group(1)
        assert "width: 44px" in regla and "height: 44px" in regla, "área táctil mínima de 44 px"
        assert re.search(r"\.ver-clave\[aria-pressed=\"true\"\]\s+\.ver-clave-ojo\s*\{\s*display:\s*none", css)
        assert re.search(r"\.ver-clave\[aria-pressed=\"true\"\]\s+\.ver-clave-tachado\s*\{\s*display:\s*block", css)
        assert re.search(r"\n\.ver-clave-tachado\s*\{\s*display:\s*none", css), "empieza mostrando solo el ojo abierto"
        assert re.search(r"\.campo-clave \.entrada\s*\{[^}]*padding-right", css), "el texto no se mete debajo del botón"

    @pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
    def test_el_comportamiento_del_ojito_en_script_js(self):
        """Muestra y oculta, se oculta al enviar y al salir, no recorta la contraseña y respeta los errores."""
        resultado = subprocess.run(["node", str(RAIZ / "tests/ojo_clave.js"), str(RAIZ / "static/js/script.js")],
                                   capture_output=True, text=True, cwd=RAIZ, timeout=60)
        assert resultado.returncode == 0, resultado.stderr or resultado.stdout
        assert "todo en orden" in resultado.stdout


# ============================================================================ HTML bien armado
RUTAS_DEL_USUARIO = ["/index", "/repertorio", "/subir_cancion", "/rutinas", "/crear_rutina", "/planificador",
                      "/estadisticas", "/historial", "/mi_cuenta", "/editar_cuenta", "/cambiar_password",
                      "/eliminar_cuenta"]


class TestHtmlBienArmado:
    """El HTML de las pantallas rediseñadas no deja etiquetas abiertas ni cierres de más (en Templetor es fácil
    equivocarse de sangría, y el navegador lo arregla en silencio de una forma que no es la que se quiso)."""

    @pytest.mark.parametrize("ruta", ["/login", "/registro", "/aviso_privacidad"])
    def test_pantallas_publicas(self, cliente, ruta):
        arbol = Arbol(cliente.get(ruta).html)
        assert arbol.sobrantes == [] and arbol.sin_cerrar == []

    @pytest.mark.parametrize("ruta", RUTAS_DEL_USUARIO)
    def test_pantallas_con_sesion(self, ana, bd, ruta):
        cancion(bd)
        arbol = Arbol(ana.get(ruta).html)
        assert arbol.sobrantes == [] and arbol.sin_cerrar == []

    def test_inicio_con_canciones_repertorio_y_visor(self, ana, bd):
        con_tono = cancion(bd, "Wonderwall", "Em")
        sin_tono = cancion(bd, "Sin tono", "")
        completa = cancion_con_partitura(bd, "Con partitura", "F#m")
        for ruta in ("/index", "/repertorio", f"/ver_cancion/{con_tono['token']}", f"/visor/{con_tono['token']}",
                     f"/ver_cancion/{sin_tono['token']}", f"/visor/{completa['token']}"):
            pagina = ana.get(ruta)
            assert pagina.estado == 200, ruta
            arbol = Arbol(pagina.html)
            assert arbol.sobrantes == [] and arbol.sin_cerrar == [], ruta
        visor = Arbol(ana.get(f"/visor/{completa['token']}").html)
        assert visor.buscar("div", id="visor-app"), "con partitura válida aparece el visor completo"
        secciones = visor.buscar("section", clase="visor")
        assert len(secciones) == 1 and all(n["padre"] is not None for n in visor.buscar("div", id="visor-app"))


# ============================================================================ tonos y tonalidades
QUINTAS_MAYORES = ["C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#", "F"]          # lugar 0 a 11
QUINTAS_MENORES = ["Am", "Em", "Bm", "F#m", "C#m", "G#m", "D#m", "A#m", "Fm", "Cm", "Gm", "Dm"]   # sus relativos


class TestTonos:
    def test_cada_tono_mayor_ocupa_su_lugar_en_el_circulo_de_quintas(self):
        assert [plantillas.posicion_quintas(t) for t in QUINTAS_MAYORES] == list(range(12))

    def test_cada_tono_menor_comparte_lugar_con_su_relativo_mayor(self):
        assert [plantillas.posicion_quintas(t) for t in QUINTAS_MENORES] == list(range(12))

    def test_los_24_tonos_del_catalogo_estan_cubiertos_dos_veces_cada_lugar(self):
        assert sorted(catalogos.TONOS) == sorted(QUINTAS_MAYORES + QUINTAS_MENORES)
        lugares = [plantillas.posicion_quintas(t) for t in catalogos.TONOS]
        assert sorted(lugares) == sorted(list(range(12)) * 2)

    def test_lugares_vecinos_estan_a_una_quinta_de_distancia(self):
        """Do-Sol-Re-La...: de un lugar al siguiente la nota sube siete semitonos (una quinta justa)."""
        notas = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
        raices = [notas[t] for t in QUINTAS_MAYORES]
        for lugar in range(12):
            assert (raices[lugar] + 7) % 12 == raices[(lugar + 1) % 12]

    @pytest.mark.parametrize("tono", ["", None, "H", "Hm", "c", "Cb", "C#m7", "  ", 7, ["C"]])
    def test_lo_que_no_es_un_tono_del_catalogo_no_tiene_lugar(self, tono):
        assert plantillas.posicion_quintas(tono) is None
        assert plantillas.es_tono_menor(tono) is False

    def test_el_modo(self):
        assert plantillas.es_tono_menor("F#m") and plantillas.es_tono_menor("Am")
        assert not plantillas.es_tono_menor("F#") and not plantillas.es_tono_menor("C")

    def test_texto_para_ver_y_nombre_para_escuchar(self):
        assert plantillas.texto_tono("F#m") == "F♯m" and plantillas.texto_tono("G") == "G"
        assert plantillas.texto_tono(None) == ""
        assert plantillas.nombre_tono("F#m") == "F sostenido menor"
        assert plantillas.nombre_tono("C") == "C mayor" and plantillas.nombre_tono("Em") == "E menor"
        assert plantillas.nombre_tono("A#") == "A sostenido mayor"
        assert plantillas.nombre_tono("") == "" and plantillas.nombre_tono("X") == "X"

    def test_nombre_para_leer_en_pantalla(self):
        assert plantillas.nombre_escrito("F#m") == "F♯ menor" and plantillas.nombre_escrito("C") == "C mayor"
        assert plantillas.nombre_escrito("Em") == "E menor" and plantillas.nombre_escrito("A#") == "A♯ mayor"
        assert plantillas.nombre_escrito("") == "" and plantillas.nombre_escrito(None) == ""
        assert plantillas.nombre_escrito("X") == "X"

    def test_las_funciones_de_tono_estan_disponibles_en_las_plantillas(self):
        for nombre in ("texto_tono", "nombre_tono", "es_tono_menor", "logo", "icono"):
            assert nombre in plantillas.GLOBALES, nombre

    def test_ya_no_hay_un_color_distinto_por_tono(self):
        """El rediseño formal quitó los 12 colores: el tono se lee escrito, no se reconoce por su color."""
        assert not hasattr(plantillas, "clase_tono") and "clase_tono" not in plantillas.GLOBALES
        assert not hasattr(plantillas, "circulo_de_tonos")


class TestTonalidades:
    """`plantillas.tonalidades` arma las filas de la tabla del inicio."""

    def test_sin_canciones_no_hay_filas(self):
        assert plantillas.tonalidades({}) == []

    def test_primero_los_mayores_y_luego_los_menores_en_el_orden_de_las_quintas(self):
        filas = plantillas.tonalidades({tono: 1 for tono in catalogos.TONOS})
        assert [fila["tono"] for fila in filas] == QUINTAS_MAYORES + QUINTAS_MENORES
        assert [fila["menor"] for fila in filas] == [False] * 12 + [True] * 12

    def test_cada_fila_trae_cuenta_texto_nombre_y_enlace_al_repertorio(self):
        filas = {f["tono"]: f for f in plantillas.tonalidades({"F#m": 3, "G": 1, "": 4, "Z": 9, "C": 0, "D": -2})}
        assert set(filas) == {"F#m", "G"}, "solo los tonos del catálogo que tienen canciones"
        assert filas["F#m"]["cantidad"] == 3 and filas["F#m"]["texto"] == "F♯m" and filas["F#m"]["nombre"] == "F♯ menor"
        assert filas["F#m"]["ruta"] == "/repertorio?tono=F%23m"
        assert filas["G"]["cantidad"] == 1 and filas["G"]["nombre"] == "G mayor" and filas["G"]["ruta"] == "/repertorio?tono=G"

    @pytest.mark.parametrize("tono", catalogos.TONOS)
    def test_el_enlace_de_cada_tono_filtra_el_repertorio_justo_con_ese_tono(self, ana, bd, tono):
        cancion(bd, "Buscada", tono)
        otro = "G" if tono != "G" else "D"
        cancion(bd, "Otra", otro)
        destino = plantillas.tonalidades({tono: 1})[0]["ruta"]
        assert destino == "/repertorio?tono=" + quote(tono, safe="")
        pagina = ana.get(destino)
        assert pagina.estado == 200 and titulos(pagina.html) == ["Buscada"]


# ============================================================================ pantalla de inicio
def tabla_de_tonalidades(pagina: str) -> list[tuple[str, str | None, int]]:
    """(nombre, enlace, canciones) de cada fila del cuerpo de la tabla de tonalidades."""
    cuerpo = re.search(r"<tbody>(.*?)</tbody>", pagina, re.S).group(1)
    filas = []
    for celda, cantidad in re.findall(r'<th scope="row">(.*?)</th>\s*<td class="num">(\d+)</td>', cuerpo, re.S):
        enlace = re.search(r'<a href="([^"]+)">(.*?)</a>', celda, re.S)
        filas.append((_html.unescape(enlace.group(2)) if enlace else _html.unescape(celda.strip()),
                      enlace.group(1) if enlace else None, int(cantidad)))
    return filas


def total_de_la_tabla(pagina: str) -> int:
    return int(re.search(r'<tfoot>.*?<th scope="row">Total</th>\s*<td class="num">(\d+)</td>', pagina, re.S).group(1))


class TestInicio:
    def test_sin_canciones_el_inicio_invita_a_subir_la_primera(self, ana):
        pagina = ana.get("/index")
        assert pagina.estado == 200 and "Hola, Ana López" in pagina.html
        assert "<table" not in pagina.html, "sin canciones no hay tabla de tonalidades"
        assert "Todavía no tienes canciones" in pagina.html
        assert 'href="/subir_cancion"' in pagina.html

    def test_cada_tonalidad_con_canciones_es_una_fila_con_su_cuenta_y_su_enlace(self, ana, bd):
        cancion(bd, "Wonderwall", "Em")
        cancion(bd, "Creep", "G")
        cancion(bd, "Hey Jude", "F#m")
        cancion(bd, "Otra del mismo", "Em")
        pagina = ana.get("/index").html
        assert tabla_de_tonalidades(pagina) == [("G mayor", "/repertorio?tono=G", 1),
                                                ("E menor", "/repertorio?tono=Em", 2),
                                                ("F♯ menor", "/repertorio?tono=F%23m", 1)]
        assert total_de_la_tabla(pagina) == 4

    def test_las_canciones_sin_tonalidad_van_en_su_propia_fila_y_cuentan_en_el_total(self, ana, bd):
        cancion(bd, "Sin tono", "")
        cancion(bd, "Creep", "G")
        pagina = ana.get("/index").html
        assert tabla_de_tonalidades(pagina) == [("G mayor", "/repertorio?tono=G", 1), ("Sin tonalidad", None, 1)]
        assert total_de_la_tabla(pagina) == 2

    def test_si_ninguna_cancion_tiene_tono_la_tabla_solo_trae_esa_fila(self, ana, bd):
        cancion(bd, "Sin tono", "")
        pagina = ana.get("/index").html
        assert tabla_de_tonalidades(pagina) == [("Sin tonalidad", None, 1)] and total_de_la_tabla(pagina) == 1

    def test_la_tabla_se_lee_bien_con_lector_de_pantalla(self, ana, bd):
        cancion(bd, "Creep", "G")
        pagina = ana.get("/index").html
        arbol = Arbol(pagina)
        assert [n["atributos"].get("scope") for n in arbol.buscar("th")] == ["col", "col", "row", "row"]
        seccion = next(n for n in arbol.buscar("section") if n["atributos"].get("aria-labelledby") == "titulo-tonalidades")
        assert arbol.buscar("h2", id="titulo-tonalidades") and "Repertorio por tonalidad" in pagina
        assert seccion["atributos"]["aria-labelledby"] == "titulo-tonalidades"

    def test_solo_cuenta_las_canciones_del_propio_usuario(self, ana, bd):
        cancion(bd, "De Ana", "G")
        luis = Navegador(ana.app).entrar("Luis Pérez", "luis@correo.com")
        cancion(bd, "De Luis 1", "D", "luis@correo.com")
        cancion(bd, "De Luis 2", "G", "luis@correo.com")
        assert [(f[0], f[2]) for f in tabla_de_tonalidades(ana.get("/index").html)] == [("G mayor", 1)]
        assert [(f[0], f[2]) for f in tabla_de_tonalidades(luis.get("/index").html)] == [("G mayor", 1), ("D mayor", 1)]

    def test_si_falla_la_cuenta_por_tono_el_inicio_se_muestra_igual(self, ana, bd, monkeypatch):
        """La tabla es solo informativa: no debe tumbar la pantalla de inicio."""
        cancion(bd, "Creep", "G")

        def falla(self, id_usuario):
            raise RuntimeError("[Errno 11001] getaddrinfo failed")

        monkeypatch.setattr(ModelListaCanciones, "contarPorTono", falla)
        pagina = ana.get("/index")
        assert pagina.estado == 200 and "Hola, Ana López" in pagina.html and "<table" not in pagina.html

    def test_contar_por_tono_cuenta_cada_tono_y_agrupa_los_vacios(self, ana, bd):
        cancion(bd, "Uno", "G")
        cancion(bd, "Dos", "G")
        cancion(bd, "Tres", "Em")
        cancion(bd, "Cuatro", "")
        id_ana = next(u["id_usuario"] for u in bd.filas("usuarios"))
        assert ModelListaCanciones().contarPorTono(id_ana) == {"G": 2, "Em": 1, "": 1}
        assert ModelListaCanciones().contarPorTono(id_ana + 999) == {}

    def test_la_accion_principal_es_subir_una_cancion(self, ana):
        botones = Arbol(ana.get("/index").html).buscar("a", clase="boton")
        assert [b["atributos"]["href"] for b in botones] == ["/subir_cancion"]
        assert "Subir una canción" in botones[0]["texto"]

    def test_el_inicio_sigue_dando_acceso_a_las_cuatro_secciones(self, ana):
        arbol = Arbol(ana.get("/index").html)
        assert {e["atributos"]["href"] for e in arbol.buscar("a", clase="enlace-fila")} == {
            "/repertorio", "/rutinas", "/estadisticas", "/mi_cuenta"}
        assert len(arbol.buscar("h1")) == 1


# ============================================================================ tono en el repertorio y en el visor
class TestTonoEnRepertorioYVisor:
    def ficha(self, pagina: str, titulo: str):
        arbol = Arbol(pagina)
        tarjeta = next(n for n in arbol.buscar("a", clase="tarjeta-cancion") if titulo in n["texto"])
        ficha = next(n for n in arbol.nodos if n["padre"] is tarjeta and "cancion-tono" in n["atributos"].get("class", "").split())
        return ficha, arbol

    def test_el_tono_va_en_un_recuadro_sin_color_propio(self, ana, bd):
        cancion(bd, "Hey Jude", "F#m")
        cancion(bd, "Creep", "G")
        pagina = ana.get("/repertorio").html
        menor, arbol = self.ficha(pagina, "Hey Jude")
        assert menor["atributos"]["class"].split() == ["cancion-tono"]
        hijos = [n for n in arbol.nodos if n["padre"] is menor]
        assert [h["atributos"]["class"] for h in hijos] == ["solo-lectores", "etiqueta etiqueta-neutra", "cancion-tono-grafico"]
        assert hijos[0]["texto"] == "Tono " and hijos[1]["texto"] == "F#m", "el texto de siempre, para lectores y búsquedas"
        assert hijos[2]["texto"] == "F♯m" and hijos[2]["atributos"]["aria-hidden"] == "true"
        mayor, _ = self.ficha(pagina, "Creep")
        assert mayor["atributos"]["class"].split() == ["cancion-tono"]
        assert not re.search(r"\btono-(?:\d+|menor)\b", pagina), "ninguna clase de color por tono"

    def test_una_cancion_sin_tono_lleva_un_icono_decorativo(self, ana, bd):
        cancion(bd, "Sin tono", "")
        ficha, arbol = self.ficha(ana.get("/repertorio").html, "Sin tono")
        assert ficha["atributos"]["class"].split() == ["cancion-tono", "cancion-sin-tono"]
        assert ficha["atributos"]["aria-hidden"] == "true"
        assert [n["etiqueta"] for n in arbol.nodos if n["padre"] is ficha] == ["svg"]

    def test_el_visor_muestra_el_tono_completo_sin_color_por_tono(self, ana, bd):
        hey = cancion(bd, "Hey Jude", "F#m")
        pagina = ana.get(f"/visor/{hey['token']}").html
        arbol = Arbol(pagina)
        assert arbol.buscar("section", clase="visor")[0]["atributos"]["class"].split() == ["visor"]
        sello = arbol.buscar("span", clase="visor-tono")[0]
        assert sello["atributos"]["role"] == "img" and sello["atributos"]["aria-label"] == "Tono F sostenido menor"
        assert sello["atributos"]["class"].split() == ["visor-tono"] and sello["texto"] == "F♯m"
        assert not re.search(r"\btono-(?:\d+|menor)\b", pagina)

    def test_el_visor_de_una_cancion_sin_tono_no_muestra_sello(self, ana, bd):
        pagina = ana.get(f"/visor/{cancion(bd, 'Sin tono', '')['token']}")
        arbol = Arbol(pagina.html)
        assert arbol.buscar("span", clase="visor-tono") == []
        assert arbol.buscar("section", clase="visor")[0]["atributos"]["class"].split() == ["visor"]


# ============================================================================ colores y estilos
def sin_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def bloque(css: str, selector: str) -> str:
    """Contenido de la primera regla cuyo selector es exactamente `selector`."""
    m = re.search(r"(?:^|\n)" + re.escape(selector) + r"\s*\{", css)
    assert m, f"no hay regla {selector}"
    nivel, i = 1, m.end()
    while nivel:
        nivel += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[m.end():i - 1]


def luminancia(color: str) -> float:
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    canales = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]


def contraste(a: str, b: str) -> float:
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def matiz(color: str) -> float:
    """Matiz del color en grados (0 a 360): ~215 es azul y ~20 es naranja."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hsv(r, g, b)[0] * 360


CLARO, OSCURO = ":root", ':root[data-tema="oscuro"]'

# Texto contra su fondo (4.5:1) en los dos temas
PARES_DE_TEXTO = [
    ("--texto", "--fondo"), ("--texto", "--superficie"), ("--texto", "--superficie-2"),
    ("--texto-suave", "--fondo"), ("--texto-suave", "--superficie"), ("--texto-suave", "--superficie-2"),
    ("--titulo", "--fondo"), ("--titulo", "--superficie"),
    ("--enlace", "--fondo"), ("--enlace", "--superficie"), ("--enlace", "--superficie-2"),
    ("--placeholder", "--superficie"),
    ("--peligro", "--fondo"), ("--peligro", "--superficie"),
    ("--sobre-primario", "--primario"), ("--sobre-acento", "--acento"), ("--sobre-peligro", "--peligro-fondo"),
    ("--encabezado-texto", "--encabezado-fondo"), ("--encabezado-suave", "--encabezado-fondo"),
    ("--exito-texto", "--exito-fondo"), ("--info-texto", "--info-fondo"), ("--error-texto", "--error-fondo"),
    ("--chip-ok-texto", "--chip-ok-fondo"), ("--chip-espera-texto", "--chip-espera-fondo"),
    ("--chip-error-texto", "--chip-error-fondo"),
    ("--partitura-tinta", "--partitura-fondo"),
]
# Lo que no es texto (bordes de campos, foco, marcas) se ve con 3:1
PARES_GRAFICOS = [
    ("--borde-campo", "--superficie"), ("--borde-campo", "--fondo"),
    ("--foco", "--fondo"), ("--foco", "--superficie"),
    ("--acento", "--fondo"), ("--acento", "--superficie"),
    ("--acento-claro", "--encabezado-fondo"),
    ("--partitura-barra", "--partitura-fondo"),
    ("--grafica-barra", "--superficie"), ("--grafica-barra", "--fondo"), ("--acento", "--superficie"),
]


class TestPaleta:
    @pytest.fixture(scope="class")
    def css(self):
        return sin_comentarios(leer("static/css/style.css"))

    @pytest.fixture(scope="class")
    def temas(self, css):
        """Colores (#RRGGBB) de cada tema; el oscuro hereda del claro lo que no redefine."""
        def colores(selector):
            return dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})\b", bloque(css, selector)))
        claro = colores(CLARO)
        return {"claro": claro, "oscuro": {**claro, **colores(OSCURO)}}

    @pytest.mark.parametrize("tema", ["claro", "oscuro"])
    @pytest.mark.parametrize("texto,fondo", PARES_DE_TEXTO)
    def test_todo_texto_se_lee_sobre_su_fondo(self, temas, tema, texto, fondo):
        assert contraste(temas[tema][texto], temas[tema][fondo]) >= 4.5, f"{tema}: {texto} sobre {fondo}"

    @pytest.mark.parametrize("tema", ["claro", "oscuro"])
    @pytest.mark.parametrize("marca,fondo", PARES_GRAFICOS)
    def test_bordes_foco_y_marcas_se_distinguen_del_fondo(self, temas, tema, marca, fondo):
        assert contraste(temas[tema][marca], temas[tema][fondo]) >= 3, f"{tema}: {marca} sobre {fondo}"

    def test_el_azul_marino_une_encabezado_titulos_y_boton_principal(self, temas):
        claro = temas["claro"]
        assert claro["--encabezado-fondo"] == claro["--primario"] == claro["--titulo"]
        assert 205 <= matiz(claro["--primario"]) <= 235, "azul marino"
        assert 200 <= matiz(claro["--enlace"]) <= 225, "los enlaces y el foco son azules"

    @pytest.mark.parametrize("tema", ["claro", "oscuro"])
    def test_el_acento_es_naranja(self, temas, tema):
        assert 12 <= matiz(temas[tema]["--acento"]) <= 35
        assert 12 <= matiz(temas[tema]["--acento-claro"]) <= 35

    def test_el_naranja_solo_marca_la_posicion(self, css):
        """El naranja no es adorno: aparece en lo que dice dónde estás o cuánto llevas (sección activa, avance,
        línea y compás de la partitura, día de hoy) y en la nota del logotipo."""
        permitidos = ("nav-enlace", "logo-nota", ".barra", "resaltado-compas", ".cabezal", "pista-relleno",
                      "dia-hoy", "etiqueta-hoy")
        uso = re.compile(r"var\(--(?:acento|acento-hover|acento-claro|sobre-acento|partitura-barra|partitura-actual)\)")
        usan_el_acento = []
        for regla in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            selector = " ".join(regla.group(1).split())
            if uso.search(regla.group(2)):
                usan_el_acento.append(selector)
                assert any(p in selector for p in permitidos), f"{selector} no debería llevar naranja"
        assert len(usan_el_acento) >= 8, "la prueba debe estar viendo las reglas del naranja"

    def test_la_grafica_va_en_azul_y_solo_el_dia_de_hoy_en_naranja(self):
        js = leer("static/js/estadisticas.js")
        assert "variable('--grafica-barra')" in js and "i === cantidad - 1 ? naranja : azul" in js
        assert "backgroundColor: variable('--acento')" not in js, "no todas las barras llevan naranja"
        assert "animation: false" in js, "la gráfica aparece al instante, sin animación de entrada"

    def test_el_boton_principal_es_azul_y_no_naranja(self, css):
        regla = bloque(css, ".boton")
        assert "background: var(--primario)" in regla and "acento" not in regla

    def test_sin_degradados_ni_sombras_de_adorno_ni_animaciones(self, css):
        assert "gradient(" not in css
        for sombra in re.findall(r"box-shadow:\s*([^;]+);", css):
            sombra = sombra.strip()
            assert sombra in ("none", "var(--sombra-menu)") or sombra.startswith("inset "), f"sombra de adorno: {sombra}"
        for valor in re.findall(r"(?:transition|animation)[\w-]*:\s*([^;]+);", css):
            assert valor.strip().startswith("none"), f"movimiento de adorno: {valor}"
        assert "@keyframes" not in css, "la interfaz responde al instante, sin animaciones"

    def test_las_esquinas_son_discretas(self, css):
        """Superficies con esquinas de 8 px como máximo; solo los círculos (50 %) y los interruptores son redondos."""
        for radio in re.findall(r"border-radius:\s*([^;]+);", css):
            for numero in re.findall(r"(\d+(?:\.\d+)?)px", radio):
                assert float(numero) <= 12, f"esquina de {radio}"
            assert not re.search(r"\b\d{3,}px\b", radio), "nada de botones en forma de píldora"
        assert float(re.search(r"--radio:\s*([\d.]+)px", css).group(1)) <= 8

    def test_los_simbolos_musicales_usan_una_fuente_que_los_tiene(self, css):
        """Las dos fuentes de la interfaz no traen ♯ ni ♭: sin una fuente de símbolos se verían como un cuadrito."""
        for selector in (".cancion-tono", ".cancion-tono-grafico", ".visor-tono"):
            assert "var(--fuente-simbolos)" in bloque(css, selector), selector
        assert "var(--fuente-simbolos)" in bloque(css, ".bloque-marca")

    def test_en_computadora_el_inicio_y_las_estadisticas_usan_columnas(self, css):
        escritorio = css[css.index("@media (min-width: 768px)"):]
        assert re.search(r"\.inicio\s*\{[^}]*grid-template-columns", escritorio)
        assert re.search(r"\.rejilla-datos\s*\{\s*grid-template-columns:\s*repeat\(3,", escritorio)


# ============================================================================ tipografías
FUENTES = {"source-serif-4-latin-wght": ("Source Serif 4 Variable", "LICENSE-source-serif-4.txt"),
           "source-sans-3-latin-wght": ("Source Sans 3 Variable", "LICENSE-source-sans-3.txt")}


class TestTipografias:
    @pytest.fixture(scope="class")
    def css(self):
        return sin_comentarios(leer("static/css/style.css"))

    def test_hay_dos_fuentes_declaradas_con_archivo_woff2_real(self, css):
        reglas = re.findall(r"@font-face\s*\{([^}]*)\}", css)
        assert len(reglas) == 2
        usadas = set()
        for regla in reglas:
            ruta = re.search(r'url\("(/static/fonts/[\w.-]+\.woff2)"\)\s*format\("woff2"\)', regla)
            assert ruta, regla
            archivo = RAIZ / ruta.group(1).lstrip("/")
            assert archivo.is_file() and archivo.read_bytes()[:4] == b"wOF2", archivo
            assert 10_000 < archivo.stat().st_size < 150_000, "una fuente de la web debe ser liviana"
            assert "font-display: swap" in regla, "el texto se ve de inmediato con una fuente del sistema"
            assert re.search(r"font-weight:\s*200 900", regla), "fuente variable: todo el rango de grosores"
            usadas.add(archivo.stem)
        assert usadas == set(FUENTES)

    def test_cada_fuente_va_con_su_licencia(self):
        for archivo, (familia, licencia) in FUENTES.items():
            texto = (RAIZ / "static/fonts" / licencia).read_text(encoding="utf-8")
            assert "SIL OPEN FONT LICENSE Version 1.1" in texto and "Copyright" in texto, licencia
            assert (RAIZ / "static/fonts" / f"{archivo}.woff2").is_file()

    def test_las_fuentes_del_diseno_anterior_ya_no_estan(self, css):
        archivos_de_fuentes = " ".join(p.name.lower() for p in (RAIZ / "static/fonts").iterdir())
        assert "bricolage" not in archivos_de_fuentes and "atkinson" not in archivos_de_fuentes
        assert "bricolage" not in css.lower() and "atkinson" not in css.lower()

    def test_los_nombres_de_familia_coinciden_con_los_que_usa_el_css(self, css):
        declaradas = set(re.findall(r'@font-face\s*\{[^}]*font-family:\s*"([^"]+)"', css))
        assert declaradas == {familia for familia, _ in FUENTES.values()}
        cuerpo = re.search(r"--fuente:\s*([^;]+);", css).group(1)
        titulos_ = re.search(r"--fuente-titulos:\s*([^;]+);", css).group(1)
        assert cuerpo.startswith('"Source Sans 3 Variable"') and "system-ui" in cuerpo
        assert titulos_.startswith('"Source Serif 4 Variable"') and "Georgia" in titulos_ and "serif" in titulos_

    def test_los_titulos_y_los_nombres_de_canciones_llevan_serifas_y_el_resto_no(self, css):
        assert "font-family: var(--fuente-titulos)" in bloque(css, "h1, h2, h3")
        assert "font-family: var(--fuente-titulos)" in bloque(css, ".cancion-titulo")
        assert "font-family: var(--fuente)" in bloque(css, "body")

    def test_todo_se_sirve_desde_el_propio_sitio(self, cliente, css):
        """Sin Google Fonts ni CDN: la política de seguridad solo deja cargar fuentes del propio sitio."""
        assert not re.search(r"url\(\s*[\"']?(?:https?:)?//", css)
        assert "@import" not in css
        politica = cliente.get("/login").cabecera("Content-Security-Policy")
        assert "font-src 'self'" in politica and "http" not in politica

    @pytest.mark.parametrize("archivo", [f"{nombre}.woff2" for nombre in FUENTES])
    def test_el_servidor_entrega_la_fuente_como_woff2(self, archivo, monkeypatch):
        from wsgiref.util import setup_testing_defaults
        from web.httpserver import StaticMiddleware
        monkeypatch.chdir(RAIZ)
        entorno = {"REQUEST_METHOD": "GET", "PATH_INFO": f"/static/fonts/{archivo}"}
        setup_testing_defaults(entorno)
        salida: dict = {}

        def inicio(estado, cabeceras, info=None):
            salida["estado"], salida["cabeceras"] = estado, {k.lower(): v for k, v in cabeceras}

        cuerpo = b"".join(StaticMiddleware(lambda e, i: (i("599 NO", []), [b""])[1])(entorno, inicio))
        assert salida["estado"].startswith("200")
        assert salida["cabeceras"]["content-type"] == "font/woff2"
        assert cuerpo == (RAIZ / "static/fonts" / archivo).read_bytes()

    def test_los_numeros_se_alinean_en_columna(self, css):
        """Cifras tabulares (tnum): los tiempos de práctica y las cantidades quedan uno bajo otro sin bailar."""
        assert "tabular-nums" in bloque(css, ".tabla .num")
        assert len(re.findall(r"font-variant-numeric:\s*tabular-nums", css)) >= 8


# ============================================================================ logotipo
COLOR_FIJO = re.compile(r"#[0-9A-Fa-f]{3,8}\b|\b(?:rgb|hsl)a?\(|(?:fill|stroke)=\"(?!none|currentColor)[a-z]+\"")


def etiqueta(elemento: ET.Element) -> str:
    return elemento.tag.split("}")[-1]


def tamano_png(archivo: str) -> tuple[int, int]:
    datos = (RAIZ / "static/img" / archivo).read_bytes()
    assert datos[:8] == b"\x89PNG\r\n\x1a\n", archivo
    return struct.unpack(">II", datos[16:24])


class TestLogotipo:
    def logo(self, clase="logo") -> ET.Element:
        return ET.fromstring(plantillas.logo(clase))

    def test_es_un_svg_valido_y_decorativo(self):
        raiz = self.logo("logo marca-logo")
        assert etiqueta(raiz) == "svg" and raiz.get("class") == "logo marca-logo"
        assert raiz.get("viewBox") == "0 0 32 32" and raiz.get("aria-hidden") == "true" and raiz.get("focusable") == "false"

    def test_son_cinco_lineas_de_pentagrama_y_una_nota(self):
        raiz = self.logo()
        pauta = [e for e in raiz.iter() if e.get("class") == "logo-pauta"]
        assert len(pauta) == 1 and pauta[0].get("d").count("M") == 5, "las cinco líneas del pentagrama"
        nota = [e for e in raiz.iter() if e.get("class") == "logo-nota"]
        assert len(nota) == 1 and [etiqueta(e) for e in nota[0]] == ["ellipse", "path"], "cabeza y plica"

    def test_los_colores_salen_del_css_para_que_cambien_con_el_tema(self):
        assert not COLOR_FIJO.search(plantillas.logo())
        css = sin_comentarios(leer("static/css/style.css"))
        assert re.search(r"\.logo-pauta\s*\{[^}]*stroke:\s*currentColor", css)
        assert re.search(r"\.logo-nota ellipse\s*\{[^}]*fill:\s*var\(--acento", css)
        assert re.search(r"\.logo-nota path\s*\{[^}]*stroke:\s*var\(--acento", css)

    def test_aparece_en_el_encabezado_y_en_las_pantallas_de_acceso_con_el_nombre_en_texto(self, cliente):
        for ruta, clase in (("/login", "logo auth-logo"), ("/registro", "logo auth-logo")):
            pagina = cliente.get(ruta).html
            assert pagina.count(f'<svg class="{clase}"') == 1, ruta
        cliente.entrar()
        arbol = Arbol(cliente.get("/index").html)
        marca = next(n for n in arbol.buscar("a") if "marca" in (n["atributos"].get("class") or "").split())
        assert "ChordVault" in marca["texto"], "el logo es decorativo: el nombre va escrito"
        assert [n["atributos"]["class"] for n in arbol.nodos if n["etiqueta"] == "svg" and n["padre"] is marca] == ["logo marca-logo"]

    def test_el_logo_estatico_usa_los_mismos_colores_que_la_paleta(self):
        css = sin_comentarios(leer("static/css/style.css"))
        claro = dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})\b", bloque(css, CLARO)))
        marino, naranja = claro["--encabezado-fondo"].upper(), claro["--acento-claro"].upper()
        for nombre in ("logo.svg", "icono-maskable.svg"):
            raiz = ET.fromstring(leer(f"static/img/{nombre}"))
            fondo = next(e for e in raiz.iter() if etiqueta(e) == "rect")
            assert fondo.get("fill").upper() == marino, nombre
            nota = next(e for e in raiz.iter() if etiqueta(e) == "ellipse")
            assert nota.get("fill").upper() == naranja, nombre
            pauta = next(e for e in raiz.iter() if etiqueta(e) == "path" and e.get("d", "").count("M") == 5)
            assert contraste(pauta.get("stroke"), marino) >= 3, "las líneas del pentagrama se ven sobre el azul"

    def test_el_logo_estatico_tiene_nombre_para_lectores_de_pantalla(self):
        raiz = ET.fromstring(leer("static/img/logo.svg"))
        assert raiz.get("role") == "img" and raiz.get("aria-label") == "ChordVault"
        assert any(etiqueta(e) == "title" and e.text == "ChordVault" for e in raiz.iter())

    @pytest.mark.parametrize("archivo,lado", [("icono-180.png", 180), ("icono-192.png", 192), ("icono-512.png", 512),
                                              ("icono-512-maskable.png", 512)])
    def test_los_iconos_de_la_aplicacion_son_png_del_tamano_que_dice_su_nombre(self, archivo, lado):
        assert tamano_png(archivo) == (lado, lado)

    def test_el_manifiesto_y_la_barra_del_celular_usan_el_azul_marino_de_la_marca(self, ana):
        css = sin_comentarios(leer("static/css/style.css"))
        marino = re.search(r"--encabezado-fondo:\s*(#[0-9A-Fa-f]{6})", bloque(css, CLARO)).group(1).upper()
        oscuro = re.search(r"--encabezado-fondo:\s*(#[0-9A-Fa-f]{6})", bloque(css, OSCURO)).group(1).upper()
        manifiesto = json.loads(leer("static/manifest.json"))
        assert manifiesto["theme_color"].upper() == marino and manifiesto["background_color"].upper() == marino
        assert f'<meta name="theme-color" content="{marino}">'.upper() in ana.get("/index").html.upper()
        assert ana.post("/cambiar_tema", {"tema": "oscuro"}, ajax=True).estado == 200
        assert f'<meta name="theme-color" content="{oscuro}">'.upper() in ana.get("/index").html.upper()


# ============================================================================ nada de juego ni de adorno
ADORNOS = re.compile("[\U0001F000-\U0001FAFF☀-♬♰-✒✕-➿←-⇿⬀-⯿]")
PANTALLAS_DE_TEXTO = ["/index", "/repertorio", "/subir_cancion", "/rutinas", "/crear_rutina", "/planificador",
                      "/estadisticas", "/historial", "/mi_cuenta"]


def texto_visible(pagina: str) -> str:
    """Lo que lee una persona: sin <script>, <style> ni etiquetas."""
    sin_codigo = re.sub(r"<(script|style)\b.*?</\1>", " ", pagina, flags=re.S)
    return _html.unescape(re.sub(r"<[^>]+>", " ", sin_codigo))


class TestEstiloFormal:
    """La interfaz se pensó para estudiar un instrumento, no para entretener: sobria, sin adornos de juego."""

    @pytest.mark.parametrize("ruta", PANTALLAS_DE_TEXTO)
    def test_las_pantallas_no_llevan_emojis_ni_flechas_de_adorno(self, ana, bd, ruta):
        cancion(bd)
        assert not ADORNOS.search(texto_visible(ana.get(ruta).html)), ruta

    @pytest.mark.parametrize("ruta", PANTALLAS_DE_TEXTO)
    def test_los_textos_no_gritan(self, ana, bd, ruta):
        cancion(bd)
        texto = texto_visible(ana.get(ruta).html)
        assert "!" not in texto and "¡" not in texto, ruta

    @pytest.mark.parametrize("ruta", ["/login", "/registro"])
    def test_las_pantallas_de_acceso_tampoco(self, cliente, ruta):
        texto = texto_visible(cliente.get(ruta).html)
        assert "!" not in texto and "¡" not in texto and not ADORNOS.search(texto)

    def test_los_mensajes_de_la_conversion_son_sobrios(self):
        for etapa, _porcentaje in catalogos.AVANCE_CONVERSION.values():
            assert "!" not in etapa and "¡" not in etapa, etapa
        for texto, _clase in catalogos.ETIQUETA_ESTADO.values():
            assert "!" not in texto and "¡" not in texto, texto

    @pytest.mark.parametrize("ruta", RUTAS_DEL_USUARIO)
    def test_cada_pantalla_tiene_un_solo_titulo_de_primer_nivel(self, ana, bd, ruta):
        cancion(bd)
        assert len(Arbol(ana.get(ruta).html).buscar("h1")) == 1, ruta

    def test_la_navegacion_tiene_cuatro_secciones_con_nombre_escrito_y_marca_la_actual(self, ana):
        arbol = Arbol(ana.get("/repertorio").html)
        enlaces = arbol.buscar("a", clase="nav-enlace")
        assert [e["atributos"]["href"] for e in enlaces] == ["/index", "/repertorio", "/rutinas", "/estadisticas"]
        assert [e["texto"].strip() for e in enlaces] == ["Inicio", "Repertorio", "Práctica", "Estadísticas"], \
            "cada enlace dice su nombre, no solo un dibujo"
        actuales = [e for e in enlaces if e["atributos"].get("aria-current") == "page"]
        assert len(actuales) == 1 and actuales[0]["atributos"]["href"] == "/repertorio"


# ============================================================================ la barra de reproducción
def cuerpo_de_funcion(js: str, nombre: str) -> str:
    """Texto de `function nombre(...) { ... }` con las llaves bien emparejadas."""
    inicio = js.index(f"function {nombre}(")
    abre = js.index("{", js.index(")", inicio))
    nivel, i = 1, abre + 1
    while nivel:
        nivel += {"{": 1, "}": -1}.get(js[i], 0)
        i += 1
    return js[abre + 1:i - 1]


class TestFluidezDelVisor:
    """La barra de avance y la línea de la partitura se veían trabadas: solo se movían con `timeupdate` (unas 4 veces
    por segundo) y cada paso escribía varias propiedades. Ahora se mueven en cada cuadro de la pantalla y solo con
    `transform`, que no obliga al navegador a recalcular el diseño (medido en Chrome: de ~3.6 a ~58 actualizaciones por
    segundo, sin cuadros perdidos ni siquiera con el procesador 4 veces más lento)."""

    @pytest.fixture(scope="class")
    def js(self):
        return leer("static/js/visor.js")

    @pytest.fixture(scope="class")
    def css(self):
        return sin_comentarios(leer("static/css/style.css"))

    def test_mientras_suena_se_actualiza_en_cada_cuadro_de_la_pantalla(self, js):
        assert "window.requestAnimationFrame(cuadroDeReproduccion)" in js
        assert "cancelAnimationFrame" in js, "el bucle se detiene al pausar, al terminar y al ocultar la pestaña"
        assert "'visibilitychange'" in js
        assert "'timeupdate'" in js, "timeupdate sigue como respaldo si el navegador no entrega cuadros"

    def test_la_linea_y_el_avance_se_mueven_con_transform(self, js, css):
        assert "translate3d(" in js and "scaleX(" in js
        for selector in (".cabezal", ".pista-relleno"):
            assert "will-change: transform" in bloque(css, selector), selector
        assert "transform: scaleX(0)" in bloque(css, ".pista-relleno")
        assert "pointer-events: none" in bloque(css, ".cabezal") and "position: absolute" in bloque(css, ".cabezal")

    def test_en_cada_cuadro_no_se_tocan_propiedades_que_recalculan_el_diseno(self, js):
        for funcion in ("actualizarSeguimiento", "cuadroDeReproduccion"):
            codigo = cuerpo_de_funcion(js, funcion)
            assert not re.search(r"\.style\.(left|right|width|height|margin)\w*\s*=", codigo), funcion
            assert "offsetWidth" not in codigo and "getBoundingClientRect" not in codigo, funcion
            assert "innerHTML" not in codigo and "createElement" not in codigo, funcion

    def test_solo_se_escribe_en_la_pagina_lo_que_cambio(self, js, css):
        for dato in ("estado.valorBarra", "estado.pasoRelleno", "estado.porcentaje", "estado.segundo"):
            assert dato in js, dato
        assert "--avance" not in js and "--avance" not in css, "ya no se reescribe una variable CSS en cada paso"

    def test_al_arrastrar_la_barra_los_saltos_de_audio_se_agrupan(self, js):
        for pieza in ("pointerdown", "pointerup", "pointercancel", "fastSeek", "audio.seeking", "estado.saltoPendiente"):
            assert pieza in js, pieza

    def test_la_barra_se_arrastra_sin_mover_la_pagina(self, css):
        regla = bloque(css, '.pista input[type="range"]')
        assert "touch-action: pan-y" in regla
        assert "height: 44px" in bloque(css, ".pista"), "área táctil de 44 px"

    def test_el_visor_dibuja_la_pista_con_su_relleno_debajo_de_la_barra(self, ana, bd):
        fila = cancion_con_partitura(bd)
        pagina = ana.get(f"/visor/{fila['token']}").html
        arbol = Arbol(pagina)
        pista = arbol.buscar("div", clase="pista")[0]
        riel = arbol.buscar("span", clase="pista-riel")[0]
        relleno = arbol.buscar("span", id="pista-relleno")[0]
        barra = arbol.buscar("input", id="barra-progreso")[0]
        assert riel["padre"] is pista and relleno["padre"] is riel and barra["padre"] is pista
        assert relleno["atributos"]["class"] == "pista-relleno"
        assert riel["atributos"].get("aria-hidden") == "true", "el riel es solo dibujo: la barra real es el input"
        assert '<input type="range" id="barra-progreso" min="0" max="1000" step="1" value="0" disabled>' in pagina


# ============================================================================ menú de la cuenta
class TestMenuDeLaCuenta:
    """El menú del encabezado (Mi cuenta, Tema oscuro, Cerrar sesión) tiene que verse y poder tocarse en el celular.

    Una vez el encabezado tenía overflow:hidden y recortaba el panel: el menú se abría pero no se veía, y sin
    «Cerrar sesión» no había forma de volver a la pantalla de inicio de sesión (revisado en Chrome con 390 px)."""

    def test_el_encabezado_no_recorta_el_panel_del_menu(self):
        css = sin_comentarios(leer("static/css/style.css"))
        assert "overflow" not in bloque(css, ".encabezado"), \
            "el panel del menú cuelga fuera del encabezado: si éste recorta, el menú no se ve"
        assert "position: absolute" in bloque(css, ".menu-panel")

    def test_el_panel_queda_por_encima_del_contenido(self):
        css = sin_comentarios(leer("static/css/style.css"))
        z_panel = int(re.search(r"z-index:\s*(\d+)", bloque(css, ".menu-panel")).group(1))
        z_encabezado = int(re.search(r"z-index:\s*(\d+)", bloque(css, ".encabezado")).group(1))
        assert z_panel > 0 and z_encabezado >= 40
        assert "position: sticky" in bloque(css, ".encabezado")

    def test_con_sesion_el_menu_trae_mi_cuenta_tema_y_cerrar_sesion(self, ana):
        pagina = ana.get("/index").html
        assert 'id="menu-usuario"' in pagina
        assert 'href="/mi_cuenta"' in pagina
        assert "data-interruptor-tema" in pagina
        assert re.search(r'<form action="/cerrar_sesion" method="post"[^>]*>.*?name="csrf".*?Cerrar sesión', pagina, re.S)

    def test_sin_sesion_no_hay_menu_y_la_marca_lleva_al_inicio_de_sesion(self, cliente):
        pagina = cliente.get("/login").html
        assert 'id="menu-usuario"' not in pagina
        assert re.search(r'<a class="marca" href="/login"', pagina)

    def test_cerrar_sesion_desde_el_menu_devuelve_al_inicio_de_sesion(self, ana):
        assert ana.get("/login").ubicacion == "/index", "con la sesión abierta /login no se muestra"
        r = ana.post("/cerrar_sesion")
        assert r.estado == 303 and r.ubicacion == "/login"
        assert ana.get("/login").estado == 200, "ya se puede volver a iniciar sesión"
