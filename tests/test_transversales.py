"""Reglas transversales (RNT01, RNT02, RNT06, RNT07) y cabeceras de seguridad."""
import time

import pytest

from conftest import Navegador, aviso
from mvc.services import seguridad, sesion
from mvc.models import model_usuarios

RUTAS_PRIVADAS_GET = ["/", "/index", "/mi_cuenta", "/editar_cuenta", "/cambiar_password", "/eliminar_cuenta",
                      "/ruta-que-no-existe"]


# ============================================================================ RNT01
class TestRNT01ControlDeAcceso:
    @pytest.mark.parametrize("ruta", RUTAS_PRIVADAS_GET)
    def test_ruta_privada_sin_sesion_redirige_con_mensaje(self, cliente, ruta):
        r = cliente.get(ruta)
        assert r.estado == 303 and r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) == "Inicia sesión para continuar"

    @pytest.mark.parametrize("ruta", ["/login", "/registro", "/aviso_privacidad"])
    def test_rutas_publicas(self, cliente, ruta):
        assert cliente.get(ruta).estado == 200

    @pytest.mark.parametrize("ruta", ["/login", "/registro"])
    def test_con_sesion_login_y_registro_redirigen_a_index(self, cliente, ruta):
        cliente.entrar()
        r = cliente.get(ruta)
        assert r.estado == 303 and r.ubicacion == "/index"

    def test_cookie_alterada_se_trata_como_sin_sesion(self, cliente):
        cliente.entrar()
        valor = cliente.cookies["cv_sesion"]
        cliente.cookies["cv_sesion"] = valor[:-3] + ("abc" if not valor.endswith("abc") else "xyz")
        assert cliente.get("/index").ubicacion == "/login"

    def test_cookie_firmada_con_otra_clave_no_sirve(self, cliente):
        import base64
        import hashlib
        import hmac
        import json
        carga = {"uid": 1, "tema": "claro", "csrf": "x", "exp": int(time.time()) + 999}
        cuerpo = base64.urlsafe_b64encode(json.dumps(carga, separators=(",", ":")).encode()).decode().rstrip("=")
        firma = hmac.new(b"otra-clave-distinta", b"cookie|" + cuerpo.encode(), hashlib.sha256).hexdigest()
        cliente.cookies["cv_sesion"] = f"{cuerpo}.{firma}"
        assert cliente.get("/index").ubicacion == "/login"

    def test_cookie_vencida(self, cliente):
        cliente.entrar()
        vencida = seguridad.firmar_datos({"uid": 1, "tema": "claro", "csrf": "x", "exp": int(time.time()) - 5})
        cliente.cookies["cv_sesion"] = vencida
        assert cliente.get("/index").ubicacion == "/login"

    def test_la_sesion_dura_8_horas(self, cliente):
        cliente.entrar()
        datos = seguridad.leer_datos_firmados(cliente.cookies["cv_sesion"])
        assert 8 * 3600 - 120 <= datos["exp"] - time.time() <= 8 * 3600 + 5

    def test_cache_control_no_store_en_rutas_privadas(self, cliente):
        cliente.entrar()
        for ruta in ("/index", "/mi_cuenta", "/ruta-que-no-existe"):
            assert cliente.get(ruta).cabecera("Cache-Control") == "no-store", ruta

    def test_sesion_con_cuenta_borrada_ya_no_entra(self, cliente, bd):
        cliente.entrar()
        bd.tablas["usuarios"].clear()
        assert cliente.get("/index").ubicacion == "/login"


# ============================================================================ RNT02
class TestRNT02NoEncontrado:
    def test_ruta_desconocida_con_sesion_da_404_con_pantalla(self, cliente):
        cliente.entrar()
        r = cliente.get("/no-existe")
        assert r.estado == 404 and "No encontrado" in r.html

    def test_id_firmado_alterado_da_404(self, cliente):
        cliente.entrar()
        assert seguridad.validar_hash("12:abc") is None
        assert seguridad.validar_hash(seguridad.generar_hash(12)) == 12
        assert seguridad.validar_hash("12:" + "0" * 64) is None
        assert seguridad.validar_hash("../../etc/passwd") is None


# ============================================================================ RNT06
class TestRNT06Csrf:
    def test_post_sin_token_se_rechaza(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Hackeado", "correo": "ana@correo.com", "instrumento": "Guitarra"},
                         csrf=False)
        assert r.estado == 400
        assert "La solicitud no es válida. Recarga la página e inténtalo de nuevo" in r.html
        assert bd.filas("usuarios")[0]["nombre"] == "Ana López"        # la acción no se ejecutó

    def test_token_equivocado(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Hackeado", "correo": "ana@correo.com", "instrumento": "Guitarra"},
                         csrf="token-inventado")
        assert r.estado == 400
        assert bd.filas("usuarios")[0]["nombre"] == "Ana López"

    def test_token_de_otra_sesion(self, app, cliente, bd):
        cliente.entrar()
        otro = Navegador(app).entrar(nombre="Beto", correo="beto@correo.com")
        token_de_beto = otro.csrf()
        r = cliente.post("/editar_cuenta", {"nombre": "Hackeado", "correo": "ana@correo.com", "instrumento": "Guitarra"},
                         csrf=token_de_beto)
        assert r.estado == 400

    def test_login_y_registro_tambien_exigen_token(self, cliente, bd):
        r = cliente.post("/registro", {"nombre": "Ana", "correo": "ana@correo.com", "password": "Clave1234",
                                       "confirmar": "Clave1234", "aviso": "1"}, csrf=False)
        assert r.estado == 400 and bd.filas("usuarios") == []
        assert cliente.post("/login", {"correo": "a@b.com", "password": "x"}, csrf=False).estado == 400

    def test_respuesta_json_para_javascript(self, cliente):
        cliente.entrar()
        r = cliente.post("/cambiar_tema", {"tema": "oscuro"}, csrf=False, ajax=True)
        assert r.estado == 400 and r.json["ok"] is False

    def test_acciones_que_modifican_no_aceptan_get(self, cliente):
        cliente.entrar()
        for ruta in ("/cerrar_sesion", "/cambiar_tema"):
            assert cliente.get(ruta).estado == 405, ruta

    def test_todos_los_formularios_post_llevan_el_campo_csrf(self, cliente):
        for ruta in ("/login", "/registro"):
            assert 'name="csrf"' in cliente.get(ruta).html, ruta
        cliente.entrar()
        for ruta in ("/index", "/editar_cuenta", "/cambiar_password", "/eliminar_cuenta"):
            html = cliente.get(ruta).html
            assert html.count('method="post"') == html.count('name="csrf"') - html.count('<meta name="csrf"'), ruta

    def test_xss_en_atributos(self, cliente):
        r = cliente.registrar(nombre='"><script>alert(1)</script>', correo="mal")
        assert "<script>alert(1)</script>" not in r.html
        assert "&#34;&gt;&lt;script&gt;" in r.html or "&quot;&gt;&lt;script&gt;" in r.html


# ============================================================================ RNT07
class TestRNT07Errores:
    def test_el_usuario_solo_ve_el_mensaje_con_codigo(self, cliente, monkeypatch):
        def explota(self, *_a, **_k):
            raise RuntimeError("SELECT * FROM usuarios WHERE correo='ana@correo.com' falló en /srv/app/secreto.py")
        cliente.entrar()
        monkeypatch.setattr(model_usuarios.ModelUsuarios, "buscarPerfil", explota)
        r = cliente.get("/mi_cuenta")
        assert r.estado == 500
        assert "No pudimos completar la operación. Código: E106. Inténtalo de nuevo." in r.html
        for prohibido in ("SELECT", "RuntimeError", "secreto.py", "Traceback", "ana@correo.com"):
            assert prohibido not in r.html

    def test_el_log_lleva_codigo_y_usuario_pero_no_correos_ni_contrasenas(self, cliente, monkeypatch, caplog):
        def explota(self, *_a, **_k):
            raise RuntimeError("fallo con ana@correo.com")
        cliente.entrar()
        monkeypatch.setattr(model_usuarios.ModelUsuarios, "buscarPerfil", explota)
        cliente.get("/mi_cuenta")
        texto = caplog.text
        assert "E106" in texto and "usuario=1" in texto
        assert "ana@correo.com" not in texto and "Clave1234" not in texto

    def test_error_no_controlado_e999(self, cliente, monkeypatch):
        cliente.entrar()

        def explota():
            raise ValueError("fallo fuera de un controlador")
        monkeypatch.setattr(sesion, "escribir_cookie", lambda: None)
        monkeypatch.setattr("mvc.services.pipeline._revisar_tamano", explota)
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "ana@correo.com", "instrumento": "Guitarra"})
        assert r.estado == 500
        assert "Código: E999" in r.html and "ValueError" not in r.html

    def test_codigos_por_modulo(self):
        from mvc.services.errores import codigo_rf
        assert codigo_rf("RF03") == "E103"
        assert codigo_rf("RF14") == "E203"
        assert codigo_rf(11) == "E111"
        assert codigo_rf("RF12") == "E201"
        assert codigo_rf("RF19") == "E301"
        assert codigo_rf("RF27") == "E401"
        assert codigo_rf("RF41") == "E501"
        assert codigo_rf("RF56") == "E601"
        assert codigo_rf("RF61") == "E606"
        assert codigo_rf("RF99") == "E999"


# ============================================================================ cabeceras
class TestCabeceras:
    def test_cabeceras_de_seguridad(self, cliente):
        r = cliente.get("/login")
        assert r.cabecera("X-Content-Type-Options") == "nosniff"        # RTT07.5
        assert "script-src 'self'" in r.cabecera("Content-Security-Policy")
        assert r.cabecera("X-Frame-Options") == "SAMEORIGIN"

    def test_la_cookie_de_sesion_es_httponly_y_samesite(self, cliente):
        r = cliente.get("/login")
        galleta = [c for c in r.cabeceras_todas("Set-Cookie") if c.startswith("cv_sesion=")][0]
        assert "HttpOnly" in galleta and "SameSite=Lax" in galleta

    def test_las_paginas_traen_viewport_para_celular(self, cliente):
        html = cliente.get("/login").html
        assert 'name="viewport" content="width=device-width, initial-scale=1' in html
        assert 'lang="es-MX"' in html and 'rel="manifest"' in html and 'name="theme-color"' in html
