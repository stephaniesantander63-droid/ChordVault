"""Pruebas de humo: la aplicación arranca y las pantallas públicas responden."""


def test_login_responde(cliente):
    r = cliente.get("/login")
    assert r.estado == 200, r.html[:500]
    assert "Iniciar sesión" in r.html


def test_raiz_sin_sesion_redirige_a_login(cliente):
    r = cliente.get("/")
    assert r.estado in (301, 302, 303)
    assert r.ubicacion == "/login"
