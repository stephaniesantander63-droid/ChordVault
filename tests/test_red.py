"""Acceso desde el celular: la dirección de red que la terminal le muestra a la persona.

`localhost` en el celular apunta al propio celular, así que al arrancar se imprime la IP de la computadora. Aquí se
revisa el cálculo (sin red de verdad) y que entrar por una IP de red funciona igual que por localhost (cookie y CSRF).
"""
import pytest

from mvc.services import red


class TestDireccionDeEscucha:
    @pytest.mark.parametrize("argv, esperado", [
        (["app.py"], ("0.0.0.0", 8080)),
        (["app.py", "8081"], ("0.0.0.0", 8081)),
        (["app.py", "0.0.0.0:9000"], ("0.0.0.0", 9000)),
        (["app.py", "127.0.0.1:9000"], ("127.0.0.1", 9000)),
        (["app.py", "/tmp/chordvault.sock"], None),
        (["app.py", "no-es-un-puerto"], None),
    ])
    def test_igual_que_web_py(self, argv, esperado):
        assert red.direccion_de_escucha(argv, {}) == esperado

    def test_la_variable_port_manda(self):
        assert red.direccion_de_escucha(["app.py", "8081"], {"PORT": "10000"}) == ("0.0.0.0", 10000)

    def test_port_invalido_no_adivina(self):
        assert red.direccion_de_escucha(["app.py"], {"PORT": "abc"}) is None


class TestDireccionesLocales:
    def test_solo_ipv4_privadas_sin_repetir_y_la_de_salida_primero(self, monkeypatch):
        class Sonda:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def connect(self, destino): pass
            def getsockname(self): return ("192.168.1.65", 50000)

        monkeypatch.setattr(red.socket, "socket", lambda *a, **k: Sonda())
        monkeypatch.setattr(red.socket, "gethostname", lambda: "mi-pc")
        monkeypatch.setattr(red.socket, "gethostbyname_ex", lambda nombre: (
            "mi-pc", [], ["127.0.0.1", "169.254.10.2", "8.8.8.8", "192.168.56.1", "192.168.1.65", "no-es-ip"]))
        assert red.direcciones_locales() == ["192.168.1.65", "192.168.56.1"]

    def test_sin_red_regresa_lista_vacia_y_no_falla(self, monkeypatch):
        def sin_red(*a, **k):
            raise OSError("Network is unreachable")
        monkeypatch.setattr(red.socket, "socket", sin_red)
        monkeypatch.setattr(red.socket, "gethostbyname_ex", sin_red)
        assert red.direcciones_locales() == []


class TestMensajeDeArranque:
    def test_con_wifi_dice_que_escribir_en_el_celular(self):
        texto = red.mensaje_de_arranque(("0.0.0.0", 8081), ["192.168.1.65"])
        assert "http://localhost:8081" in texto
        assert "http://192.168.1.65:8081" in texto
        assert "NO escribas localhost" in texto and "Firewall" in texto

    def test_con_varias_redes_la_primera_es_la_principal(self):
        texto = red.mensaje_de_arranque(("0.0.0.0", 8081), ["192.168.1.65", "192.168.56.1"])
        assert texto.index("192.168.1.65") < texto.index("192.168.56.1")

    def test_si_arranco_solo_para_localhost_explica_como_abrirlo_al_celular(self):
        texto = red.mensaje_de_arranque(("127.0.0.1", 8081), ["192.168.1.65"])
        assert "solo para esta computadora" in texto and "python app.py 8081" in texto
        assert "192.168.1.65" not in texto

    def test_si_escucha_en_una_ip_concreta_esa_es_la_del_celular(self):
        assert "http://192.168.1.65:8081" in red.mensaje_de_arranque(("192.168.1.65", 8081), [])

    def test_sin_red_lo_dice_en_vez_de_inventar_una_direccion(self):
        texto = red.mensaje_de_arranque(("0.0.0.0", 8081), [])
        assert "No encontré una red Wi-Fi" in texto and "http://localhost:8081" in texto

    def test_si_no_se_conoce_la_direccion_no_imprime_nada(self):
        assert red.mensaje_de_arranque(None, ["192.168.1.65"]) == ""

    def test_solo_usa_caracteres_que_la_consola_de_windows_puede_imprimir(self):
        texto = red.mensaje_de_arranque(("0.0.0.0", 8081), ["192.168.1.65", "10.0.0.5"])
        texto.encode("cp1252")


class TestEntrarPorUnaIpDeRed:
    """Desde el celular la dirección es http://IP:puerto, no localhost. La cookie de sesión no es «segura» por omisión
    (COOKIE_SEGURA=0, ver test_modulo1_cuenta) y las redirecciones tienen que conservar esa misma dirección."""

    HOST = {"Host": "192.168.1.65:8081"}

    def test_sin_sesion_la_redireccion_se_queda_en_la_ip_de_red(self, cliente):
        r = cliente.get("/index", cabeceras=self.HOST)
        assert r.estado == 303
        assert r.cabecera("Location") == "http://192.168.1.65:8081/login"

    def test_con_sesion_las_pantallas_responden_por_la_ip_de_red(self, cliente):
        sesion = cliente.entrar()
        for ruta in ("/index", "/repertorio", "/rutinas", "/estadisticas", "/mi_cuenta"):
            assert sesion.get(ruta, cabeceras=self.HOST).estado == 200, ruta

    def test_cerrar_sesion_por_la_ip_de_red_vuelve_al_login_de_esa_misma_ip(self, cliente):
        sesion = cliente.entrar()
        r = sesion.post("/cerrar_sesion", cabeceras=self.HOST)
        assert r.estado == 303 and r.cabecera("Location") == "http://192.168.1.65:8081/login"
