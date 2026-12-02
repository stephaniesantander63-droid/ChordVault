"""Módulo 5: práctica, rutinas, bloques, días, planificador y sesión (RF41 a RF55).

Lo que ocurre en el navegador (cronómetro, casillas, diálogos y listas que se actualizan sin recargar) no se puede
ejecutar con pytest. Aquí se comprueba lo que el servidor entrega para que funcione: las pantallas con sus
controles, cada acción con sus validaciones, sus mensajes exactos y sus códigos de error, el aislamiento entre
usuarios y que rutina.js y sesion.js contienen los textos del requerimiento. El comportamiento real en el navegador
se revisó con Chrome (tests/servidor_demo.py).
"""
import copy
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from postgrest.exceptions import APIError

from conftest import Navegador, aviso, error_de
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.models.model_rutina_dias import ModelRutinaDias
from mvc.models.model_rutinas import ModelRutinas
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import formato, practica

RAIZ = Path(__file__).resolve().parent.parent
TABLAS_DE_PRACTICA = ("rutinas", "bloques_rutina", "rutina_dias", "sesiones_practica")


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
    """Reloj controlable: `reloj.ahora` es la hora del servidor y `reloj.avanzar(s)` la mueve."""
    class Reloj:
        ahora = datetime(2026, 11, 27, 16, 0, 0, tzinfo=timezone.utc)      # viernes

        def avanzar(self, segundos: float) -> None:
            self.ahora += timedelta(seconds=segundos)

    r = Reloj()
    monkeypatch.setattr(formato, "ahora_utc", lambda: r.ahora)
    return r


def id_de(bd, correo):
    return next(u["id_usuario"] for u in bd.filas("usuarios") if u["correo"] == correo)


def crear_rutina(bd, correo="ana@correo.com", nombre="Calentamiento", descripcion="", bloques=(), dias=()):
    """Rutina en la base falsa con sus bloques [(nombre, minutos)] y sus días de la semana [1 a 7]."""
    rutina = ModelRutinas().insertarRutina(id_de(bd, correo), nombre, descripcion, "2026-11-27T16:00:00+00:00")
    for nombre_bloque, minutos in bloques:
        ModelBloquesRutina().insertarBloque(rutina["id_rutina"], nombre_bloque, minutos)
    for dia in dias:
        ModelRutinaDias().insertarDia(rutina["id_rutina"], dia)
    return rutina


def sesion_de(bd, rutina, estado="en_curso", correo="ana@correo.com", meta=None, **campos):
    """Sesión de práctica insertada directamente. Si ya inició, lleva `fecha_inicio` (ahora, salvo que se indique)."""
    id_usuario = id_de(bd, correo)
    nueva = ModelSesionesPractica().insertarSesion(id_usuario, rutina["id_rutina"] if rutina else None,
                                                   rutina["nombre"] if rutina else "Rutina eliminada", meta, estado)
    fila = next(f for f in bd.filas("sesiones_practica") if f["id_sesion"] == nueva["id_sesion"])
    if estado != "preparada":
        campos = {"fecha_inicio": formato.ahora_iso_preciso(), **campos}
    fila.update(campos)
    return ModelSesionesPractica().buscarSesion(nueva["id_sesion"], id_usuario)


def filas(bd, tabla, **filtros):
    return [f for f in bd.filas(tabla) if all(f.get(k) == v for k, v in filtros.items())]


def foto(bd):
    """Copia del contenido de las tablas de práctica, para comprobar que una petición no cambió nada."""
    return copy.deepcopy({t: bd.filas(t) for t in TABLAS_DE_PRACTICA})


def bloques_de(bd, rutina):
    return sorted(filas(bd, "bloques_rutina", id_rutina=rutina["id_rutina"]), key=lambda f: f["orden"])


def fallo_de_la_base(codigo="23505", mensaje="duplicate key value violates unique constraint"):
    return APIError({"message": mensaje, "code": codigo, "hint": None, "details": None})


def lanzar(error):
    """Función que siempre levanta `error`; sustituye a un método del modelo con monkeypatch."""
    def funcion(*args, **kwargs):
        raise error
    return funcion


# =========================================================================== acceso
PANTALLAS = ("/crear_rutina", "/rutinas", "/planificador", "/ver_rutina/{t}", "/editar_rutina/{t}",
             "/borrar_rutina/{t}", "/sesion/{t}")
PANTALLAS_CON_TOKEN = tuple(p for p in PANTALLAS if "{t}" in p)
ACCIONES_JSON = ("/agregar_bloque/{t}", "/borrar_bloque/{t}", "/asignar_dia/{t}", "/quitar_dia/{t}",
                 "/guardar_meta/{t}", "/completar_bloque/{t}", "/guardar_nota/{t}", "/finalizar_sesion/{t}")
SOLO_POST = ACCIONES_JSON + ("/iniciar_sesion_practica/{t}",)
TODAS_LAS_ACCIONES = SOLO_POST + ("/crear_rutina", "/editar_rutina/{t}", "/borrar_rutina/{t}")
TOKENS_FALSOS = ("999", "999:firma-falsa", "x", "-1:abc", "1:" + "0" * 64)


class TestAcceso:
    @pytest.mark.parametrize("ruta", PANTALLAS)
    def test_sin_sesion_las_pantallas_mandan_al_login(self, cliente, ruta):
        assert cliente.get(ruta.format(t="1:abc")).ubicacion == "/login"

    @pytest.mark.parametrize("ruta", TODAS_LAS_ACCIONES)
    def test_sin_sesion_las_acciones_mandan_al_login(self, cliente, ruta):
        respuesta = cliente.post(ruta.format(t="1:abc"), {"nombre": "x"}, csrf=False)
        assert respuesta.estado == 303 and respuesta.ubicacion == "/login"

    @pytest.mark.parametrize("ruta", SOLO_POST)
    def test_las_acciones_de_javascript_solo_aceptan_post(self, ana, bd, ruta):
        rutina = crear_rutina(bd)
        respuesta = ana.get(ruta.format(t=rutina["token"]))
        assert respuesta.estado == 405 and "Método no permitido" in respuesta.html

    @pytest.mark.parametrize("ruta", PANTALLAS_CON_TOKEN)
    def test_un_token_alterado_o_inventado_da_no_encontrado_en_pantalla(self, ana, bd, ruta):
        rutina = crear_rutina(bd, bloques=[("Escalas", 10)])
        for falso in TOKENS_FALSOS + (rutina["token"][:-4] + "0000",):
            respuesta = ana.get(ruta.format(t=falso))
            assert respuesta.estado == 404 and "No encontrado" in respuesta.html, (ruta, falso)

    @pytest.mark.parametrize("ruta", ACCIONES_JSON)
    def test_un_token_alterado_o_inventado_da_no_encontrado_en_json(self, ana, bd, ruta):
        rutina = crear_rutina(bd, bloques=[("Escalas", 10)])
        for falso in TOKENS_FALSOS + (rutina["token"][:-4] + "0000",):
            respuesta = ana.post(ruta.format(t=falso), {"nombre": "x", "duracion": "5"}, ajax=True)
            assert respuesta.estado == 404, (ruta, falso)
            assert respuesta.json == {"ok": False, "mensaje": "No encontrado"}
            assert respuesta.cabecera("Content-Type").startswith("application/json")

    @pytest.mark.parametrize("ruta", ("/iniciar_sesion_practica/{t}", "/editar_rutina/{t}", "/borrar_rutina/{t}"))
    def test_un_token_inventado_en_un_formulario_da_no_encontrado(self, ana, bd, ruta):
        crear_rutina(bd)
        assert ana.post(ruta.format(t="999:firma-falsa"), {"nombre": "x"}).estado == 404

    def test_lo_de_otro_usuario_da_no_encontrado_y_no_cambia_nada(self, ana, luis, bd):
        ajena = crear_rutina(bd, "luis@correo.com", "Ajena", "Descripción", [("Escalas", 10), ("Acordes", 20)], [1, 4])
        bloque = ModelBloquesRutina().obtenerBloques(ajena["id_rutina"])[0]
        dia = ModelRutinaDias().obtenerDias(ajena["id_rutina"])[0]
        sesion = sesion_de(bd, ajena, "en_curso", "luis@correo.com", bloques_totales=2)
        antes = foto(bd)

        for ruta in ("/ver_rutina/{t}", "/editar_rutina/{t}", "/borrar_rutina/{t}"):
            respuesta = ana.get(ruta.format(t=ajena["token"]))
            assert respuesta.estado == 404 and "No encontrado" in respuesta.html, ruta
        assert ana.get(f"/sesion/{sesion['token']}").estado == 404
        assert ana.post(f"/editar_rutina/{ajena['token']}", {"nombre": "Mía ahora", "descripcion": ""}).estado == 404
        assert ana.post(f"/borrar_rutina/{ajena['token']}").estado == 404
        assert ana.post(f"/iniciar_sesion_practica/{ajena['token']}").estado == 404

        envios = [
            (f"/agregar_bloque/{ajena['token']}", {"nombre": "Intruso", "duracion": "5"}),
            (f"/asignar_dia/{ajena['token']}", {"dia_semana": "2"}),
            (f"/guardar_meta/{ajena['token']}", {"meta": "Meta ajena"}),
            (f"/borrar_bloque/{bloque['token']}", {}),
            (f"/quitar_dia/{dia['token']}", {}),
            (f"/completar_bloque/{sesion['token']}", {"bloque": bloque["token"], "completado": "1"}),
            (f"/guardar_nota/{sesion['token']}", {"nota": "Nota ajena"}),
            (f"/finalizar_sesion/{sesion['token']}", {}),
        ]
        for ruta, datos in envios:
            respuesta = ana.post(ruta, datos, ajax=True)
            assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}, ruta
        assert foto(bd) == antes

    def test_las_pantallas_privadas_no_se_guardan_en_cache(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("Escalas", 10)])
        sesion = sesion_de(bd, rutina, "en_curso", bloques_totales=1)
        for ruta in ("/crear_rutina", "/rutinas", "/planificador", f"/ver_rutina/{rutina['token']}",
                     f"/editar_rutina/{rutina['token']}", f"/borrar_rutina/{rutina['token']}",
                     f"/sesion/{sesion['token']}"):
            assert ana.get(ruta).cabecera("Cache-Control") == "no-store", ruta

    @pytest.mark.parametrize("ruta", TODAS_LAS_ACCIONES)
    def test_sin_el_token_csrf_las_acciones_responden_400_y_no_cambian_nada(self, ana, bd, ruta):
        rutina = crear_rutina(bd, bloques=[("Escalas", 10)], dias=[2])
        bloque = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]
        dia = ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0]
        sesion = sesion_de(bd, rutina, "en_curso", bloques_totales=1)
        antes = foto(bd)
        token = {"/borrar_bloque/{t}": bloque["token"], "/quitar_dia/{t}": dia["token"]}.get(ruta, None)
        if ruta in ("/completar_bloque/{t}", "/guardar_nota/{t}", "/finalizar_sesion/{t}"):
            token = sesion["token"]
        datos = {"nombre": "Nueva", "duracion": "5", "dia_semana": "3", "meta": "m", "nota": "n",
                 "bloque": bloque["token"], "completado": "1"}
        # Sin campo csrf y con un token equivocado
        for csrf in (False, "token-equivocado"):
            respuesta = ana.post(ruta.format(t=token or rutina["token"]), datos, csrf=csrf)
            assert respuesta.estado == 400
            assert "La solicitud no es válida. Recarga la página e inténtalo de nuevo" in respuesta.html
        # Desde JavaScript la respuesta es JSON
        respuesta = ana.post(ruta.format(t=token or rutina["token"]), datos, csrf=False, ajax=True)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "La solicitud no es válida. Recarga la página e inténtalo de nuevo"}
        assert foto(bd) == antes


# =========================================================================== RF41
class TestRF41CrearRutina:
    def test_muestra_el_formulario(self, ana):
        pagina = ana.get("/crear_rutina")
        assert pagina.estado == 200
        html = pagina.html
        assert "<h1>Nueva rutina</h1>" in html
        assert '<label for="nombre">Nombre de la rutina *</label>' in html
        assert '<label for="descripcion">Descripción (opcional)</label>' in html
        assert 'name="nombre"' in html and 'maxlength="60"' in html
        assert 'name="descripcion"' in html and 'maxlength="200"' in html
        assert '<button type="submit" class="boton">Guardar rutina</button>' in html
        assert re.search(r'<a class="boton boton-secundario" href="/rutinas">Cancelar</a>', html)
        assert re.search(r'<input type="hidden" name="csrf" value="[^"]+">', html)

    def test_crea_la_rutina_y_abre_su_detalle_con_el_aviso(self, ana, bd):
        respuesta = ana.post("/crear_rutina", {"nombre": "Calentamiento", "descripcion": "Dedos sueltos"})
        assert respuesta.estado == 303
        fila = filas(bd, "rutinas")[0]
        assert (fila["nombre"], fila["descripcion"], fila["id_usuario"]) == (
            "Calentamiento", "Dedos sueltos", id_de(bd, "ana@correo.com"))
        assert formato.a_datetime(fila["fecha_creacion"]) is not None
        assert respuesta.ubicacion == f"/ver_rutina/{ModelRutinas().obtenerRutinas(fila['id_usuario'])[0]['token']}"
        detalle = ana.get(respuesta.ubicacion)
        assert aviso(detalle.html) == "Rutina creada. Ahora agrega sus bloques de estudio"
        assert "<h1>Calentamiento</h1>" in detalle.html and "Dedos sueltos" in detalle.html

    def test_la_descripcion_es_opcional_y_se_guarda_vacia_como_nula(self, ana, bd):
        assert ana.post("/crear_rutina", {"nombre": "Sin texto", "descripcion": "   "}).estado == 303
        assert filas(bd, "rutinas")[0]["descripcion"] is None
        assert "Sin descripción" in ana.get("/ver_rutina/" + ModelRutinas().obtenerRutinas(1)[0]["token"]).html

    def test_quita_los_espacios_del_inicio_y_del_final(self, ana, bd):
        ana.post("/crear_rutina", {"nombre": "  Escalas  ", "descripcion": "  Mayores  "})
        assert [(f["nombre"], f["descripcion"]) for f in filas(bd, "rutinas")] == [("Escalas", "Mayores")]

    def test_acepta_los_limites_de_longitud(self, ana, bd):
        assert ana.post("/crear_rutina", {"nombre": "n" * 60, "descripcion": "d" * 200}).estado == 303
        assert ana.post("/crear_rutina", {"nombre": "ñ", "descripcion": ""}).estado == 303
        assert [len(f["nombre"]) for f in filas(bd, "rutinas")] == [60, 1]

    @pytest.mark.parametrize("nombre,mensaje", [
        ("", "El nombre de la rutina es obligatorio"),
        ("     ", "El nombre de la rutina es obligatorio"),
        ("n" * 61, "El nombre no puede tener más de 60 caracteres"),
    ])
    def test_nombre_vacio_o_demasiado_largo(self, ana, bd, nombre, mensaje):
        respuesta = ana.post("/crear_rutina", {"nombre": nombre, "descripcion": "Texto escrito"})
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "nombre") == mensaje
        assert 'aria-invalid="true"' in respuesta.html
        assert ">Texto escrito</textarea>" in respuesta.html                    # se conserva lo que escribió
        assert filas(bd, "rutinas") == []

    def test_descripcion_de_mas_de_200_caracteres(self, ana, bd):
        respuesta = ana.post("/crear_rutina", {"nombre": "Escalas", "descripcion": "d" * 201})
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "descripcion") == "La descripción no puede tener más de 200 caracteres"
        assert 'value="Escalas"' in respuesta.html
        assert filas(bd, "rutinas") == []

    def test_los_dos_errores_se_muestran_a_la_vez(self, ana):
        respuesta = ana.post("/crear_rutina", {"nombre": "", "descripcion": "d" * 201})
        assert error_de(respuesta.html, "nombre") and error_de(respuesta.html, "descripcion")

    @pytest.mark.parametrize("segundo", ["escalas", "ESCALAS", "Escalas", " Escalas "])
    def test_el_nombre_repetido_no_distingue_mayusculas(self, ana, bd, segundo):
        crear_rutina(bd, nombre="Escalas")
        respuesta = ana.post("/crear_rutina", {"nombre": segundo, "descripcion": ""})
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"
        assert len(filas(bd, "rutinas")) == 1

    def test_otro_usuario_si_puede_usar_el_mismo_nombre(self, ana, luis, bd):
        crear_rutina(bd, "luis@correo.com", "Escalas")
        assert ana.post("/crear_rutina", {"nombre": "Escalas", "descripcion": ""}).estado == 303
        assert len(filas(bd, "rutinas")) == 2

    def test_si_la_base_detecta_el_duplicado_primero_muestra_el_mismo_mensaje(self, ana, bd, monkeypatch):
        """Dos envíos casi simultáneos: la revisión previa no ve el duplicado, el índice único sí."""
        monkeypatch.setattr(ModelRutinas, "insertarRutina", lanzar(fallo_de_la_base("23505")))
        respuesta = ana.post("/crear_rutina", {"nombre": "Escalas", "descripcion": "Texto"})
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"
        assert 'value="Escalas"' in respuesta.html

    def test_otro_error_de_la_base_se_trata_como_fallo_tecnico(self, ana, monkeypatch, caplog):
        monkeypatch.setattr(ModelRutinas, "insertarRutina", lanzar(fallo_de_la_base("42501", "permission denied")))
        respuesta = ana.post("/crear_rutina", {"nombre": "Escalas", "descripcion": ""})
        assert respuesta.estado == 500 and "Código: E501" in respuesta.html

    def test_el_texto_con_html_se_escapa(self, ana, bd):
        ana.post("/crear_rutina", {"nombre": "<b>negrita</b>", "descripcion": "<script>alert(1)</script>"})
        token = ModelRutinas().obtenerRutinas(1)[0]["token"]
        for ruta in (f"/ver_rutina/{token}", "/rutinas", f"/editar_rutina/{token}"):
            html = ana.get(ruta).html
            assert "<b>negrita</b>" not in html and "<script>alert(1)</script>" not in html, ruta
        assert "&lt;b&gt;negrita&lt;/b&gt;" in ana.get("/rutinas").html

    def test_fallo_de_la_base_muestra_el_codigo_e501(self, ana, bd, caplog):
        bd.tablas_con_fallo.add("rutinas")
        respuesta = ana.post("/crear_rutina", {"nombre": "Escalas", "descripcion": ""})
        assert respuesta.estado == 500
        assert "No pudimos completar la operación. Código: E501. Inténtalo de nuevo." in respuesta.html
        assert "E501" in caplog.text


# =========================================================================== RF42
class TestRF42Rutinas:
    def test_sin_rutinas_muestra_el_estado_vacio(self, ana):
        pagina = ana.get("/rutinas")
        assert pagina.estado == 200
        assert "<h1>Mis rutinas</h1>" in pagina.html
        assert "Aún no tienes rutinas. Crea la primera" in pagina.html
        assert 'class="lista-rutinas"' not in pagina.html
        assert 'href="/crear_rutina"' in pagina.html

    def test_tiene_los_accesos_a_crear_y_al_planificador(self, ana):
        html = ana.get("/rutinas").html
        assert re.search(r'<a class="boton" href="/crear_rutina">.*?Nueva rutina</a>', html, re.S)
        assert re.search(r'<a class="boton boton-secundario" href="/planificador">Planificador semanal</a>', html)

    def test_marca_practica_en_la_navegacion(self, ana):
        assert re.search(r'<a class="nav-enlace" href="/rutinas" aria-current="page">', ana.get("/rutinas").html)

    def test_cada_tarjeta_trae_bloques_duracion_y_dias(self, ana, bd):
        uno = crear_rutina(bd, nombre="calentamiento", bloques=[("A", 10), ("B", 15), ("C", 20)], dias=[3, 1])
        dos = crear_rutina(bd, nombre="Alfa", bloques=[("Único", 75)], dias=[7])
        tres = crear_rutina(bd, nombre="Zeta")
        html = ana.get("/rutinas").html
        tarjetas = re.findall(r'<a class="tarjeta tarjeta-rutina" href="([^"]+)">\s*<strong class="rutina-nombre">(.*?)</strong>'
                              r'\s*<span class="rutina-datos">(.*?)</span>\s*</a>', html, re.S)
        assert [t[1] for t in tarjetas] == ["Alfa", "calentamiento", "Zeta"]          # por nombre, sin importar mayúsculas
        assert [t[0] for t in tarjetas] == [f"/ver_rutina/{r['token']}" for r in (dos, uno, tres)]
        datos = [re.findall(r'<span class="rutina-dato">(.*?)</span>', t[2]) for t in tarjetas]
        assert datos == [["1 bloque", "1 h 15 min", "Dom"],
                         ["3 bloques", "45 min", "Lun, Mié"],
                         ["0 bloques", "0 min", "Sin días asignados"]]

    def test_solo_muestra_las_rutinas_del_usuario(self, ana, luis, bd):
        crear_rutina(bd, nombre="Mía")
        crear_rutina(bd, "luis@correo.com", "De Luis")
        html = ana.get("/rutinas").html
        assert "Mía" in html and "De Luis" not in html

    def test_la_lista_no_hace_una_consulta_por_rutina(self, ana, bd):
        for n in range(6):
            crear_rutina(bd, nombre=f"Rutina {n}", bloques=[("A", 5)], dias=[1])
        bd.consultas.clear()
        assert ana.get("/rutinas").estado == 200
        selects = [t for op, t in bd.consultas if op == "select"]
        assert selects.count("bloques_rutina") == 1 and selects.count("rutina_dias") == 1

    def test_con_una_sesion_en_curso_ofrece_continuar(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", bloques=[("A", 5)])
        sesion = sesion_de(bd, rutina, "en_curso", bloques_totales=1)
        html = ana.get("/rutinas").html
        assert re.search(r'<div class="aviso aviso-info aviso-sesion" role="status">\s*<span>Tienes una sesión en curso: Escalas</span>'
                         rf'\s*<a class="boton boton-chico" href="/sesion/{re.escape(sesion["token"])}">Continuar</a>', html)

    @pytest.mark.parametrize("estado", ["preparada", "finalizada"])
    def test_sin_sesion_en_curso_no_muestra_el_aviso(self, ana, bd, estado):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion_de(bd, rutina, estado, duracion_segundos=60, bloques_completados=1, bloques_totales=1)
        assert "Tienes una sesión en curso" not in ana.get("/rutinas").html

    def test_la_sesion_en_curso_de_otro_usuario_no_aparece(self, ana, luis, bd):
        sesion_de(bd, crear_rutina(bd, "luis@correo.com", "Ajena", bloques=[("A", 5)]), "en_curso", "luis@correo.com")
        assert "Tienes una sesión en curso" not in ana.get("/rutinas").html

    def test_fallo_de_la_base_muestra_el_codigo_e502(self, ana, bd, caplog):
        bd.tablas_con_fallo.add("rutinas")
        respuesta = ana.get("/rutinas")
        assert respuesta.estado == 500 and "Código: E502" in respuesta.html
        assert "E502" in caplog.text


# =========================================================================== RF43
class TestRF43VerRutina:
    def test_muestra_nombre_descripcion_duracion_bloques_y_dias(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Calentamiento y escalas", descripcion="Dedos sueltos",
                              bloques=[("Calentamiento de dedos", 10), ("Escalas pentatónicas", 15)], dias=[5, 1])
        html = ana.get(f"/ver_rutina/{rutina['token']}").html
        assert "<h1>Calentamiento y escalas</h1>" in html
        assert '<p class="rutina-descripcion">Dedos sueltos</p>' in html
        assert '<strong id="duracion-total">25 min</strong>' in html
        nombres = re.findall(r'<strong class="bloque-nombre">(.*?)</strong>\s*<span class="bloque-duracion">(.*?)</span>', html)
        assert nombres == [("Calentamiento de dedos", "10 min"), ("Escalas pentatónicas", "15 min")]
        assert '<ol class="lista-bloques">' in html
        assert re.findall(r'<span class="dia-nombre">(.*?)</span>', html) == ["Lunes", "Viernes"]
        for texto in ("Bloques de estudio", "Días de práctica", "Sesión de práctica", "Agregar bloque"):
            assert texto in html

    def test_los_bloques_salen_en_su_orden(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("Primero", 5), ("Segundo", 5), ("Tercero", 5)])
        fila = filas(bd, "bloques_rutina", nombre="Primero")[0]
        fila["orden"] = 9                                              # el orden manda, no el id
        html = ana.get(f"/ver_rutina/{rutina['token']}").html
        assert re.findall(r'<strong class="bloque-nombre">(.*?)</strong>', html) == ["Segundo", "Tercero", "Primero"]

    def test_la_duracion_total_pasa_a_horas_y_minutos(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 60), ("B", 15)])
        assert '<strong id="duracion-total">1 h 15 min</strong>' in ana.get(f"/ver_rutina/{rutina['token']}").html

    def test_sin_descripcion_dice_sin_descripcion(self, ana, bd):
        rutina = crear_rutina(bd, descripcion="")
        assert '<p class="rutina-descripcion">Sin descripción</p>' in ana.get(f"/ver_rutina/{rutina['token']}").html

    def test_sin_bloques_ni_dias_muestra_los_mensajes_y_deshabilita_iniciar(self, ana, bd):
        rutina = crear_rutina(bd)
        html = ana.get(f"/ver_rutina/{rutina['token']}").html
        assert "Esta rutina aún no tiene bloques. Agrega el primero" in html
        assert "Esta rutina aún no está asignada a ningún día" in html
        assert '<strong id="duracion-total">0 min</strong>' in html
        boton = re.search(r'<button type="submit"[^>]*id="btn-iniciar"[^>]*>(.*?)</button>', html, re.S)
        assert boton and "disabled" in boton.group(0) and 'aria-disabled="true"' in boton.group(0)
        assert boton.group(1) == "Agrega al menos un bloque para iniciar"

    def test_con_bloques_el_boton_de_iniciar_esta_activo(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        html = ana.get(f"/ver_rutina/{rutina['token']}").html
        boton = re.search(r'<button type="submit"[^>]*id="btn-iniciar"[^>]*>(.*?)</button>', html, re.S)
        assert boton and "disabled" not in boton.group(0)
        assert boton.group(1) == "Iniciar sesión de práctica"
        assert 'data-texto-activo="Iniciar sesión de práctica"' in html
        assert 'data-texto-inactivo="Agrega al menos un bloque para iniciar"' in html

    def test_trae_los_datos_que_usa_rutina_js(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("Escalas <b>", 10)])
        token = rutina["token"]
        html = ana.get(f"/ver_rutina/{token}").html
        assert f'id="rutina-app" data-url-agregar-bloque="/agregar_bloque/{token}"' in html
        assert f'data-url-asignar-dia="/asignar_dia/{token}"' in html
        assert f'data-url-meta="/guardar_meta/{token}"' in html
        assert 'data-max-bloques="20"' in html
        assert '<script src="/static/js/rutina.js' in html
        fila = re.search(r'<li class="fila-bloque" data-token="([^"]+)" data-nombre="([^"]*)" data-minutos="(\d+)">', html)
        assert fila and fila.group(2) == "Escalas &lt;b&gt;" and fila.group(3) == "10"
        assert "data-borrar-bloque" in html

    def test_el_formulario_de_bloque_empieza_oculto_con_sus_campos(self, ana, bd):
        html = ana.get(f"/ver_rutina/{crear_rutina(bd)['token']}").html
        form = re.search(r'<form id="form-bloque"[^>]*>', html).group(0)
        assert "hidden" in form and "novalidate" in form
        assert 'id="btn-agregar-bloque"' in html and 'aria-expanded="false"' in html
        assert re.search(r'<input id="duracion" name="duracion"[^>]*inputmode="numeric"', html)
        assert re.search(r'<input id="nombre" name="nombre"[^>]*maxlength="60"', html)

    def test_el_selector_de_dias_trae_los_siete_dias(self, ana, bd):
        html = ana.get(f"/ver_rutina/{crear_rutina(bd)['token']}").html
        assert re.findall(r'<option value="(\d*)"[^>]*>(.*?)</option>', html[html.index('id="dia_semana"'):]) == [
            ("", "Selecciona un día"), ("1", "Lunes"), ("2", "Martes"), ("3", "Miércoles"), ("4", "Jueves"),
            ("5", "Viernes"), ("6", "Sábado"), ("7", "Domingo")]

    def test_la_meta_guardada_aparece_en_el_campo(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion_de(bd, rutina, "preparada", meta='Tocar a 80 "BPM"')
        html = ana.get(f"/ver_rutina/{rutina['token']}").html
        assert '<input id="meta" name="meta" type="text" value="Tocar a 80 &quot;BPM&quot;"' in html

    def test_solo_la_meta_de_la_sesion_preparada_prellena_el_campo(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion_de(bd, rutina, "finalizada", meta="Meta vieja", duracion_segundos=60, bloques_completados=1, bloques_totales=1)
        assert 'name="meta" type="text" value=""' in ana.get(f"/ver_rutina/{rutina['token']}").html

    def test_trae_los_accesos_de_editar_eliminar_y_volver(self, ana, bd):
        token = crear_rutina(bd)["token"]
        html = ana.get(f"/ver_rutina/{token}").html
        assert re.search(rf'<a class="boton boton-secundario" href="/editar_rutina/{re.escape(token)}">.*?Editar rutina</a>', html, re.S)
        assert re.search(rf'<a class="boton boton-peligro-borde" href="/borrar_rutina/{re.escape(token)}">.*?Eliminar rutina</a>', html, re.S)
        assert '<a class="boton boton-secundario" href="/rutinas">Volver a mis rutinas</a>' in html

    def test_trae_el_dialogo_de_confirmacion_de_bloques(self, ana, bd):
        html = ana.get(f"/ver_rutina/{crear_rutina(bd)['token']}").html
        assert '<dialog class="dialogo" id="dialogo-borrar-bloque"' in html
        assert 'id="dialogo-confirmar"' in html and 'id="dialogo-cancelar"' in html

    def test_fallo_de_la_base_muestra_el_codigo_e503(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("bloques_rutina")
        respuesta = ana.get(f"/ver_rutina/{rutina['token']}")
        assert respuesta.estado == 500 and "Código: E503" in respuesta.html
        assert "E503" in caplog.text


# =========================================================================== RF44
class TestRF44EditarRutina:
    def test_muestra_el_formulario_con_los_datos_actuales(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", descripcion="Mayores y menores")
        html = ana.get(f"/editar_rutina/{rutina['token']}").html
        assert "<h1>Editar rutina</h1>" in html
        assert 'value="Escalas"' in html and ">Mayores y menores</textarea>" in html
        assert '<button type="submit" class="boton">Guardar cambios</button>' in html
        assert f'<a class="boton boton-secundario" href="/ver_rutina/{rutina["token"]}">Cancelar</a>' in html
        assert f'action="/editar_rutina/{rutina["token"]}"' in html

    def test_actualiza_la_rutina_y_regresa_al_detalle_con_el_aviso(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", descripcion="Vieja")
        respuesta = ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": " Arpegios ", "descripcion": " Nueva "})
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/ver_rutina/{rutina['token']}"
        fila = filas(bd, "rutinas")[0]
        assert (fila["nombre"], fila["descripcion"]) == ("Arpegios", "Nueva")
        assert aviso(ana.get(respuesta.ubicacion).html) == "Rutina actualizada correctamente"

    def test_puede_dejar_la_descripcion_vacia(self, ana, bd):
        rutina = crear_rutina(bd, descripcion="Algo")
        assert ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Calentamiento", "descripcion": ""}).estado == 303
        assert filas(bd, "rutinas")[0]["descripcion"] is None

    def test_conservar_el_mismo_nombre_no_cuenta_como_repetido(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas")
        assert ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Escalas", "descripcion": "Otra"}).estado == 303
        assert ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "ESCALAS", "descripcion": "Otra"}).estado == 303
        assert filas(bd, "rutinas")[0]["nombre"] == "ESCALAS"

    def test_el_nombre_de_otra_de_sus_rutinas_se_rechaza_sin_modificar_nada(self, ana, bd):
        crear_rutina(bd, nombre="Escalas")
        otra = crear_rutina(bd, nombre="Arpegios", descripcion="Original")
        respuesta = ana.post(f"/editar_rutina/{otra['token']}", {"nombre": "escalas", "descripcion": "Cambio"})
        assert respuesta.estado == 200
        assert error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"
        assert 'value="escalas"' in respuesta.html and ">Cambio</textarea>" in respuesta.html
        fila = filas(bd, "rutinas", id_rutina=otra["id_rutina"])[0]
        assert (fila["nombre"], fila["descripcion"]) == ("Arpegios", "Original")

    @pytest.mark.parametrize("nombre,descripcion,campo,mensaje", [
        ("", "", "nombre", "El nombre de la rutina es obligatorio"),
        ("   ", "", "nombre", "El nombre de la rutina es obligatorio"),
        ("n" * 61, "", "nombre", "El nombre no puede tener más de 60 caracteres"),
        ("Bien", "d" * 201, "descripcion", "La descripción no puede tener más de 200 caracteres"),
    ])
    def test_los_datos_invalidos_no_modifican_la_fila(self, ana, bd, nombre, descripcion, campo, mensaje):
        rutina = crear_rutina(bd, nombre="Original", descripcion="Texto")
        respuesta = ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": nombre, "descripcion": descripcion})
        assert respuesta.estado == 200 and error_de(respuesta.html, campo) == mensaje
        fila = filas(bd, "rutinas")[0]
        assert (fila["nombre"], fila["descripcion"]) == ("Original", "Texto")

    def test_acepta_los_limites(self, ana, bd):
        rutina = crear_rutina(bd)
        assert ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "n" * 60, "descripcion": "d" * 200}).estado == 303

    def test_las_sesiones_ya_registradas_conservan_el_nombre_de_la_rutina(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Nombre viejo", bloques=[("A", 5)])
        sesion = sesion_de(bd, rutina, "finalizada", duracion_segundos=300, bloques_completados=1, bloques_totales=1)
        ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Nombre nuevo", "descripcion": ""})
        assert filas(bd, "sesiones_practica", id_sesion=sesion["id_sesion"])[0]["nombre_rutina"] == "Nombre viejo"

    def test_no_toca_bloques_ni_dias(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 6)], dias=[2, 4])
        antes = copy.deepcopy((bd.filas("bloques_rutina"), bd.filas("rutina_dias")))
        ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Otro nombre", "descripcion": ""})
        assert (bd.filas("bloques_rutina"), bd.filas("rutina_dias")) == antes

    def test_si_la_base_detecta_el_duplicado_primero_muestra_el_mismo_mensaje(self, ana, bd, monkeypatch):
        rutina = crear_rutina(bd, nombre="Escalas")
        monkeypatch.setattr(ModelRutinas, "actualizarRutina", lanzar(fallo_de_la_base()))
        respuesta = ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Nuevo", "descripcion": ""})
        assert respuesta.estado == 200 and error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"

    def test_fallo_de_la_base_muestra_el_codigo_e504(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("rutinas")
        for respuesta in (ana.get(f"/editar_rutina/{rutina['token']}"),
                          ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Otra", "descripcion": ""})):
            assert respuesta.estado == 500 and "Código: E504" in respuesta.html
        assert "E504" in caplog.text


# =========================================================================== RF45
class TestRF45BorrarRutina:
    def test_pide_confirmacion_antes_de_eliminar(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", bloques=[("A", 5)])
        pagina = ana.get(f"/borrar_rutina/{rutina['token']}")
        assert pagina.estado == 200
        html = pagina.html
        assert "<h1>Eliminar rutina</h1>" in html and "<strong>Escalas</strong>" in html
        assert "Se eliminarán la rutina, sus bloques y sus días asignados. Tu historial de práctica se conserva. " \
               "Esta acción no se puede deshacer" in html
        assert f'<form method="post" action="/borrar_rutina/{rutina["token"]}"' in html
        assert '<button type="submit" class="boton boton-peligro">Eliminar</button>' in html
        assert f'<a class="boton boton-secundario" href="/ver_rutina/{rutina["token"]}">Cancelar</a>' in html
        assert len(filas(bd, "rutinas")) == 1                         # ver la confirmación no borra nada

    def test_elimina_la_rutina_sus_bloques_y_sus_dias(self, ana, bd):
        borrar = crear_rutina(bd, nombre="Borrar", bloques=[("A", 5), ("B", 6)], dias=[1, 2])
        queda = crear_rutina(bd, nombre="Se queda", bloques=[("C", 7)], dias=[3])
        respuesta = ana.post(f"/borrar_rutina/{borrar['token']}")
        assert respuesta.estado == 303 and respuesta.ubicacion == "/rutinas"
        assert [f["nombre"] for f in filas(bd, "rutinas")] == ["Se queda"]
        assert filas(bd, "bloques_rutina", id_rutina=borrar["id_rutina"]) == []
        assert filas(bd, "rutina_dias", id_rutina=borrar["id_rutina"]) == []
        assert len(filas(bd, "bloques_rutina", id_rutina=queda["id_rutina"])) == 1
        assert len(filas(bd, "rutina_dias", id_rutina=queda["id_rutina"])) == 1
        assert aviso(ana.get("/rutinas").html) == "Rutina eliminada correctamente"

    def test_el_historial_se_conserva_con_la_rutina_en_nulo(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", bloques=[("A", 5)])
        terminada = sesion_de(bd, rutina, "finalizada", duracion_segundos=1500, bloques_completados=1,
                              bloques_totales=1, notas_personales="Salió bien")
        en_curso = sesion_de(bd, rutina, "en_curso", bloques_totales=1)
        ana.post(f"/borrar_rutina/{rutina['token']}")
        fila = filas(bd, "sesiones_practica", id_sesion=terminada["id_sesion"])[0]
        assert fila["id_rutina"] is None and fila["nombre_rutina"] == "Escalas"
        assert (fila["duracion_segundos"], fila["notas_personales"], fila["estado"]) == (1500, "Salió bien", "finalizada")
        assert filas(bd, "sesiones_practica", id_sesion=en_curso["id_sesion"])[0]["id_rutina"] is None

    def test_las_sesiones_preparadas_se_eliminan_con_la_rutina(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        otra = crear_rutina(bd, nombre="Otra", bloques=[("A", 5)])
        sesion_de(bd, rutina, "preparada", meta="Meta que se pierde")
        conservada = sesion_de(bd, otra, "preparada", meta="Esta se queda")
        ana.post(f"/borrar_rutina/{rutina['token']}")
        assert [f["id_sesion"] for f in filas(bd, "sesiones_practica")] == [conservada["id_sesion"]]

    def test_lo_de_otro_usuario_da_no_encontrado_y_no_se_borra(self, ana, luis, bd):
        ajena = crear_rutina(bd, "luis@correo.com", "Ajena", bloques=[("A", 5)], dias=[1])
        assert ana.post(f"/borrar_rutina/{ajena['token']}").estado == 404
        assert len(filas(bd, "rutinas")) == 1 and len(filas(bd, "bloques_rutina")) == 1
        assert len(filas(bd, "rutina_dias")) == 1

    def test_borrarla_dos_veces_da_no_encontrado(self, ana, bd):
        rutina = crear_rutina(bd)
        assert ana.post(f"/borrar_rutina/{rutina['token']}").estado == 303
        assert ana.post(f"/borrar_rutina/{rutina['token']}").estado == 404
        assert ana.get(f"/borrar_rutina/{rutina['token']}").estado == 404
        assert ana.get(f"/ver_rutina/{rutina['token']}").estado == 404

    def test_el_token_de_una_rutina_borrada_no_abre_la_de_otro_usuario(self, ana, luis, bd):
        """Los ids no se reutilizan, y aunque coincidieran la consulta siempre filtra por usuario."""
        mia = crear_rutina(bd, nombre="Mía")
        ana.post(f"/borrar_rutina/{mia['token']}")
        crear_rutina(bd, "luis@correo.com", "De Luis")
        assert ana.get(f"/ver_rutina/{mia['token']}").estado == 404

    def test_si_falla_al_borrar_las_preparadas_la_rutina_sigue_existiendo(self, ana, bd, caplog):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = ana.post(f"/borrar_rutina/{rutina['token']}")
        assert respuesta.estado == 500 and "Código: E505" in respuesta.html
        assert len(filas(bd, "rutinas")) == 1 and len(filas(bd, "bloques_rutina")) == 1

    def test_fallo_de_la_base_muestra_el_codigo_e505(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("rutinas")
        for respuesta in (ana.get(f"/borrar_rutina/{rutina['token']}"), ana.post(f"/borrar_rutina/{rutina['token']}")):
            assert respuesta.estado == 500 and "Código: E505" in respuesta.html
        assert "E505" in caplog.text


# =========================================================================== RF46
def agregar_bloque(nav, rutina, nombre="Escalas pentatónicas", duracion="15"):
    return nav.post(f"/agregar_bloque/{rutina['token']}", {"nombre": nombre, "duracion": duracion}, ajax=True)


MSG_DURACION = "La duración debe ser un número entero de 1 a 120 minutos"


class TestRF46AgregarBloque:
    def test_agrega_el_bloque_y_regresa_la_lista_ya_actualizada(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("Calentamiento", 10)])
        respuesta = agregar_bloque(ana, rutina, "Escalas pentatónicas", "15")
        assert respuesta.estado == 200
        assert respuesta.cabecera("Content-Type").startswith("application/json")
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Bloque agregado"
        assert (datos["total_bloques"], datos["minutos"], datos["duracion_total"]) == (2, 25, "25 min")
        assert [b["nombre"] for b in datos["bloques"]] == ["Calentamiento", "Escalas pentatónicas"]
        assert re.findall(r'<strong class="bloque-nombre">(.*?)</strong>', datos["html"]) == ["Calentamiento", "Escalas pentatónicas"]

    def test_inserta_la_fila_con_sus_valores(self, ana, bd):
        rutina = crear_rutina(bd)
        agregar_bloque(ana, rutina, "Escalas", "15")
        fila = filas(bd, "bloques_rutina")[0]
        assert (fila["id_rutina"], fila["nombre"], fila["duracion_minutos"], fila["orden"], fila["completado"]) == (
            rutina["id_rutina"], "Escalas", 15, 1, 0)
        assert fila["fecha_completado"] is None

    def test_el_orden_es_el_mayor_mas_uno(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 5), ("C", 5)])
        bd.tablas["bloques_rutina"] = [f for f in bd.filas("bloques_rutina") if f["nombre"] != "B"]    # deja huecos: 1 y 3
        agregar_bloque(ana, rutina, "D", "5")
        assert [(f["nombre"], f["orden"]) for f in bloques_de(bd, rutina)] == [("A", 1), ("C", 3), ("D", 4)]

    def test_quita_los_espacios_del_nombre_y_de_la_duracion(self, ana, bd):
        rutina = crear_rutina(bd)
        assert agregar_bloque(ana, rutina, "  Arpegios  ", " 25 ").estado == 200
        fila = filas(bd, "bloques_rutina")[0]
        assert (fila["nombre"], fila["duracion_minutos"]) == ("Arpegios", 25)

    @pytest.mark.parametrize("minutos", ["1", "60", "120"])
    def test_acepta_la_duracion_de_1_a_120(self, ana, bd, minutos):
        assert agregar_bloque(ana, crear_rutina(bd), "Bloque", minutos).estado == 200
        assert filas(bd, "bloques_rutina")[0]["duracion_minutos"] == int(minutos)

    @pytest.mark.parametrize("duracion", ["0", "121", "-5", "abc", "1.5", "1,5", "", "   ", "1e2", "٣٠", "99999999999"])
    def test_duracion_fuera_de_rango_o_que_no_es_entera(self, ana, bd, duracion):
        respuesta = agregar_bloque(ana, crear_rutina(bd), "Bloque", duracion)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa los datos del bloque", "errores": {"duracion": MSG_DURACION}}
        assert filas(bd, "bloques_rutina") == []

    @pytest.mark.parametrize("nombre,mensaje", [
        ("", "El nombre del bloque es obligatorio"),
        ("    ", "El nombre del bloque es obligatorio"),
        ("n" * 61, "El nombre no puede tener más de 60 caracteres"),
    ])
    def test_nombre_vacio_o_demasiado_largo(self, ana, bd, nombre, mensaje):
        respuesta = agregar_bloque(ana, crear_rutina(bd), nombre, "10")
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {"nombre": mensaje}
        assert filas(bd, "bloques_rutina") == []

    def test_acepta_un_nombre_de_60_caracteres(self, ana, bd):
        assert agregar_bloque(ana, crear_rutina(bd), "n" * 60, "10").estado == 200

    def test_los_dos_errores_llegan_juntos(self, ana, bd):
        respuesta = agregar_bloque(ana, crear_rutina(bd), "", "abc")
        assert respuesta.json["errores"] == {"nombre": "El nombre del bloque es obligatorio", "duracion": MSG_DURACION}

    def test_la_rutina_puede_tener_hasta_20_bloques(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[(f"B{n}", 1) for n in range(19)])
        assert agregar_bloque(ana, rutina, "El número 20", "5").estado == 200
        respuesta = agregar_bloque(ana, rutina, "El número 21", "5")
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa los datos del bloque",
                                  "errores": {"general": "Una rutina puede tener hasta 20 bloques"}}
        assert len(bloques_de(bd, rutina)) == 20

    def test_el_limite_de_20_es_por_rutina(self, ana, bd):
        llena = crear_rutina(bd, nombre="Llena", bloques=[(f"B{n}", 1) for n in range(20)])
        otra = crear_rutina(bd, nombre="Otra")
        assert agregar_bloque(ana, llena, "Uno más", "5").estado == 400
        assert agregar_bloque(ana, otra, "Primero", "5").estado == 200

    def test_el_limite_y_los_demas_errores_llegan_juntos(self, ana, bd):
        llena = crear_rutina(bd, bloques=[(f"B{n}", 1) for n in range(20)])
        respuesta = agregar_bloque(ana, llena, "", "0")
        assert set(respuesta.json["errores"]) == {"nombre", "duracion", "general"}

    def test_borrar_uno_deja_agregar_otro_cuando_estaba_llena(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[(f"B{n}", 1) for n in range(20)])
        bloque = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]
        assert ana.post(f"/borrar_bloque/{bloque['token']}", ajax=True).estado == 200
        assert agregar_bloque(ana, rutina, "Nuevo", "5").estado == 200
        assert len(bloques_de(bd, rutina)) == 20

    def test_el_nombre_escrito_se_escapa_en_el_html_devuelto(self, ana, bd):
        respuesta = agregar_bloque(ana, crear_rutina(bd), "<img src=x onerror=alert(1)>", "5")
        assert "<img" not in respuesta.json["html"] and "&lt;img" in respuesta.json["html"]

    def test_fallo_de_la_base_responde_con_e506_y_sin_guardar(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("bloques_rutina")
        respuesta = agregar_bloque(ana, rutina)
        assert respuesta.estado == 500
        assert respuesta.json["codigo"] == "E506"
        assert respuesta.json["mensaje"] == "No pudimos completar la operación. Código: E506. Inténtalo de nuevo."
        assert "E506" in caplog.text
        bd.tablas_con_fallo.clear()
        assert filas(bd, "bloques_rutina") == []


# =========================================================================== RF47
def borrar_bloque(nav, bloque):
    return nav.post(f"/borrar_bloque/{bloque['token']}", ajax=True)


class TestRF47BorrarBloque:
    def test_elimina_el_bloque_y_renumera_el_orden(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 10), ("B", 15), ("C", 20)])
        bloques = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])
        respuesta = borrar_bloque(ana, bloques[1])
        assert respuesta.estado == 200
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Bloque eliminado"
        assert (datos["total_bloques"], datos["minutos"], datos["duracion_total"]) == (2, 30, "30 min")
        assert re.findall(r'<strong class="bloque-nombre">(.*?)</strong>', datos["html"]) == ["A", "C"]
        assert [(f["nombre"], f["orden"]) for f in bloques_de(bd, rutina)] == [("A", 1), ("C", 2)]

    def test_al_borrar_el_primero_el_resto_sube(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 5), ("C", 5)])
        borrar_bloque(ana, ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0])
        assert [(f["nombre"], f["orden"]) for f in bloques_de(bd, rutina)] == [("B", 1), ("C", 2)]

    def test_al_borrar_el_ultimo_bloque_la_lista_queda_vacia(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("Único", 45)])
        datos = borrar_bloque(ana, ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]).json
        assert (datos["total_bloques"], datos["minutos"], datos["duracion_total"], datos["bloques"]) == (0, 0, "0 min", [])
        assert "Esta rutina aún no tiene bloques. Agrega el primero" in datos["html"]
        assert filas(bd, "bloques_rutina") == []

    def test_solo_borra_ese_bloque_y_no_toca_otras_rutinas(self, ana, bd):
        uno = crear_rutina(bd, nombre="Uno", bloques=[("A", 5), ("B", 5)])
        dos = crear_rutina(bd, nombre="Dos", bloques=[("A", 5), ("B", 5)])
        borrar_bloque(ana, ModelBloquesRutina().obtenerBloques(uno["id_rutina"])[0])
        assert len(bloques_de(bd, uno)) == 1
        assert [(f["nombre"], f["orden"]) for f in bloques_de(bd, dos)] == [("A", 1), ("B", 2)]

    def test_borrarlo_otra_vez_da_no_encontrado(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 5)])
        bloque = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]
        assert borrar_bloque(ana, bloque).estado == 200
        respuesta = borrar_bloque(ana, bloque)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert len(bloques_de(bd, rutina)) == 1

    def test_el_bloque_de_otro_usuario_no_se_elimina(self, ana, luis, bd):
        ajena = crear_rutina(bd, "luis@correo.com", "Ajena", bloques=[("A", 5), ("B", 5)])
        bloque = ModelBloquesRutina().obtenerBloques(ajena["id_rutina"])[0]
        assert borrar_bloque(ana, bloque).estado == 404
        assert [(f["nombre"], f["orden"]) for f in bloques_de(bd, ajena)] == [("A", 1), ("B", 2)]

    def test_las_sesiones_ya_guardadas_no_cambian(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 5)])
        sesion = sesion_de(bd, rutina, "finalizada", duracion_segundos=600, bloques_completados=2, bloques_totales=2)
        borrar_bloque(ana, ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0])
        fila = filas(bd, "sesiones_practica", id_sesion=sesion["id_sesion"])[0]
        assert (fila["bloques_completados"], fila["bloques_totales"], fila["duracion_segundos"]) == (2, 2, 600)

    def test_fallo_de_la_base_responde_con_e507(self, ana, bd, caplog):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        bloque = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]
        bd.tablas_con_fallo.add("bloques_rutina")
        respuesta = borrar_bloque(ana, bloque)
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E507"
        assert "E507" in caplog.text


# =========================================================================== RF48
def asignar_dia(nav, rutina, dia):
    return nav.post(f"/asignar_dia/{rutina['token']}", {"dia_semana": dia}, ajax=True)


class TestRF48AsignarDia:
    def test_asigna_el_dia_y_regresa_el_panel_actualizado(self, ana, bd):
        rutina = crear_rutina(bd)
        respuesta = asignar_dia(ana, rutina, "3")
        assert respuesta.estado == 200 and respuesta.cabecera("Content-Type").startswith("application/json")
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Rutina asignada al miércoles"
        assert [(d["dia_semana"], d["nombre"]) for d in datos["dias"]] == [(3, "Miércoles")]
        assert re.findall(r'<span class="dia-nombre">(.*?)</span>', datos["html"]) == ["Miércoles"]
        assert [(f["id_rutina"], f["dia_semana"]) for f in filas(bd, "rutina_dias")] == [(rutina["id_rutina"], 3)]

    @pytest.mark.parametrize("numero,dia", [("1", "lunes"), ("2", "martes"), ("3", "miércoles"), ("4", "jueves"),
                                            ("5", "viernes"), ("6", "sábado"), ("7", "domingo")])
    def test_el_mensaje_nombra_cada_dia_en_minusculas(self, ana, bd, numero, dia):
        assert asignar_dia(ana, crear_rutina(bd), numero).json["mensaje"] == f"Rutina asignada al {dia}"

    def test_los_dias_salen_de_lunes_a_domingo(self, ana, bd):
        rutina = crear_rutina(bd)
        asignar_dia(ana, rutina, "5")
        datos = asignar_dia(ana, rutina, "1").json
        assert re.findall(r'<span class="dia-nombre">(.*?)</span>', datos["html"]) == ["Lunes", "Viernes"]

    def test_acepta_espacios_alrededor_del_numero(self, ana, bd):
        assert asignar_dia(ana, crear_rutina(bd), " 2 ").estado == 200

    @pytest.mark.parametrize("dia", ["", "   ", "0", "8", "-1", "abc", "1.5", "lunes", "٣", "99999999999"])
    def test_sin_dia_o_dia_invalido(self, ana, bd, dia):
        respuesta = asignar_dia(ana, crear_rutina(bd), dia)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa el día elegido", "errores": {"dia_semana": "Selecciona un día"}}
        assert filas(bd, "rutina_dias") == []

    def test_sin_el_campo_tambien_pide_elegir_un_dia(self, ana, bd):
        rutina = crear_rutina(bd)
        respuesta = ana.post(f"/asignar_dia/{rutina['token']}", {}, ajax=True)
        assert respuesta.estado == 400 and respuesta.json["errores"] == {"dia_semana": "Selecciona un día"}

    def test_el_mismo_dia_dos_veces_se_rechaza(self, ana, bd):
        rutina = crear_rutina(bd, dias=[4])
        respuesta = asignar_dia(ana, rutina, "4")
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa el día elegido",
                                  "errores": {"dia_semana": "Esta rutina ya está asignada a ese día"}}
        assert len(filas(bd, "rutina_dias")) == 1

    def test_el_mismo_dia_puede_tener_varias_rutinas(self, ana, bd):
        uno, dos = crear_rutina(bd, nombre="Uno"), crear_rutina(bd, nombre="Dos")
        assert asignar_dia(ana, uno, "2").estado == 200 and asignar_dia(ana, dos, "2").estado == 200

    def test_la_rutina_puede_ir_en_varios_dias(self, ana, bd):
        rutina = crear_rutina(bd)
        for dia in "1357":
            assert asignar_dia(ana, rutina, dia).estado == 200
        assert [f["dia_semana"] for f in filas(bd, "rutina_dias")] == [1, 3, 5, 7]

    def test_si_la_base_detecta_el_duplicado_primero_muestra_el_mismo_mensaje(self, ana, bd, monkeypatch):
        rutina = crear_rutina(bd)
        monkeypatch.setattr(ModelRutinaDias, "insertarDia", lanzar(fallo_de_la_base("23505")))
        respuesta = asignar_dia(ana, rutina, "2")
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {"dia_semana": "Esta rutina ya está asignada a ese día"}

    def test_otro_error_de_la_base_responde_con_e508(self, ana, bd, monkeypatch):
        rutina = crear_rutina(bd)
        monkeypatch.setattr(ModelRutinaDias, "insertarDia", lanzar(fallo_de_la_base("42501", "permission denied")))
        respuesta = asignar_dia(ana, rutina, "2")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E508"

    def test_fallo_de_la_base_responde_con_e508(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("rutina_dias")
        respuesta = asignar_dia(ana, rutina, "2")
        assert respuesta.estado == 500
        assert respuesta.json["mensaje"] == "No pudimos completar la operación. Código: E508. Inténtalo de nuevo."
        assert "E508" in caplog.text


# =========================================================================== RF49
def quitar_dia(nav, asignacion):
    return nav.post(f"/quitar_dia/{asignacion['token']}", ajax=True)


class TestRF49QuitarDia:
    def test_quita_el_dia_y_regresa_el_panel_actualizado(self, ana, bd):
        rutina = crear_rutina(bd, dias=[1, 3, 5])
        asignacion = ModelRutinaDias().obtenerDias(rutina["id_rutina"])[1]
        respuesta = quitar_dia(ana, asignacion)
        assert respuesta.estado == 200
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Día quitado"
        assert [d["nombre"] for d in datos["dias"]] == ["Lunes", "Viernes"]
        assert re.findall(r'<span class="dia-nombre">(.*?)</span>', datos["html"]) == ["Lunes", "Viernes"]
        assert [f["dia_semana"] for f in filas(bd, "rutina_dias")] == [1, 5]

    def test_al_quitar_el_ultimo_dia_aparece_el_mensaje_vacio(self, ana, bd):
        rutina = crear_rutina(bd, dias=[2])
        datos = quitar_dia(ana, ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0]).json
        assert datos["dias"] == [] and "Esta rutina aún no está asignada a ningún día" in datos["html"]

    def test_no_borra_la_rutina_ni_sus_bloques(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)], dias=[2])
        quitar_dia(ana, ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0])
        assert len(filas(bd, "rutinas")) == 1 and len(filas(bd, "bloques_rutina")) == 1

    def test_no_toca_los_dias_de_otras_rutinas(self, ana, bd):
        uno = crear_rutina(bd, nombre="Uno", dias=[2])
        dos = crear_rutina(bd, nombre="Dos", dias=[2])
        quitar_dia(ana, ModelRutinaDias().obtenerDias(uno["id_rutina"])[0])
        assert [f["id_rutina"] for f in filas(bd, "rutina_dias")] == [dos["id_rutina"]]

    def test_el_dia_quitado_se_puede_volver_a_asignar(self, ana, bd):
        rutina = crear_rutina(bd, dias=[2])
        quitar_dia(ana, ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0])
        assert asignar_dia(ana, rutina, "2").estado == 200

    def test_quitarlo_otra_vez_da_no_encontrado(self, ana, bd):
        rutina = crear_rutina(bd, dias=[2, 3])
        asignacion = ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0]
        assert quitar_dia(ana, asignacion).estado == 200
        respuesta = quitar_dia(ana, asignacion)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert len(filas(bd, "rutina_dias")) == 1

    def test_el_dia_de_otro_usuario_no_se_quita(self, ana, luis, bd):
        ajena = crear_rutina(bd, "luis@correo.com", "Ajena", dias=[2])
        assert quitar_dia(ana, ModelRutinaDias().obtenerDias(ajena["id_rutina"])[0]).estado == 404
        assert len(filas(bd, "rutina_dias")) == 1

    def test_fallo_de_la_base_responde_con_e509(self, ana, bd, caplog):
        rutina = crear_rutina(bd, dias=[2])
        asignacion = ModelRutinaDias().obtenerDias(rutina["id_rutina"])[0]
        bd.tablas_con_fallo.add("rutina_dias")
        respuesta = quitar_dia(ana, asignacion)
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E509"
        assert "E509" in caplog.text


# =========================================================================== RF50
def titulos_de_dias(html):
    return re.findall(r'<h2 class="dia-titulo">\s*<span>(.*?)</span>', html)


def rutinas_por_dia(html):
    """{nombre del día: [nombres de rutinas]} leído de la pantalla."""
    resultado = {}
    for bloque in re.findall(r'<li class="dia-semana[^"]*"[^>]*>(.*?)</li>\s*(?=<li class="dia-semana|</ul>\s*<p)', html, re.S):
        dia = re.search(r'<h2 class="dia-titulo">\s*<span>(.*?)</span>', bloque).group(1)
        resultado[dia] = re.findall(r'<strong class="dia-rutina-nombre">(.*?)</strong>', bloque)
    return resultado


class TestRF50Planificador:
    def test_sin_rutinas_asignadas_invita_a_ir_a_mis_rutinas(self, ana, bd):
        crear_rutina(bd, nombre="Sin días")
        html = ana.get("/planificador").html
        assert "<h1>Mi semana</h1>" in html
        assert "Aún no asignas rutinas a tu semana" in html
        assert re.search(r'<a class="boton" href="/rutinas">Ir a mis rutinas</a>', html)
        assert titulos_de_dias(html) == ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
        assert html.count('<p class="dia-vacio">Sin rutina</p>') == 7

    def test_el_estado_vacio_tambien_sale_sin_ninguna_rutina(self, ana):
        assert "Aún no asignas rutinas a tu semana" in ana.get("/planificador").html

    def test_muestra_cada_rutina_en_sus_dias_con_su_duracion(self, ana, bd):
        uno = crear_rutina(bd, nombre="Calentamiento", bloques=[("A", 20), ("B", 25)], dias=[1, 3])
        dos = crear_rutina(bd, nombre="Repertorio", bloques=[("C", 75)], dias=[6])
        html = ana.get("/planificador").html
        assert "Aún no asignas rutinas a tu semana" not in html
        assert rutinas_por_dia(html) == {"Lunes": ["Calentamiento"], "Martes": [], "Miércoles": ["Calentamiento"],
                                         "Jueves": [], "Viernes": [], "Sábado": ["Repertorio"], "Domingo": []}
        assert html.count('<p class="dia-vacio">Sin rutina</p>') == 4            # martes, jueves, viernes y domingo
        assert f'<a class="dia-rutina" href="/ver_rutina/{uno["token"]}">' in html
        assert f'<a class="dia-rutina" href="/ver_rutina/{dos["token"]}">' in html
        assert '<span class="dia-rutina-duracion">45 min</span>' in html
        assert '<span class="dia-rutina-duracion">1 h 15 min</span>' in html

    def test_varias_rutinas_en_un_dia_van_por_nombre(self, ana, bd):
        crear_rutina(bd, nombre="zeta", dias=[2])
        crear_rutina(bd, nombre="Beta", dias=[2])
        crear_rutina(bd, nombre="alfa", dias=[2])
        assert rutinas_por_dia(ana.get("/planificador").html)["Martes"] == ["alfa", "Beta", "zeta"]

    def test_una_rutina_sin_dias_no_aparece(self, ana, bd):
        crear_rutina(bd, nombre="Con día", dias=[4])
        crear_rutina(bd, nombre="Sin día")
        assert "Sin día" not in ana.get("/planificador").html

    def test_solo_muestra_las_rutinas_del_usuario(self, ana, luis, bd):
        crear_rutina(bd, nombre="Mía", dias=[1])
        crear_rutina(bd, "luis@correo.com", "De Luis", dias=[1])
        html = ana.get("/planificador").html
        assert "Mía" in html and "De Luis" not in html

    def test_marca_hoy(self, ana, bd, monkeypatch):
        crear_rutina(bd, nombre="Escalas", dias=[3])
        monkeypatch.setattr(formato, "dia_de_hoy", lambda: 3)
        html = ana.get("/planificador").html
        assert html.count("dia-hoy") == 1 and html.count('aria-current="date"') == 1
        assert re.search(r'<li class="dia-semana dia-hoy" aria-current="date">\s*<h2 class="dia-titulo">\s*<span>Miércoles</span>'
                         r'\s*<span class="etiqueta etiqueta-hoy">Hoy</span>', html)

    @pytest.mark.parametrize("hoy,nombre", [(1, "Lunes"), (5, "Viernes"), (7, "Domingo")])
    def test_marca_el_dia_que_corresponde(self, ana, monkeypatch, hoy, nombre):
        monkeypatch.setattr(formato, "dia_de_hoy", lambda: hoy)
        html = ana.get("/planificador").html
        assert re.search(rf'class="dia-semana dia-hoy"[^>]*>\s*<h2 class="dia-titulo">\s*<span>{nombre}</span>', html)

    def test_hoy_se_calcula_en_la_zona_horaria_de_mexico(self, reloj):
        # 03:00 UTC del sábado 28 son las 21:00 del viernes en la Ciudad de México
        reloj.ahora = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)
        assert formato.dia_de_hoy() == 5
        reloj.ahora = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)          # 01:00 del sábado
        assert formato.dia_de_hoy() == 6
        reloj.ahora = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)         # lunes
        assert formato.dia_de_hoy() == 1
        reloj.ahora = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)         # domingo
        assert formato.dia_de_hoy() == 7

    def test_la_pantalla_usa_el_reloj_del_servidor(self, ana, reloj):
        html = ana.get("/planificador").html                                     # viernes 10:00 en México
        assert re.search(r'class="dia-semana dia-hoy"[^>]*>\s*<h2 class="dia-titulo">\s*<span>Viernes</span>', html)

    def test_no_hace_una_consulta_por_rutina(self, ana, bd):
        for n in range(6):
            crear_rutina(bd, nombre=f"Rutina {n}", bloques=[("A", 5)], dias=[n + 1])
        bd.consultas.clear()
        assert ana.get("/planificador").estado == 200
        selects = [t for op, t in bd.consultas if op == "select"]
        assert selects.count("bloques_rutina") == 1 and selects.count("rutina_dias") == 1

    def test_marca_practica_en_la_navegacion(self, ana):
        assert re.search(r'<a class="nav-enlace" href="/rutinas" aria-current="page">', ana.get("/planificador").html)

    def test_fallo_de_la_base_muestra_el_codigo_e510(self, ana, bd, caplog):
        bd.tablas_con_fallo.add("rutinas")
        respuesta = ana.get("/planificador")
        assert respuesta.estado == 500 and "Código: E510" in respuesta.html
        assert "E510" in caplog.text


# =========================================================================== RF51
def guardar_meta(nav, rutina, meta):
    return nav.post(f"/guardar_meta/{rutina['token']}", {"meta": meta}, ajax=True)


class TestRF51GuardarMeta:
    def test_la_primera_vez_crea_una_sesion_preparada(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", bloques=[("A", 5)])
        respuesta = guardar_meta(ana, rutina, "Tocar el solo a 80 BPM")
        assert respuesta.estado == 200
        assert respuesta.json == {"ok": True, "mensaje": "Meta guardada", "meta": "Tocar el solo a 80 BPM"}
        assert respuesta.cabecera("Content-Type").startswith("application/json")
        fila = filas(bd, "sesiones_practica")[0]
        assert (fila["id_usuario"], fila["id_rutina"], fila["nombre_rutina"], fila["estado"], fila["meta"]) == (
            id_de(bd, "ana@correo.com"), rutina["id_rutina"], "Escalas", "preparada", "Tocar el solo a 80 BPM")
        assert fila["fecha_inicio"] is None and fila["fecha_fin"] is None

    def test_la_segunda_vez_actualiza_la_misma_sesion(self, ana, bd):
        rutina = crear_rutina(bd)
        guardar_meta(ana, rutina, "Primera meta")
        guardar_meta(ana, rutina, "Segunda meta")
        assert [f["meta"] for f in filas(bd, "sesiones_practica")] == ["Segunda meta"]

    def test_quita_los_espacios_alrededor(self, ana, bd):
        rutina = crear_rutina(bd)
        assert guardar_meta(ana, rutina, "  Meta  ").json["meta"] == "Meta"
        assert filas(bd, "sesiones_practica")[0]["meta"] == "Meta"

    def test_acepta_150_caracteres(self, ana, bd):
        assert guardar_meta(ana, crear_rutina(bd), "m" * 150).estado == 200

    @pytest.mark.parametrize("meta,mensaje", [
        ("", "Escribe una meta para guardarla"),
        ("     ", "Escribe una meta para guardarla"),
        ("m" * 151, "La meta no puede tener más de 150 caracteres"),
    ])
    def test_meta_vacia_o_demasiado_larga(self, ana, bd, meta, mensaje):
        respuesta = guardar_meta(ana, crear_rutina(bd), meta)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa la meta", "errores": {"meta": mensaje}}
        assert filas(bd, "sesiones_practica") == []

    def test_una_meta_invalida_no_cambia_la_que_ya_estaba_guardada(self, ana, bd):
        rutina = crear_rutina(bd)
        guardar_meta(ana, rutina, "Meta buena")
        assert guardar_meta(ana, rutina, "m" * 151).estado == 400
        assert filas(bd, "sesiones_practica")[0]["meta"] == "Meta buena"

    def test_cada_rutina_guarda_su_propia_meta(self, ana, bd):
        uno, dos = crear_rutina(bd, nombre="Uno"), crear_rutina(bd, nombre="Dos")
        guardar_meta(ana, uno, "Meta uno")
        guardar_meta(ana, dos, "Meta dos")
        assert sorted((f["nombre_rutina"], f["meta"]) for f in filas(bd, "sesiones_practica")) == [
            ("Dos", "Meta dos"), ("Uno", "Meta uno")]

    def test_no_toca_las_sesiones_en_curso_ni_finalizadas(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        terminada = sesion_de(bd, rutina, "finalizada", meta="Vieja", duracion_segundos=60,
                              bloques_completados=1, bloques_totales=1)
        guardar_meta(ana, rutina, "Para la próxima")
        assert filas(bd, "sesiones_practica", id_sesion=terminada["id_sesion"])[0]["meta"] == "Vieja"
        assert sorted(f["estado"] for f in filas(bd, "sesiones_practica")) == ["finalizada", "preparada"]

    def test_la_meta_guardada_vuelve_al_abrir_la_rutina(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        guardar_meta(ana, rutina, "Sin errores en el puente")
        assert 'value="Sin errores en el puente"' in ana.get(f"/ver_rutina/{rutina['token']}").html

    def test_fallo_de_la_base_responde_con_e511(self, ana, bd, caplog):
        rutina = crear_rutina(bd)
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = guardar_meta(ana, rutina, "Meta")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E511"
        assert "E511" in caplog.text


# =========================================================================== RF52
def iniciar(nav, rutina):
    return nav.post(f"/iniciar_sesion_practica/{rutina['token']}")


def sesion_en_curso(nav, rutina) -> str:
    """Inicia la sesión por HTTP y regresa el token de /sesion/<token>."""
    respuesta = iniciar(nav, rutina)
    assert respuesta.estado == 303 and respuesta.ubicacion.startswith("/sesion/"), respuesta.ubicacion
    return respuesta.ubicacion.rsplit("/", 1)[1]


def filas_de_bloques_de_sesion(html):
    """[(hecho, id, token, marcado, nombre, minutos)] de la lista de bloques de /sesion."""
    patron = (r'<li class="casilla bloque-sesion( bloque-hecho)?">\s*<input type="checkbox" id="bloque-(\d+)" '
              r'data-token="([^"]+)"( checked)?>.*?<span class="bloque-sesion-texto">(.*?) '
              r'<span class="bloque-sesion-duracion">· (\d+) min</span>')
    return [(bool(a), int(b), c, bool(d), e, int(f)) for a, b, c, d, e, f in re.findall(patron, html, re.S)]


class TestRF52IniciarSesion:
    def test_inicia_la_sesion_y_abre_su_pantalla(self, ana, bd, reloj):
        rutina = crear_rutina(bd, nombre="Calentamiento", bloques=[("A", 10), ("B", 15), ("C", 20)])
        respuesta = iniciar(ana, rutina)
        fila = filas(bd, "sesiones_practica")[0]
        assert respuesta.estado == 303
        assert respuesta.ubicacion == f"/sesion/{ModelSesionesPractica().buscarSesion(fila['id_sesion'], fila['id_usuario'])['token']}"
        assert (fila["id_usuario"], fila["id_rutina"], fila["nombre_rutina"], fila["estado"]) == (
            id_de(bd, "ana@correo.com"), rutina["id_rutina"], "Calentamiento", "en_curso")
        assert fila["fecha_inicio"] == "2026-11-27T16:00:00.000+00:00"              # hora del servidor, con milisegundos
        assert fila["bloques_totales"] == 3
        assert fila["fecha_fin"] is None and fila["duracion_segundos"] is None and fila["bloques_completados"] is None
        assert fila["meta"] is None

    def test_usa_la_sesion_preparada_con_su_meta(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 10)])
        preparada = sesion_de(bd, rutina, "preparada", meta="Tocar sin errores")
        respuesta = iniciar(ana, rutina)
        assert respuesta.ubicacion == f"/sesion/{preparada['token']}"
        assert [(f["id_sesion"], f["estado"], f["meta"]) for f in filas(bd, "sesiones_practica")] == [
            (preparada["id_sesion"], "en_curso", "Tocar sin errores")]

    def test_sin_sesion_preparada_inserta_una_nueva_sin_meta(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 10)])
        iniciar(ana, rutina)
        assert [(f["estado"], f["meta"]) for f in filas(bd, "sesiones_practica")] == [("en_curso", None)]

    def test_deja_los_bloques_sin_marcar(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 10), ("B", 10)])
        for fila in bd.filas("bloques_rutina"):
            fila.update(completado=1, fecha_completado="2026-11-26T10:00:00+00:00")        # marcas de la vez anterior
        iniciar(ana, rutina)
        assert [(f["completado"], f["fecha_completado"]) for f in bd.filas("bloques_rutina")] == [(0, None), (0, None)]

    def test_no_reinicia_los_bloques_de_otra_rutina(self, ana, bd):
        uno = crear_rutina(bd, nombre="Uno", bloques=[("A", 10)])
        dos = crear_rutina(bd, nombre="Dos", bloques=[("B", 10)])
        filas(bd, "bloques_rutina", id_rutina=dos["id_rutina"])[0].update(completado=1)
        iniciar(ana, uno)
        assert filas(bd, "bloques_rutina", id_rutina=dos["id_rutina"])[0]["completado"] == 1

    def test_si_la_rutina_cambio_de_nombre_la_sesion_lleva_el_nombre_actual(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Nombre viejo", bloques=[("A", 10)])
        sesion_de(bd, rutina, "preparada", meta="Meta")
        ana.post(f"/editar_rutina/{rutina['token']}", {"nombre": "Nombre nuevo", "descripcion": ""})
        iniciar(ana, rutina)
        assert filas(bd, "sesiones_practica")[0]["nombre_rutina"] == "Nombre nuevo"

    def test_sin_bloques_no_inicia_y_avisa(self, ana, bd):
        rutina = crear_rutina(bd)
        respuesta = iniciar(ana, rutina)
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/ver_rutina/{rutina['token']}"
        pagina = ana.get(respuesta.ubicacion)
        assert aviso(pagina.html) == "Agrega al menos un bloque para iniciar"
        assert 'class="aviso aviso-error"' in pagina.html
        assert filas(bd, "sesiones_practica") == []

    def test_con_una_sesion_en_curso_abre_esa_en_lugar_de_iniciar_otra(self, ana, bd):
        uno = crear_rutina(bd, nombre="Uno", bloques=[("A", 10)])
        dos = crear_rutina(bd, nombre="Dos", bloques=[("B", 10)])
        abierta = sesion_de(bd, uno, "en_curso", bloques_totales=1, fecha_inicio="2026-11-27T10:00:00.000+00:00")
        filas(bd, "bloques_rutina", id_rutina=uno["id_rutina"])[0].update(completado=1)
        respuesta = iniciar(ana, dos)
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/sesion/{abierta['token']}"
        pagina = ana.get(respuesta.ubicacion)
        assert aviso(pagina.html) == "Ya tienes una sesión en curso" and 'class="aviso aviso-info"' in pagina.html
        assert [(f["nombre_rutina"], f["estado"]) for f in filas(bd, "sesiones_practica")] == [("Uno", "en_curso")]
        assert filas(bd, "sesiones_practica")[0]["fecha_inicio"] == "2026-11-27T10:00:00.000+00:00"
        assert filas(bd, "bloques_rutina", id_rutina=uno["id_rutina"])[0]["completado"] == 1       # no se reinició nada

    def test_iniciar_la_misma_rutina_otra_vez_abre_la_que_esta_en_curso(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 10)])
        token = sesion_en_curso(ana, rutina)
        respuesta = iniciar(ana, rutina)
        assert respuesta.ubicacion == f"/sesion/{token}"
        assert len(filas(bd, "sesiones_practica")) == 1

    def test_la_sesion_en_curso_de_otro_usuario_no_impide_iniciar(self, ana, luis, bd):
        sesion_de(bd, crear_rutina(bd, "luis@correo.com", "De Luis", bloques=[("A", 5)]), "en_curso", "luis@correo.com")
        mia = crear_rutina(bd, nombre="Mía", bloques=[("A", 5)])
        assert iniciar(ana, mia).estado == 303
        assert sorted(f["estado"] for f in filas(bd, "sesiones_practica")) == ["en_curso", "en_curso"]

    def test_despues_de_finalizar_se_puede_iniciar_otra(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion_de(bd, rutina, "finalizada", duracion_segundos=60, bloques_completados=1, bloques_totales=1)
        assert iniciar(ana, rutina).estado == 303
        assert sorted(f["estado"] for f in filas(bd, "sesiones_practica")) == ["en_curso", "finalizada"]

    def test_si_la_base_detecta_la_sesion_de_otra_pestana_abre_esa(self, ana, bd, monkeypatch):
        """Dos envíos casi simultáneos: la revisión previa no ve la otra sesión, el índice único sí."""
        uno = crear_rutina(bd, nombre="Uno", bloques=[("A", 5)])
        dos = crear_rutina(bd, nombre="Dos", bloques=[("B", 5)])
        abierta = sesion_de(bd, uno, "en_curso", bloques_totales=1)
        original = ModelSesionesPractica.buscarEnCurso
        llamadas = []

        def ciega_la_primera_vez(self, id_usuario):
            llamadas.append(id_usuario)
            return None if len(llamadas) == 1 else original(self, id_usuario)

        monkeypatch.setattr(ModelSesionesPractica, "buscarEnCurso", ciega_la_primera_vez)
        respuesta = iniciar(ana, dos)
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/sesion/{abierta['token']}"
        assert aviso(ana.get(respuesta.ubicacion).html) == "Ya tienes una sesión en curso"
        assert len(filas(bd, "sesiones_practica", estado="en_curso")) == 1

    def test_un_rechazo_de_la_base_sin_otra_sesion_es_un_fallo_tecnico(self, ana, bd, monkeypatch, caplog):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        monkeypatch.setattr(ModelSesionesPractica, "iniciarSesion", lanzar(fallo_de_la_base("23505")))
        respuesta = iniciar(ana, rutina)
        assert respuesta.estado == 500 and "Código: E512" in respuesta.html

    def test_fallo_de_la_base_muestra_el_codigo_e512(self, ana, bd, caplog):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = iniciar(ana, rutina)
        assert respuesta.estado == 500 and "No pudimos completar la operación. Código: E512. Inténtalo de nuevo." in respuesta.html
        assert "E512" in caplog.text


class TestPantallaDeLaSesion:
    def test_muestra_nombre_meta_cronometro_bloques_notas_y_finalizar(self, ana, bd, reloj):
        rutina = crear_rutina(bd, nombre="Calentamiento", bloques=[("Dedos", 10), ("Escalas <b>", 15)])
        sesion_de(bd, rutina, "preparada", meta="Tocar limpio")
        token = sesion_en_curso(ana, rutina)
        html = ana.get(f"/sesion/{token}").html
        assert '<h1 class="sesion-titulo">Calentamiento</h1>' in html
        assert '<p class="sesion-meta" id="sesion-meta">Meta: Tocar limpio</p>' in html
        assert '<span class="cronometro-valor" id="cronometro">00:00</span>' in html
        assert 'role="timer"' in html
        assert '<p class="progreso-bloques" id="contador-bloques" role="status">0 de 2 bloques</p>' in html
        assert [(f[0], f[3], f[4], f[5]) for f in filas_de_bloques_de_sesion(html)] == [
            (False, False, "Dedos", 10), (False, False, "Escalas &lt;b&gt;", 15)]
        assert 'id="notas"' in html and '<p class="contador-notas" id="contador-notas">0/1000</p>' in html
        assert 'id="btn-guardar-nota"' in html
        assert re.search(r'<button type="button" class="boton boton-grande boton-bloque boton-finalizar" id="btn-finalizar">Finalizar sesión</button>', html)
        assert '<dialog class="dialogo" id="dialogo-finalizar"' in html and "Seguir practicando" in html
        assert '<script src="/static/js/sesion.js' in html
        assert "La sesión necesita JavaScript" in html

    def test_sin_meta_dice_sin_meta(self, ana, bd):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        assert '<p class="sesion-meta" id="sesion-meta">Sin meta</p>' in ana.get(f"/sesion/{token}").html

    def test_trae_las_direcciones_y_las_horas_para_el_cronometro(self, ana, bd, reloj):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        reloj.avanzar(90)
        html = ana.get(f"/sesion/{token}").html
        inicio = int(datetime(2026, 11, 27, 16, 0, tzinfo=timezone.utc).timestamp() * 1000)
        assert f'data-inicio="{inicio}"' in html and f'data-ahora="{inicio + 90_000}"' in html
        assert f'data-url-completar="/completar_bloque/{token}"' in html
        assert f'data-url-nota="/guardar_nota/{token}"' in html
        assert f'data-url-finalizar="/finalizar_sesion/{token}"' in html

    @pytest.mark.parametrize("segundos,texto", [(0, "00:00"), (59, "00:59"), (125, "02:05"), (3599, "59:59"),
                                                (3600, "1:00:00"), (3725, "1:02:05")])
    def test_el_cronometro_arranca_con_el_tiempo_ya_transcurrido(self, ana, bd, reloj, segundos, texto):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        reloj.avanzar(segundos)
        assert f'id="cronometro">{texto}</span>' in ana.get(f"/sesion/{token}").html

    def test_los_bloques_marcados_vuelven_marcados_y_cuentan(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5), ("B", 5), ("C", 5)])
        token = sesion_en_curso(ana, rutina)
        for bloque in ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[:2]:
            completar(ana, token, bloque)
        html = ana.get(f"/sesion/{token}").html
        assert [(f[0], f[3]) for f in filas_de_bloques_de_sesion(html)] == [(True, True), (True, True), (False, False)]
        assert 'role="status">2 de 3 bloques</p>' in html
        assert html.count('<span class="bloque-marca" aria-hidden="true">✓</span>') == 2
        assert html.count('<span class="bloque-marca" aria-hidden="true" hidden>✓</span>') == 1

    def test_con_un_solo_bloque_el_contador_va_en_singular(self, ana, bd):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        assert "0 de 1 bloque</p>" in ana.get(f"/sesion/{token}").html

    def test_la_nota_guardada_vuelve_al_abrir_la_pantalla(self, ana, bd):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        guardar_nota(ana, token, "Me costó el cambio</textarea><script>alert(1)</script>")
        html = ana.get(f"/sesion/{token}").html
        assert "<script>alert(1)</script>" not in html
        assert "Me costó el cambio&lt;/textarea&gt;&lt;script&gt;alert(1)&lt;/script&gt;</textarea>" in html
        assert f'id="contador-notas">{len("Me costó el cambio</textarea><script>alert(1)</script>")}/1000</p>' in html

    def test_si_la_rutina_se_elimino_no_hay_bloques_pero_se_puede_finalizar(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Se borrará", bloques=[("A", 5), ("B", 5)])
        token = sesion_en_curso(ana, rutina)
        assert ana.post(f"/borrar_rutina/{rutina['token']}").estado == 303
        html = ana.get(f"/sesion/{token}").html
        assert '<h1 class="sesion-titulo">Se borrará</h1>' in html
        assert "Esta rutina ya no tiene bloques. Puedes finalizar la sesión para guardar tu tiempo" in html
        assert 'id="lista-bloques-sesion"' not in html and "0 de 0 bloques" in html
        assert ana.get(f"/sesion/{token}").estado == 200

    def test_una_sesion_preparada_manda_a_su_rutina(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        preparada = sesion_de(bd, rutina, "preparada", meta="Meta")
        respuesta = ana.get(f"/sesion/{preparada['token']}")
        assert respuesta.estado == 303 and respuesta.ubicacion == f"/ver_rutina/{rutina['token']}"

    def test_una_sesion_preparada_sin_rutina_manda_a_la_lista(self, ana, bd):
        preparada = sesion_de(bd, None, "preparada")
        assert ana.get(f"/sesion/{preparada['token']}").ubicacion == "/rutinas"

    def test_una_sesion_finalizada_muestra_su_resumen(self, ana, bd):
        rutina = crear_rutina(bd, nombre="Escalas", bloques=[("A", 5), ("B", 5), ("C", 5)])
        terminada = sesion_de(bd, rutina, "finalizada", fecha_fin="2026-11-27T16:25:05.000+00:00",
                              duracion_segundos=1505, bloques_completados=2, bloques_totales=3)
        pagina = ana.get(f"/sesion/{terminada['token']}")
        assert pagina.estado == 200
        html = pagina.html
        assert '<h1 class="sesion-titulo">Escalas</h1>' in html
        assert '<h2 class="resumen-titulo" id="resumen-titulo">Sesión guardada</h2>' in html
        assert '<p class="resumen-dato">Duración: 25:05</p>' in html
        assert '<p class="resumen-dato">Bloques completados: 2 de 3</p>' in html
        assert '<a class="boton" href="/historial">Ver historial</a>' in html
        assert '<a class="boton boton-secundario" href="/rutinas">Volver a mis rutinas</a>' in html
        assert "btn-finalizar" not in html and "cronometro" not in html

    def test_fallo_de_la_base_muestra_el_codigo_e512(self, ana, bd, caplog):
        token = sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = ana.get(f"/sesion/{token}")
        assert respuesta.estado == 500 and "Código: E512" in respuesta.html


# =========================================================================== RF53
def completar(nav, token_sesion, bloque, completado="1"):
    return nav.post(f"/completar_bloque/{token_sesion}", {"bloque": bloque["token"], "completado": completado}, ajax=True)


class TestRF53CompletarBloque:
    def preparar(self, ana, bd, n=3):
        rutina = crear_rutina(bd, bloques=[(f"B{i}", 5 + i) for i in range(n)])
        return rutina, sesion_en_curso(ana, rutina), ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])

    def test_marca_el_bloque_y_regresa_el_contador(self, ana, bd, reloj):
        rutina, token, bloques = self.preparar(ana, bd)
        respuesta = completar(ana, token, bloques[1])
        assert respuesta.estado == 200 and respuesta.cabecera("Content-Type").startswith("application/json")
        assert respuesta.json == {"ok": True, "completado": True, "completados": 1, "totales": 3, "contador": "1 de 3 bloques"}
        assert [(f["nombre"], f["completado"]) for f in bloques_de(bd, rutina)] == [("B0", 0), ("B1", 1), ("B2", 0)]
        assert filas(bd, "bloques_rutina", nombre="B1")[0]["fecha_completado"] == "2026-11-27T16:00:00+00:00"

    def test_desmarcar_borra_la_fecha_y_baja_el_contador(self, ana, bd):
        rutina, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[0])
        completar(ana, token, bloques[1])
        respuesta = completar(ana, token, bloques[0], "0")
        assert respuesta.json == {"ok": True, "completado": False, "completados": 1, "totales": 3, "contador": "1 de 3 bloques"}
        fila = filas(bd, "bloques_rutina", nombre="B0")[0]
        assert (fila["completado"], fila["fecha_completado"]) == (0, None)

    def test_marcar_dos_veces_el_mismo_bloque_no_lo_cuenta_doble(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[0])
        assert completar(ana, token, bloques[0]).json["completados"] == 1

    def test_marcar_todos_cuenta_todos(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd)
        resultados = [completar(ana, token, b).json for b in bloques]
        assert [r["contador"] for r in resultados] == ["1 de 3 bloques", "2 de 3 bloques", "3 de 3 bloques"]

    def test_con_un_solo_bloque_el_contador_va_en_singular(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd, 1)
        assert completar(ana, token, bloques[0]).json["contador"] == "1 de 1 bloque"

    def test_solo_el_valor_1_marca(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd)
        for valor in ("", "2", "true", "si"):
            assert completar(ana, token, bloques[0], valor).json["completado"] is False
        assert filas(bd, "bloques_rutina", nombre="B0")[0]["completado"] == 0

    def test_el_avance_se_conserva_al_recargar(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[2])
        assert [f[3] for f in filas_de_bloques_de_sesion(ana.get(f"/sesion/{token}").html)] == [False, False, True]

    @pytest.mark.parametrize("estado", ["finalizada", "preparada"])
    def test_si_la_sesion_ya_no_esta_en_curso_se_rechaza_con_409(self, ana, bd, estado):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion = sesion_de(bd, rutina, estado, duracion_segundos=60, bloques_completados=0, bloques_totales=1)
        bloque = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])[0]
        respuesta = completar(ana, sesion["token"], bloque)
        assert respuesta.estado == 409
        assert respuesta.json == {"ok": False, "mensaje": "La sesión ya no está en curso"}
        assert filas(bd, "bloques_rutina")[0]["completado"] == 0

    def test_un_bloque_de_otra_rutina_no_se_marca(self, ana, bd):
        _, token, _ = self.preparar(ana, bd)
        otra = crear_rutina(bd, nombre="Otra", bloques=[("Ajeno", 5)])
        ajeno = ModelBloquesRutina().obtenerBloques(otra["id_rutina"])[0]
        respuesta = completar(ana, token, ajeno)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}
        assert filas(bd, "bloques_rutina", nombre="Ajeno")[0]["completado"] == 0

    def test_un_bloque_de_otro_usuario_no_se_marca(self, ana, luis, bd):
        _, token, _ = self.preparar(ana, bd)
        ajena = crear_rutina(bd, "luis@correo.com", "De Luis", bloques=[("Ajeno", 5)])
        assert completar(ana, token, ModelBloquesRutina().obtenerBloques(ajena["id_rutina"])[0]).estado == 404
        assert filas(bd, "bloques_rutina", nombre="Ajeno")[0]["completado"] == 0

    @pytest.mark.parametrize("bloque", [None, "", "999:firma-falsa", "x"])
    def test_sin_bloque_o_con_un_token_invalido_da_no_encontrado(self, ana, bd, bloque):
        _, token, _ = self.preparar(ana, bd)
        datos = {"completado": "1"} if bloque is None else {"bloque": bloque, "completado": "1"}
        respuesta = ana.post(f"/completar_bloque/{token}", datos, ajax=True)
        assert respuesta.estado == 404 and respuesta.json == {"ok": False, "mensaje": "No encontrado"}

    def test_fallo_de_la_base_responde_con_e513(self, ana, bd, caplog):
        _, token, bloques = self.preparar(ana, bd)
        bd.tablas_con_fallo.add("bloques_rutina")
        respuesta = completar(ana, token, bloques[0])
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E513"
        assert "E513" in caplog.text


# =========================================================================== RF54
def guardar_nota(nav, token_sesion, nota):
    return nav.post(f"/guardar_nota/{token_sesion}", {"nota": nota}, ajax=True)


MSG_NOTA_LARGA = "La nota no puede tener más de 1000 caracteres"


class TestRF54GuardarNota:
    def sesion(self, ana, bd):
        return sesion_en_curso(ana, crear_rutina(bd, bloques=[("A", 5)]))

    def test_guarda_la_nota_en_la_sesion(self, ana, bd):
        token = self.sesion(ana, bd)
        respuesta = guardar_nota(ana, token, "Me costó el cambio de acordes")
        assert respuesta.estado == 200 and respuesta.cabecera("Content-Type").startswith("application/json")
        assert respuesta.json == {"ok": True, "mensaje": "Nota guardada"}
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] == "Me costó el cambio de acordes"

    def test_la_nota_nueva_reemplaza_a_la_anterior(self, ana, bd):
        token = self.sesion(ana, bd)
        guardar_nota(ana, token, "Primera")
        guardar_nota(ana, token, "Segunda")
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] == "Segunda"

    def test_quita_los_espacios_y_normaliza_los_saltos_de_linea(self, ana, bd):
        token = self.sesion(ana, bd)
        guardar_nota(ana, token, "  Línea 1\r\nLínea 2\rLínea 3  ")
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] == "Línea 1\nLínea 2\nLínea 3"

    def test_acepta_1000_caracteres(self, ana, bd):
        token = self.sesion(ana, bd)
        assert guardar_nota(ana, token, "n" * 1000).estado == 200
        assert len(filas(bd, "sesiones_practica")[0]["notas_personales"]) == 1000

    def test_1001_caracteres_se_rechazan(self, ana, bd):
        token = self.sesion(ana, bd)
        respuesta = guardar_nota(ana, token, "n" * 1001)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa la nota", "errores": {"nota": MSG_NOTA_LARGA}}
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] is None

    def test_un_salto_de_linea_de_windows_cuenta_como_un_solo_caracter(self, ana, bd):
        token = self.sesion(ana, bd)
        assert guardar_nota(ana, token, "x\r\n" * 500).estado == 200                  # 999 caracteres ya normalizada
        assert guardar_nota(ana, token, "x\r\n" * 501).json["errores"] == {"nota": MSG_NOTA_LARGA}   # 1001

    def test_los_emojis_cuentan_como_un_caracter(self, ana, bd):
        token = self.sesion(ana, bd)
        assert guardar_nota(ana, token, "😀" * 1000).estado == 200
        assert guardar_nota(ana, token, "😀" * 1001).estado == 400

    @pytest.mark.parametrize("nota", ["", "    ", "\r\n\r\n"])
    def test_una_nota_vacia_no_se_guarda(self, ana, bd, nota):
        token = self.sesion(ana, bd)
        respuesta = guardar_nota(ana, token, nota)
        assert respuesta.estado == 400
        assert respuesta.json == {"ok": False, "mensaje": "Revisa la nota", "errores": {"nota": "Escribe una nota para guardarla"}}

    def test_una_nota_invalida_no_cambia_la_ya_guardada(self, ana, bd):
        token = self.sesion(ana, bd)
        guardar_nota(ana, token, "Buena nota")
        assert guardar_nota(ana, token, "n" * 1001).estado == 400
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] == "Buena nota"

    @pytest.mark.parametrize("estado", ["finalizada", "preparada"])
    def test_si_la_sesion_ya_no_esta_en_curso_se_rechaza_con_409(self, ana, bd, estado):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion = sesion_de(bd, rutina, estado, duracion_segundos=60, bloques_completados=0, bloques_totales=1)
        respuesta = guardar_nota(ana, sesion["token"], "Tarde")
        assert respuesta.estado == 409
        assert respuesta.json == {"ok": False, "mensaje": "La sesión ya no está en curso"}
        assert filas(bd, "sesiones_practica")[0]["notas_personales"] is None

    def test_la_nota_queda_en_la_sesion_correcta(self, ana, bd):
        uno = crear_rutina(bd, nombre="Uno", bloques=[("A", 5)])
        terminada = sesion_de(bd, uno, "finalizada", duracion_segundos=60, bloques_completados=1, bloques_totales=1)
        token = sesion_en_curso(ana, uno)
        guardar_nota(ana, token, "Para la nueva")
        assert filas(bd, "sesiones_practica", id_sesion=terminada["id_sesion"])[0]["notas_personales"] is None
        assert [f["notas_personales"] for f in filas(bd, "sesiones_practica", estado="en_curso")] == ["Para la nueva"]

    def test_fallo_de_la_base_responde_con_e514(self, ana, bd, caplog):
        token = self.sesion(ana, bd)
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = guardar_nota(ana, token, "Nota")
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E514"
        assert "E514" in caplog.text


# =========================================================================== RF55
def finalizar(nav, token_sesion, **extra):
    return nav.post(f"/finalizar_sesion/{token_sesion}", extra, ajax=True)


class TestRF55FinalizarSesion:
    def preparar(self, ana, bd, minutos=(10, 15, 20)):
        rutina = crear_rutina(bd, nombre="Calentamiento", bloques=[(f"B{i}", m) for i, m in enumerate(minutos)])
        return rutina, sesion_en_curso(ana, rutina), ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])

    def test_guarda_la_duracion_que_calcula_el_servidor(self, ana, bd, reloj):
        _, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[0])
        completar(ana, token, bloques[1])
        reloj.avanzar(1505)
        respuesta = finalizar(ana, token)
        assert respuesta.estado == 200 and respuesta.cabecera("Content-Type").startswith("application/json")
        datos = respuesta.json
        assert datos["ok"] is True and datos["mensaje"] == "Sesión guardada" and datos["ya_finalizada"] is False
        assert (datos["duracion_segundos"], datos["duracion"], datos["completados"], datos["totales"]) == (1505, "25:05", 2, 3)
        fila = filas(bd, "sesiones_practica")[0]
        assert fila["estado"] == "finalizada"
        assert fila["fecha_fin"] == "2026-11-27T16:25:05.000+00:00"
        assert (fila["duracion_segundos"], fila["bloques_completados"], fila["bloques_totales"]) == (1505, 2, 3)

    def test_trae_el_resumen_ya_armado(self, ana, bd, reloj):
        _, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[0])
        reloj.avanzar(65)
        html = finalizar(ana, token).json["html"]
        assert '<h2 class="resumen-titulo" id="resumen-titulo">Sesión guardada</h2>' in html
        assert "Duración: 01:05" in html and "Bloques completados: 1 de 3" in html
        assert '<a class="boton" href="/historial">Ver historial</a>' in html
        assert '<a class="boton boton-secundario" href="/rutinas">Volver a mis rutinas</a>' in html

    def test_la_duracion_no_la_decide_el_navegador(self, ana, bd, reloj):
        _, token, _ = self.preparar(ana, bd)
        reloj.avanzar(120)
        datos = finalizar(ana, token, duracion_segundos="99999", duracion="99999", fecha_fin="2030-01-01",
                          bloques_completados="3", estado="en_curso").json
        assert datos["duracion_segundos"] == 120 and datos["completados"] == 0
        assert filas(bd, "sesiones_practica")[0]["duracion_segundos"] == 120

    def test_los_segundos_sobrantes_se_descartan(self, ana, bd, reloj):
        _, token, _ = self.preparar(ana, bd)
        reloj.avanzar(59.9)
        assert finalizar(ana, token).json["duracion_segundos"] == 59

    def test_sin_bloques_completados_tambien_se_guarda(self, ana, bd, reloj):
        _, token, _ = self.preparar(ana, bd)
        reloj.avanzar(30)
        datos = finalizar(ana, token).json
        assert (datos["completados"], datos["totales"]) == (0, 3)
        assert "Bloques completados: 0 de 3" in datos["html"]

    def test_una_hora_se_muestra_con_horas(self, ana, bd, reloj):
        _, token, _ = self.preparar(ana, bd)
        reloj.avanzar(3725)
        assert finalizar(ana, token).json["duracion"] == "1:02:05"

    def test_finalizar_otra_vez_no_modifica_lo_guardado(self, ana, bd, reloj):
        _, token, bloques = self.preparar(ana, bd)
        completar(ana, token, bloques[0])
        reloj.avanzar(300)
        primera = finalizar(ana, token).json
        guardado = copy.deepcopy(filas(bd, "sesiones_practica")[0])
        reloj.avanzar(500)
        segunda = finalizar(ana, token)
        assert segunda.estado == 200
        assert segunda.json["ya_finalizada"] is True and segunda.json["mensaje"] == "La sesión ya estaba guardada"
        assert (segunda.json["duracion_segundos"], segunda.json["completados"], segunda.json["totales"]) == (300, 1, 3)
        assert segunda.json["duracion"] == primera["duracion"] == "05:00"
        assert filas(bd, "sesiones_practica")[0] == guardado

    def test_si_otra_pestana_la_finalizo_justo_antes_muestra_lo_ya_guardado(self, ana, bd, monkeypatch):
        _, token, _ = self.preparar(ana, bd)

        def otra_pestana(self, id_sesion, id_usuario, *args, **kwargs):
            fila = next(f for f in bd.filas("sesiones_practica") if f["id_sesion"] == id_sesion)
            fila.update(estado="finalizada", fecha_fin="2026-11-27T16:12:57.000+00:00", duracion_segundos=777,
                        bloques_completados=1, bloques_totales=3)
            return None                                   # la sentencia con «AND estado = 'en_curso'» ya no encontró la fila

        monkeypatch.setattr(ModelSesionesPractica, "finalizarSesion", otra_pestana)
        datos = finalizar(ana, token).json
        assert datos["ya_finalizada"] is True and datos["mensaje"] == "La sesión ya estaba guardada"
        assert (datos["duracion"], datos["completados"], datos["totales"]) == ("12:57", 1, 3)
        assert filas(bd, "sesiones_practica")[0]["duracion_segundos"] == 777

    def test_el_modelo_no_modifica_una_sesion_que_ya_no_esta_en_curso(self, bd, ana):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        terminada = sesion_de(bd, rutina, "finalizada", fecha_fin="2026-11-27T16:10:00.000+00:00",
                              duracion_segundos=600, bloques_completados=1, bloques_totales=1)
        antes = copy.deepcopy(filas(bd, "sesiones_practica")[0])
        assert ModelSesionesPractica().finalizarSesion(terminada["id_sesion"], terminada["id_usuario"],
                                                       "2030-01-01T00:00:00.000+00:00", 1, 0, 9) is None
        assert filas(bd, "sesiones_practica")[0] == antes

    def test_si_se_agregaron_bloques_durante_la_sesion_nunca_dice_mas_de_los_totales(self, ana, bd, reloj):
        rutina, token, _ = self.preparar(ana, bd, (5, 5))
        ModelBloquesRutina().insertarBloque(rutina["id_rutina"], "Agregado después", 5)
        for bloque in ModelBloquesRutina().obtenerBloques(rutina["id_rutina"]):
            completar(ana, token, bloque)
        datos = finalizar(ana, token).json
        assert (datos["completados"], datos["totales"]) == (3, 3)
        assert filas(bd, "sesiones_practica")[0]["bloques_totales"] == 3

    def test_si_se_quitaron_bloques_durante_la_sesion_los_totales_son_los_del_inicio(self, ana, bd, reloj):
        rutina, token, bloques = self.preparar(ana, bd)
        ana.post(f"/borrar_bloque/{bloques[2]['token']}", ajax=True)
        completar(ana, token, bloques[0])
        datos = finalizar(ana, token).json
        assert (datos["completados"], datos["totales"]) == (1, 3)

    def test_si_la_rutina_se_elimino_igual_guarda_el_tiempo(self, ana, bd, reloj):
        rutina, token, _ = self.preparar(ana, bd)
        reloj.avanzar(600)
        ana.post(f"/borrar_rutina/{rutina['token']}")
        datos = finalizar(ana, token).json
        assert (datos["duracion_segundos"], datos["completados"], datos["totales"]) == (600, 0, 3)
        fila = filas(bd, "sesiones_practica")[0]
        assert (fila["estado"], fila["id_rutina"], fila["nombre_rutina"]) == ("finalizada", None, "Calentamiento")

    def test_una_sesion_que_nunca_inicio_no_se_puede_finalizar(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        preparada = sesion_de(bd, rutina, "preparada", meta="Meta")
        respuesta = finalizar(ana, preparada["token"])
        assert respuesta.estado == 409 and respuesta.json == {"ok": False, "mensaje": "La sesión ya no está en curso"}
        assert filas(bd, "sesiones_practica")[0]["estado"] == "preparada"

    def test_despues_de_finalizar_ya_no_se_puede_marcar_ni_escribir(self, ana, bd):
        _, token, bloques = self.preparar(ana, bd)
        finalizar(ana, token)
        assert completar(ana, token, bloques[0]).estado == 409
        assert guardar_nota(ana, token, "Tarde").estado == 409

    def test_despues_de_finalizar_la_lista_ya_no_ofrece_continuar(self, ana, bd):
        _, token, _ = self.preparar(ana, bd)
        assert "Tienes una sesión en curso" in ana.get("/rutinas").html
        finalizar(ana, token)
        assert "Tienes una sesión en curso" not in ana.get("/rutinas").html

    def test_la_meta_se_usa_una_sola_vez(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        guardar_meta(ana, rutina, "Meta de hoy")
        token = sesion_en_curso(ana, rutina)
        finalizar(ana, token)
        assert 'name="meta" type="text" value=""' in ana.get(f"/ver_rutina/{rutina['token']}").html
        assert filas(bd, "sesiones_practica")[0]["meta"] == "Meta de hoy"                 # el historial la conserva

    def test_fallo_de_la_base_responde_con_e515(self, ana, bd, caplog):
        _, token, _ = self.preparar(ana, bd)
        bd.tablas_con_fallo.add("sesiones_practica")
        respuesta = finalizar(ana, token)
        assert respuesta.estado == 500 and respuesta.json["codigo"] == "E515"
        assert "E515" in caplog.text


# =========================================================================== de principio a fin
class TestFlujoCompleto:
    def test_de_crear_la_rutina_a_ver_el_resumen_y_empezar_otra_sesion(self, ana, bd, reloj):
        # 1. Crear la rutina y armarla
        creada = ana.post("/crear_rutina", {"nombre": "Calentamiento", "descripcion": "Dedos sueltos"})
        rutina = ModelRutinas().obtenerRutinas(id_de(bd, "ana@correo.com"))[0]
        assert creada.ubicacion == f"/ver_rutina/{rutina['token']}"
        for nombre, minutos in (("Dedos", "10"), ("Escalas", "15"), ("Arpegios", "20")):
            assert agregar_bloque(ana, rutina, nombre, minutos).json["ok"] is True
        assert asignar_dia(ana, rutina, "5").json["mensaje"] == "Rutina asignada al viernes"
        assert guardar_meta(ana, rutina, "Tocar limpio").json["ok"] is True

        # 2. Aparece en la lista y en el planificador (hoy es viernes)
        assert "3 bloques" in ana.get("/rutinas").html and "45 min" in ana.get("/rutinas").html
        semana = ana.get("/planificador").html
        assert rutinas_por_dia(semana)["Viernes"] == ["Calentamiento"] and "etiqueta-hoy" in semana

        # 3. Iniciar y practicar
        token = sesion_en_curso(ana, rutina)
        pagina = ana.get(f"/sesion/{token}").html
        assert "Meta: Tocar limpio" in pagina and "0 de 3 bloques" in pagina
        assert "Tienes una sesión en curso: Calentamiento" in ana.get("/rutinas").html
        bloques = ModelBloquesRutina().obtenerBloques(rutina["id_rutina"])
        reloj.avanzar(600)
        completar(ana, token, bloques[0])
        completar(ana, token, bloques[1])
        assert guardar_nota(ana, token, "Los arpegios todavía me cuestan").json["ok"] is True

        # 4. Finalizar y volver a ver el resumen
        reloj.avanzar(900)
        resumen = finalizar(ana, token).json
        assert (resumen["duracion"], resumen["completados"], resumen["totales"]) == ("25:00", 2, 3)
        reabierta = ana.get(f"/sesion/{token}").html
        assert "Duración: 25:00" in reabierta and "Bloques completados: 2 de 3" in reabierta
        fila = filas(bd, "sesiones_practica")[0]
        assert (fila["estado"], fila["notas_personales"], fila["meta"]) == ("finalizada", "Los arpegios todavía me cuestan", "Tocar limpio")
        assert "Tienes una sesión en curso" not in ana.get("/rutinas").html

        # 5. Una sesión nueva de la misma rutina empieza limpia y la anterior se conserva
        nuevo = sesion_en_curso(ana, rutina)
        assert nuevo != token
        assert [f[3] for f in filas_de_bloques_de_sesion(ana.get(f"/sesion/{nuevo}").html)] == [False, False, False]
        assert "Sin meta" in ana.get(f"/sesion/{nuevo}").html
        assert sorted(f["estado"] for f in filas(bd, "sesiones_practica")) == ["en_curso", "finalizada"]

        # 6. Eliminar la rutina no borra el historial
        ana.post(f"/borrar_rutina/{rutina['token']}")
        terminada = filas(bd, "sesiones_practica", estado="finalizada")[0]
        assert (terminada["id_rutina"], terminada["nombre_rutina"], terminada["duracion_segundos"]) == (None, "Calentamiento", 1500)


# =========================================================================== reglas de la base de datos
class TestReglasDeLaBaseDeDatos:
    """Las reglas únicas de sql/chordvault.sql las aplica la base; la base falsa las imita, y aquí se comprueba que
    los controladores se apoyan en ellas cuando la revisión previa no alcanza a verlas."""

    def test_no_hay_dos_rutinas_con_el_mismo_nombre_del_mismo_usuario(self, bd, ana, luis):
        crear_rutina(bd, nombre="Escalas")
        with pytest.raises(APIError) as error:
            ModelRutinas().insertarRutina(id_de(bd, "ana@correo.com"), "ESCALAS", "", "2026-11-27T16:00:00+00:00")
        assert error.value.code == "23505"
        ModelRutinas().insertarRutina(id_de(bd, "luis@correo.com"), "Escalas", "", "2026-11-27T16:00:00+00:00")   # otro usuario: sí

    def test_no_hay_dos_sesiones_en_curso_del_mismo_usuario(self, bd, ana, luis):
        uno, dos = crear_rutina(bd, nombre="Uno"), crear_rutina(bd, nombre="Dos")
        primera = sesion_de(bd, uno, "en_curso")
        segunda = sesion_de(bd, dos, "preparada")
        with pytest.raises(APIError) as error:
            ModelSesionesPractica().iniciarSesion(segunda["id_sesion"], segunda["id_usuario"], "2026-11-27T16:00:00.000+00:00", 1)
        assert error.value.code == "23505"
        # otro usuario sí puede, y el mismo usuario también cuando la primera ya terminó
        sesion_de(bd, crear_rutina(bd, "luis@correo.com", "De Luis"), "en_curso", "luis@correo.com")
        filas(bd, "sesiones_practica", id_sesion=primera["id_sesion"])[0]["estado"] = "finalizada"
        assert ModelSesionesPractica().iniciarSesion(segunda["id_sesion"], segunda["id_usuario"],
                                                     "2026-11-27T16:00:00.000+00:00", 1)["estado"] == "en_curso"

    def test_crear_rutina_si_la_revision_previa_no_ve_el_duplicado_lo_detiene_la_base(self, ana, bd, monkeypatch):
        crear_rutina(bd, nombre="Escalas")
        monkeypatch.setattr(ModelRutinas, "nombreExiste", lambda *args, **kwargs: False)
        respuesta = ana.post("/crear_rutina", {"nombre": "escalas", "descripcion": ""})
        assert respuesta.estado == 200 and error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"
        assert len(filas(bd, "rutinas")) == 1

    def test_editar_rutina_si_la_revision_previa_no_ve_el_duplicado_lo_detiene_la_base(self, ana, bd, monkeypatch):
        crear_rutina(bd, nombre="Escalas")
        otra = crear_rutina(bd, nombre="Arpegios")
        monkeypatch.setattr(ModelRutinas, "nombreExiste", lambda *args, **kwargs: False)
        respuesta = ana.post(f"/editar_rutina/{otra['token']}", {"nombre": "ESCALAS", "descripcion": ""})
        assert respuesta.estado == 200 and error_de(respuesta.html, "nombre") == "Ya tienes una rutina con ese nombre"
        assert filas(bd, "rutinas", id_rutina=otra["id_rutina"])[0]["nombre"] == "Arpegios"

    def test_asignar_dia_si_la_revision_previa_no_ve_el_duplicado_lo_detiene_la_base(self, ana, bd, monkeypatch):
        rutina = crear_rutina(bd, dias=[2])
        monkeypatch.setattr(ModelRutinaDias, "existeDia", lambda *args, **kwargs: False)
        respuesta = asignar_dia(ana, rutina, "2")
        assert respuesta.estado == 400
        assert respuesta.json["errores"] == {"dia_semana": "Esta rutina ya está asignada a ese día"}
        assert len(filas(bd, "rutina_dias")) == 1

    @pytest.mark.parametrize("campos", [{"duracion_minutos": 0}, {"duracion_minutos": 121}, {"completado": 2}])
    def test_la_base_rechaza_bloques_que_rompen_sus_restricciones(self, bd, ana, campos):
        rutina = crear_rutina(bd)
        datos = {"id_rutina": rutina["id_rutina"], "nombre": "X", "duracion_minutos": 5, "orden": 1, "completado": 0, **campos}
        with pytest.raises(APIError) as error:
            ModelBloquesRutina().supabase.table("bloques_rutina").insert(datos).execute()
        assert error.value.code == "23514"

    def test_la_base_rechaza_un_dia_fuera_de_1_a_7(self, bd, ana):
        rutina = crear_rutina(bd)
        for dia in (0, 8):
            with pytest.raises(APIError) as error:
                ModelRutinaDias().insertarDia(rutina["id_rutina"], dia)
            assert error.value.code == "23514"


# =========================================================================== servicio y formato
class TestServicioPractica:
    def test_minutos_de_suma_la_duracion_de_los_bloques(self):
        assert practica.minutos_de([]) == 0
        assert practica.minutos_de([{"duracion_minutos": 10}, {"duracion_minutos": 15}, {"duracion_minutos": "5"}]) == 30

    @pytest.mark.parametrize("cantidad,texto", [(0, "0 bloques"), (1, "1 bloque"), (2, "2 bloques"), (20, "20 bloques")])
    def test_texto_de_bloques(self, cantidad, texto):
        assert practica.texto_bloques(cantidad) == texto

    @pytest.mark.parametrize("dias,texto", [([], "Sin días asignados"), ([3], "Mié"), ([3, 1], "Lun, Mié"),
                                            ([7, 6, 5, 4, 3, 2, 1], "Lun, Mar, Mié, Jue, Vie, Sáb, Dom"),
                                            ([2, 2], "Mar"), ([0, 8, 5], "Vie")])
    def test_texto_de_dias(self, dias, texto):
        assert practica.texto_dias(dias) == texto

    @pytest.mark.parametrize("completados,totales,texto", [(0, 1, "0 de 1 bloque"), (1, 1, "1 de 1 bloque"),
                                                          (2, 5, "2 de 5 bloques"), (0, 0, "0 de 0 bloques")])
    def test_contador_de_bloques(self, completados, totales, texto):
        assert practica.contador_bloques(completados, totales) == texto

    def test_contar_completados(self):
        assert practica.contar_completados([{"completado": 1}, {"completado": 0}, {"completado": 1}, {}]) == 2

    def test_segundos_transcurridos(self):
        ahora = datetime(2026, 11, 27, 16, 30, 0, tzinfo=timezone.utc)
        assert practica.segundos_transcurridos("2026-11-27T16:00:00.000+00:00", ahora) == 1800
        assert practica.segundos_transcurridos("2026-11-27T16:29:00.400+00:00", ahora) == 59            # hacia abajo
        assert practica.segundos_transcurridos("2026-11-27T17:00:00.000+00:00", ahora) == 0             # nunca negativo
        assert practica.segundos_transcurridos(None, ahora) == 0
        assert practica.segundos_transcurridos("no es una fecha", ahora) == 0
        assert practica.segundos_transcurridos("2026-11-27T10:00:00Z", ahora) == 6 * 3600 + 1800        # acepta la «Z»

    def test_milisegundos(self):
        assert practica.milisegundos("2026-11-27T16:00:00.250+00:00") == int(
            datetime(2026, 11, 27, 16, 0, 0, 250000, tzinfo=timezone.utc).timestamp() * 1000)
        assert practica.milisegundos(None) == 0 and practica.milisegundos("basura") == 0

    @pytest.mark.parametrize("texto,numero", [("1", 1), ("7", 7), (" 3 ", 3), ("0", None), ("8", None), ("", None),
                                              ("x", None), ("2.5", None), ("-1", None)])
    def test_dia_valido(self, texto, numero):
        assert practica.dia_valido(texto) == numero

    def test_errores_de_bloque(self):
        assert practica.errores_de_bloque("Escalas", "15", 3) == (15, {})
        duracion, errores = practica.errores_de_bloque("", "x", 20)
        assert duracion is None and set(errores) == {"nombre", "duracion", "general"}

    @pytest.mark.parametrize("segundos,texto", [(0, "00:00"), (5, "00:05"), (65, "01:05"), (3599, "59:59"), (3600, "1:00:00"),
                                                (3725, "1:02:05"), (36000, "10:00:00"), (-5, "00:00"), (None, "00:00")])
    def test_cronometro(self, segundos, texto):
        assert formato.cronometro(segundos) == texto

    @pytest.mark.parametrize("minutos,texto", [(0, "0 min"), (1, "1 min"), (59, "59 min"), (60, "1 h 0 min"),
                                               (75, "1 h 15 min"), (125, "2 h 5 min")])
    def test_minutos_texto(self, minutos, texto):
        assert formato.minutos_texto(minutos) == texto


# =========================================================================== rutina.js y sesion.js
class TestContratoDelJavaScript:
    """rutina.js y sesion.js deben contener los textos y las reglas del requerimiento (no se pueden ejecutar aquí)."""

    @pytest.fixture(scope="class")
    def rutina(self):
        return (RAIZ / "static" / "js" / "rutina.js").read_text(encoding="utf-8")

    @pytest.fixture(scope="class")
    def sesion(self):
        return (RAIZ / "static" / "js" / "sesion.js").read_text(encoding="utf-8")

    @pytest.mark.parametrize("texto", [
        "El nombre del bloque es obligatorio", "El nombre no puede tener más de ",                          # RF46
        "La duración debe ser un número entero de 1 a 120 minutos", "Una rutina puede tener hasta ",
        "Bloque agregado", "No se pudo agregar el bloque. ",
        "Esta rutina aún no tiene bloques. Agrega el primero",
        "Se eliminará el bloque «", " min). Esta acción no se puede deshacer", "Bloque eliminado",           # RF47
        "No se pudo eliminar el bloque. ",
        "Selecciona un día", "No se pudo asignar el día. ",                                                  # RF48
        "Esta rutina aún no está asignada a ningún día", "Día quitado", "No se pudo quitar el día. ",        # RF49
        "Escribe una meta para guardarla", "La meta no puede tener más de ", "Meta guardada",                # RF51
        "No se pudo guardar la meta. ", "Revisa tu conexión e inténtalo de nuevo", "No encontrado",
    ])
    def test_rutina_js_trae_los_textos_del_requerimiento(self, rutina, texto):
        assert texto in rutina

    @pytest.mark.parametrize("texto", [
        "No se pudo guardar el avance. Inténtalo de nuevo",                                                  # RF53
        "No se pudo guardar la nota. Inténtalo de nuevo", "Escribe una nota para guardarla",                 # RF54
        "La nota no puede tener más de ", "Nota guardada",
        "No se pudo guardar la sesión. Inténtalo de nuevo",                                                  # RF55
        "¿Finalizar la sesión? Se guardarán ", " de práctica", "La sesión ya no está en curso",
    ])
    def test_sesion_js_trae_los_textos_del_requerimiento(self, sesion, texto):
        assert texto in sesion

    def test_rutina_js_usa_los_mismos_limites_que_el_servidor(self, rutina):
        assert "MAX_NOMBRE = 60" in rutina and "MAX_META = 150" in rutina
        assert "/^[0-9]{1,9}$/" in rutina and "numero < 1 || numero > 120" in rutina
        assert "|| 20" in rutina                                     # el máximo de bloques llega en data-max-bloques
        assert "Array.from(texto).length" in rutina                  # cuenta letras como Python

    def test_sesion_js_usa_el_cronometro_y_los_limites_del_requerimiento(self, sesion):
        for pieza in ("INTERVALO_MS = 1000", "MAX_NOTA = 1000", "setInterval", "visibilitychange", "Array.from(texto).length",
                      "data-inicio", "data-ahora"):
            assert pieza in sesion, pieza

    @pytest.mark.parametrize("script", ["rutina.js", "sesion.js"])
    def test_no_define_colores(self, script):
        js = (RAIZ / "static" / "js" / script).read_text(encoding="utf-8")
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", js)

    @pytest.mark.parametrize("script", ["rutina.js", "sesion.js"])
    def test_no_usa_eval_ni_html_en_linea_con_datos_del_usuario(self, script):
        js = (RAIZ / "static" / "js" / script).read_text(encoding="utf-8")
        assert "eval(" not in js and "new Function" not in js and "document.write" not in js
        asignaciones = {valor.strip() for valor in re.findall(r"\.innerHTML\s*=\s*([^;]+);", js)}
        assert asignaciones <= {"''", "respuesta.html", "html"}, asignaciones      # solo vacío o HTML que escapó el servidor

    @pytest.mark.parametrize("script", ["rutina.js", "sesion.js"])
    def test_es_un_script_normal_sin_modulos_ni_dependencias_externas(self, script):
        js = (RAIZ / "static" / "js" / script).read_text(encoding="utf-8")
        assert js.count("(function () {") == 1 and "'use strict'" in js
        assert "import " not in js and "require(" not in js and "http://" not in js and "https://" not in js

    def test_las_paginas_cargan_solo_su_script(self, ana, bd):
        rutina = crear_rutina(bd, bloques=[("A", 5)])
        sesion = sesion_en_curso(ana, rutina)
        detalle = ana.get(f"/ver_rutina/{rutina['token']}").html
        pantalla = ana.get(f"/sesion/{sesion}").html
        assert "/static/js/rutina.js" in detalle and "/static/js/sesion.js" not in detalle
        assert "/static/js/sesion.js" in pantalla and "/static/js/rutina.js" not in pantalla
        for html in (detalle, pantalla):
            assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)          # ningún script en línea (CSP)
            assert not re.search(r"\son(click|submit|change|load)=", html)
