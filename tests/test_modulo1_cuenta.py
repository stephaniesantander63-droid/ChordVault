"""Módulo 1: Cuenta, sesión y preferencias (RF01 a RF11).

Por cada RF: una prueba del flujo principal y una por cada flujo alternativo (RTT09).
"""
import re

import pytest
from werkzeug.security import check_password_hash

from conftest import aviso, error_de
from mvc.services import archivos, plantillas

MSG_PASSWORD = "La contraseña debe tener de 8 a 64 caracteres, con al menos una letra y un número"


def usuarios(bd):
    return bd.filas("usuarios")


# ============================================================================ RF01
class TestRF01AvisoPrivacidad:
    def test_flujo_principal_sin_sesion(self, cliente):
        r = cliente.get("/aviso_privacidad")
        assert r.estado == 200
        for texto in ("Aviso de Privacidad", "Versión 1.0", "Qué datos recolectamos", "Para qué los usamos",
                      "Con quién se comparten", "Cómo consultar, corregir o eliminar tus datos"):
            assert texto in r.html
        assert "Con nadie" in r.html
        assert "Contacto" not in r.html and "Responsable" not in r.html          # ese bloque ya no está
        assert ">Volver<" in r.html and 'href="/login"' in r.html

    def test_tambien_se_puede_leer_con_sesion(self, cliente):
        cliente.entrar()
        assert cliente.get("/aviso_privacidad").estado == 200

    def test_error_si_no_se_puede_cargar_el_texto(self, cliente, monkeypatch):
        monkeypatch.setattr(plantillas, "aviso_disponible", lambda: False)
        r = cliente.get("/aviso_privacidad")
        assert r.estado == 500
        assert "No pudimos completar la operación. Código: E101. Inténtalo de nuevo." in r.html
        # y el formulario de registro tampoco se muestra
        r = cliente.get("/registro")
        assert r.estado == 500
        assert 'name="correo"' not in r.html


# ============================================================================ RF02
class TestRF02Registro:
    def test_formulario(self, cliente):
        r = cliente.get("/registro")
        assert r.estado == 200
        for etiqueta in ("Crear cuenta", "Nombre *", "Correo electrónico *",
                         "Contraseña *", "Confirmar contraseña *", "¿Ya tienes cuenta? Inicia sesión"):
            assert etiqueta in r.html, etiqueta
        assert "Instrumento *" in r.html and 'name="instrumento"' in r.html
        opciones = re.findall(r'<option value="([^"]*)"', r.html.split('name="instrumento"')[1].split("</select>")[0])
        assert opciones == ["", "Guitarra", "Piano"]                                 # solo guitarra y piano
        assert '<option value="Guitarra" selected>' in r.html                        # la guitarra viene marcada
        assert 'type="password"' in r.html and 'type="email"' in r.html
        assert 'href="/login"' in r.html

    def test_flujo_principal(self, cliente, bd):
        r = cliente.registrar(nombre="  Ana López  ", correo="  ANA@Correo.COM ")
        assert r.estado == 303 and r.ubicacion == "/login"
        fila = usuarios(bd)[0]
        assert fila["nombre"] == "Ana López"                      # sin espacios sobrantes (RNT08.6)
        assert fila["correo"] == "ana@correo.com"                 # en minúsculas
        assert fila["tema"] == "claro"
        assert fila["instrumento"] == "Guitarra"
        assert fila["password_hash"] != "Clave1234" and check_password_hash(fila["password_hash"], "Clave1234")
        assert fila["aviso_version"] == "1.0" and fila["aviso_fecha"] and fila["fecha_registro"]
        # el aviso aparece en /login
        assert aviso(cliente.get("/login").html) == "Cuenta creada correctamente. Ahora puedes iniciar sesión"

    @pytest.mark.parametrize("instrumento", ["Guitarra", "Piano"])
    def test_el_instrumento_elegido_se_guarda(self, cliente, bd, instrumento):
        r = cliente.registrar(instrumento=instrumento)
        assert r.estado == 303
        assert usuarios(bd)[0]["instrumento"] == instrumento

    @pytest.mark.parametrize("instrumento", ["", "Kazoo", "piano", "Violín"])
    def test_otro_instrumento_no_crea_la_cuenta(self, cliente, bd, instrumento):
        r = cliente.registrar(instrumento=instrumento)
        assert error_de(r.html, "instrumento") == "Elige el instrumento que vas a transcribir"
        assert usuarios(bd) == []

    @pytest.mark.parametrize("nombre", ["", "   ", "A", "x" * 61])
    def test_nombre_invalido(self, cliente, bd, nombre):
        r = cliente.registrar(nombre=nombre)
        assert r.estado == 200
        assert error_de(r.html, "nombre") == "El nombre debe tener entre 2 y 60 caracteres"
        assert usuarios(bd) == []

    @pytest.mark.parametrize("correo", ["", "sin-arroba", "a@b", "a b@c.com", "@correo.com"])
    def test_correo_invalido(self, cliente, bd, correo):
        r = cliente.registrar(correo=correo)
        assert error_de(r.html, "correo") == "Escribe un correo válido, por ejemplo nombre@correo.com"
        assert usuarios(bd) == []

    def test_correo_repetido_sin_distinguir_mayusculas(self, cliente, bd):
        cliente.registrar(correo="ana@correo.com")
        r = cliente.registrar(nombre="Otra", correo="ANA@correo.com")
        assert error_de(r.html, "correo") == "Este correo ya está registrado"
        assert len(usuarios(bd)) == 1

    @pytest.mark.parametrize("password", ["corta1", "sololetrasaqui", "123456789", "x" * 65 + "1"])
    def test_password_invalida(self, cliente, bd, password):
        r = cliente.registrar(password=password)
        assert error_de(r.html, "password") == MSG_PASSWORD
        assert usuarios(bd) == []

    def test_confirmacion_distinta(self, cliente, bd):
        r = cliente.registrar(confirmar="OtraClave99")
        assert error_de(r.html, "confirmar") == "Las contraseñas no coinciden"
        assert usuarios(bd) == []

    def test_conserva_lo_escrito_menos_las_contrasenas(self, cliente):
        r = cliente.registrar(nombre="Ana", correo="ana@correo.com", password="corta", confirmar="corta")
        assert 'value="Ana"' in r.html and 'value="ana@correo.com"' in r.html
        assert "corta" not in r.html                                # las contraseñas no se devuelven
        assert re.search(r'id="password"[^>]*value=""', r.html)
        assert 'aria-invalid="true"' in r.html                      # RNT08.3

    def test_error_tecnico_muestra_codigo_e102(self, cliente, bd):
        bd.tablas_con_fallo.add("usuarios")
        r = cliente.registrar()
        assert r.estado == 500
        assert "No pudimos completar la operación. Código: E102. Inténtalo de nuevo." in r.html
        assert "Clave1234" not in r.html and "ConnectionError" not in r.html


# ============================================================================ RF03
class TestRF03AceptarAviso:
    def test_casilla_sin_marcar_en_el_formulario(self, cliente):
        r = cliente.get("/registro")
        assert "He leído y acepto el" in r.html and "Aviso de Privacidad</a> *" in r.html
        assert re.search(r'<input id="aviso" name="aviso" type="checkbox"(?![^>]*checked)', r.html)
        assert 'href="/aviso_privacidad" target="_blank"' in r.html

    def test_sin_marcar_no_crea_la_cuenta(self, cliente, bd):
        r = cliente.post("/registro", {"nombre": "Ana", "correo": "ana@correo.com", "instrumento": "Guitarra",
                                       "password": "Clave1234", "confirmar": "Clave1234"})
        assert error_de(r.html, "aviso") == "Debes aceptar el Aviso de Privacidad para crear tu cuenta"
        assert usuarios(bd) == []

    def test_campo_manipulado_se_trata_como_sin_marcar(self, cliente, bd):
        r = cliente.registrar(aviso="si")
        assert error_de(r.html, "aviso") == "Debes aceptar el Aviso de Privacidad para crear tu cuenta"
        assert usuarios(bd) == []

    def test_se_guardan_version_y_fecha(self, cliente, bd):
        cliente.registrar()
        fila = usuarios(bd)[0]
        assert fila["aviso_version"] == "1.0"
        assert re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$", fila["aviso_fecha"])   # UTC, ISO 8601


# ============================================================================ RF04
class TestRF04Login:
    def test_formulario(self, cliente):
        r = cliente.get("/login")
        for texto in ("Iniciar sesión", "Correo electrónico *", "Contraseña *", "¿No tienes cuenta? Crea una"):
            assert texto in r.html
        assert 'href="/registro"' in r.html and "/static/img/logo.svg" in r.html

    def test_flujo_principal(self, cliente):
        cliente.registrar()
        r = cliente.iniciar_sesion("ANA@correo.com", "Clave1234")
        assert r.estado == 303 and r.ubicacion == "/index"
        galleta = [c for c in r.cabeceras_todas("Set-Cookie") if c.startswith("cv_sesion=")][0]
        assert "HttpOnly" in galleta and "SameSite=Lax" in galleta
        assert "Secure" not in galleta                                # COOKIE_SEGURA=0
        assert cliente.get("/index").estado == 200

    def test_campos_vacios(self, cliente):
        r = cliente.post("/login", {"correo": "", "password": ""})
        assert error_de(r.html, "correo") == "Escribe tu correo"
        assert error_de(r.html, "password") == "Escribe tu contraseña"

    def test_credenciales_incorrectas_no_revelan_cual_fallo(self, cliente):
        cliente.registrar()
        mal_password = cliente.iniciar_sesion("ana@correo.com", "Incorrecta9")
        mal_correo = cliente.iniciar_sesion("nadie@correo.com", "Clave1234")
        for r in (mal_password, mal_correo):
            assert r.estado == 200
            assert '<p class="aviso aviso-error" role="alert">Correo o contraseña incorrectos</p>' in r.html
        assert 'value="ana@correo.com"' in mal_password.html           # el correo se conserva
        assert not re.search(r'id="password"[^>]*value="[^"]', mal_password.html)   # la contraseña no

    def test_mensaje_si_la_sesion_no_era_valida(self, cliente):
        r = cliente.get("/mi_cuenta")
        assert r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) == "Inicia sesión para continuar"

    def test_error_tecnico_muestra_codigo_e104(self, cliente, bd):
        bd.tablas_con_fallo.add("usuarios")
        r = cliente.iniciar_sesion()
        assert "Código: E104" in r.html


# ============================================================================ RF05
class TestRF05CerrarSesion:
    def test_flujo_principal(self, cliente):
        cliente.entrar()
        r = cliente.post("/cerrar_sesion")
        assert r.estado == 303 and r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) == "Sesión cerrada correctamente"
        # «Atrás»: ya no hay datos en las pantallas privadas
        r = cliente.get("/index")
        assert r.ubicacion == "/login"
        assert "cv_sesion" not in cliente.cookies or cliente.get("/mi_cuenta").ubicacion == "/login"

    def test_sesion_vencida_redirige_sin_mensaje_de_error(self, cliente):
        r = cliente.post("/cerrar_sesion", csrf=False)
        assert r.estado == 303 and r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) is None

    def test_get_responde_405_y_no_cierra_la_sesion(self, cliente):
        cliente.entrar()
        r = cliente.get("/cerrar_sesion")
        assert r.estado == 405
        assert "Método no permitido" in r.html
        assert cliente.get("/index").estado == 200                    # la sesión sigue abierta


# ============================================================================ RF06
class TestRF06MiCuenta:
    def test_flujo_principal(self, cliente):
        cliente.entrar(nombre="Ana López", correo="ana@correo.com")
        r = cliente.get("/mi_cuenta")
        assert r.estado == 200
        orden = ["Nombre", "Correo electrónico", "Instrumento", "Aviso de Privacidad", "Miembro desde"]
        posiciones = [r.html.index(f"<dt>{t}</dt>") for t in orden]
        assert posiciones == sorted(posiciones)
        assert "Ana López" in r.html and "ana@correo.com" in r.html
        assert "<dd>Guitarra</dd>" in r.html                             # el instrumento de la cuenta
        assert re.search(r"Aceptado el \d{2}/\d{2}/\d{4} a las \d{2}:\d{2} \(versión 1\.0\)", r.html)
        for boton in ("Editar mis datos", "Cambiar contraseña", "Eliminar mi cuenta"):
            assert boton in r.html
        assert "pbkdf2" not in r.html and "scrypt" not in r.html     # nunca el hash

    def test_solo_muestra_los_datos_del_usuario_de_la_sesion(self, app, cliente):
        from conftest import Navegador
        cliente.entrar(nombre="Ana", correo="ana@correo.com")
        otro = Navegador(app).entrar(nombre="Beto", correo="beto@correo.com")
        html_ana = cliente.get("/mi_cuenta").html
        html_beto = otro.get("/mi_cuenta").html
        assert "ana@correo.com" in html_ana and "beto@correo.com" not in html_ana
        assert "beto@correo.com" in html_beto and "ana@correo.com" not in html_beto

    def test_cuenta_que_ya_no_existe(self, cliente, bd):
        cliente.entrar()
        bd.tablas["usuarios"].clear()
        r = cliente.get("/mi_cuenta")
        assert r.estado == 303 and r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) == "Tu cuenta ya no existe"
        assert cliente.get("/index").ubicacion == "/login"             # la sesión se cerró


# ============================================================================ RF07
class TestRF07EditarCuenta:
    def test_formulario_con_los_datos_actuales(self, cliente):
        cliente.entrar(nombre="Ana López")
        r = cliente.get("/editar_cuenta")
        assert "Editar mis datos" in r.html and 'value="Ana López"' in r.html
        assert 'value="ana@correo.com"' in r.html and "Instrumento *" in r.html
        assert '<option value="Guitarra" selected>' in r.html                        # muestra el instrumento de la cuenta
        assert "Guardar cambios" in r.html and 'href="/mi_cuenta">Cancelar<' in r.html

    def test_flujo_principal(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": " Ana María ", "correo": "NUEVO@correo.com", "instrumento": "Piano"})
        assert r.estado == 303 and r.ubicacion == "/mi_cuenta"
        assert aviso(cliente.get("/mi_cuenta").html) == "Datos actualizados correctamente"
        fila = usuarios(bd)[0]
        assert (fila["nombre"], fila["correo"], fila["instrumento"]) == ("Ana María", "nuevo@correo.com", "Piano")
        assert '<option value="Piano" selected>' in cliente.get("/editar_cuenta").html
        assert "<dd>Piano</dd>" in cliente.get("/mi_cuenta").html

    def test_instrumento_invalido(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "ana@correo.com", "instrumento": "Kazoo"})
        assert error_de(r.html, "instrumento") == "Elige el instrumento que vas a transcribir"
        assert usuarios(bd)[0]["instrumento"] == "Guitarra"                          # no cambia nada

    def test_una_cuenta_de_otra_version_se_muestra_como_guitarra(self, cliente, bd):
        cliente.entrar()
        bd.filas("usuarios")[0]["instrumento"] = "Ukulele"
        assert '<option value="Guitarra" selected>' in cliente.get("/editar_cuenta").html

    def test_puede_conservar_su_propio_correo(self, cliente):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "ana@correo.com", "instrumento": "Guitarra"})
        assert r.estado == 303

    def test_nombre_invalido(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "A", "correo": "ana@correo.com", "instrumento": "Guitarra"})
        assert error_de(r.html, "nombre") == "El nombre debe tener entre 2 y 60 caracteres"
        assert usuarios(bd)[0]["nombre"] == "Ana López"

    def test_correo_invalido(self, cliente):
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "mal", "instrumento": "Guitarra"})
        assert error_de(r.html, "correo") == "Escribe un correo válido, por ejemplo nombre@correo.com"
        assert 'value="mal"' in r.html                                  # conserva lo escrito

    def test_correo_de_otra_cuenta(self, app, cliente, bd):
        from conftest import Navegador
        Navegador(app).registrar(nombre="Beto", correo="beto@correo.com")
        cliente.entrar()
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "Beto@correo.com", "instrumento": "Guitarra"})
        assert error_de(r.html, "correo") == "Este correo ya está registrado"
        assert [u["correo"] for u in usuarios(bd)] == ["beto@correo.com", "ana@correo.com"]


# ============================================================================ RF08
class TestRF08CambiarPassword:
    def datos(self, **cambios):
        base = {"actual": "Clave1234", "nueva": "NuevaClave77", "confirmar": "NuevaClave77"}
        base.update(cambios)
        return base

    def test_formulario(self, cliente):
        cliente.entrar()
        r = cliente.get("/cambiar_password")
        for texto in ("Cambiar contraseña", "Contraseña actual *", "Contraseña nueva *",
                      "Confirmar contraseña nueva *", "Cancelar"):
            assert texto in r.html
        assert r.html.count('type="password"') == 3

    def test_flujo_principal(self, app, cliente, bd):
        cliente.entrar()
        antes = cliente.cookies["cv_sesion"]
        r = cliente.post("/cambiar_password", self.datos())
        assert r.estado == 303 and r.ubicacion == "/mi_cuenta"
        assert cliente.cookies["cv_sesion"] != antes                     # sesión nueva
        assert aviso(cliente.get("/mi_cuenta").html) == "Contraseña actualizada correctamente"
        assert check_password_hash(usuarios(bd)[0]["password_hash"], "NuevaClave77")
        cliente.post("/cerrar_sesion")
        assert cliente.iniciar_sesion(password="Clave1234").estado == 200   # la anterior ya no sirve
        assert cliente.iniciar_sesion(password="NuevaClave77").estado == 303

    @pytest.mark.parametrize("campo,cambio,mensaje", [
        ("actual", {"actual": "Equivocada1"}, "La contraseña actual es incorrecta"),
        ("nueva", {"nueva": "corta", "confirmar": "corta"}, MSG_PASSWORD),
        ("nueva", {"nueva": "Clave1234", "confirmar": "Clave1234"}, "La contraseña nueva debe ser distinta de la actual"),
        ("confirmar", {"confirmar": "Otra12345"}, "Las contraseñas no coinciden"),
    ])
    def test_errores(self, cliente, bd, campo, cambio, mensaje):
        cliente.entrar()
        hash_antes = usuarios(bd)[0]["password_hash"]
        r = cliente.post("/cambiar_password", self.datos(**cambio))
        assert r.estado == 200
        assert error_de(r.html, campo) == mensaje
        assert usuarios(bd)[0]["password_hash"] == hash_antes             # no se modifica
        assert not re.search(r'type="password"[^>]*value="[^"]', r.html)  # los tres campos quedan vacíos


# ============================================================================ RF09
class TestRF09EliminarCuenta:
    def test_confirmacion(self, cliente):
        cliente.entrar()
        r = cliente.get("/eliminar_cuenta")
        assert "Eliminar cuenta" in r.html
        assert ("Se eliminarán tu cuenta, tus canciones, tus rutinas y tu historial de práctica. "
                "Esta acción no se puede deshacer") in r.html
        assert "Escribe tu contraseña para confirmar *" in r.html
        assert "boton-peligro" in r.html and 'href="/mi_cuenta">Cancelar<' in r.html

    def test_flujo_principal_borra_todo(self, cliente, bd, almacen_dir):
        cliente.entrar()
        id_usuario = usuarios(bd)[0]["id_usuario"]
        # datos relacionados y archivos del usuario
        bd.tablas["rutinas"].append({"id_rutina": 1, "id_usuario": id_usuario, "nombre": "R", "descripcion": None,
                                     "fecha_creacion": "2026-01-01T00:00:00+00:00"})
        bd.tablas["lista_canciones"].append({
            "id_cancion": 1, "id_usuario": id_usuario, "titulo": "T", "artista": "A", "genero": None, "tono": None,
            "archivo_mp3": f"audio/{id_usuario}/x.mp3", "archivo_midi": None, "archivo_partitura": None,
            "duracion_segundos": None, "tempo_bpm": None, "estado_conversion": "lista", "mensaje_error": None,
            "fecha_subida": "2026-01-01T00:00:00+00:00"})
        for carpeta in ("audio", "midi", "partituras"):
            destino = almacen_dir / carpeta / str(id_usuario)
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "archivo.bin").write_bytes(b"x")

        r = cliente.post("/eliminar_cuenta", {"password": "Clave1234"})
        assert r.estado == 303 and r.ubicacion == "/login"
        assert aviso(cliente.get("/login").html) == "Tu cuenta fue eliminada"
        assert usuarios(bd) == [] and bd.filas("rutinas") == [] and bd.filas("lista_canciones") == []
        for carpeta in ("audio", "midi", "partituras"):
            assert not (almacen_dir / carpeta / str(id_usuario)).exists()
        # comprobación: ya no se puede iniciar sesión con ese correo
        r = cliente.iniciar_sesion()
        assert "Correo o contraseña incorrectos" in r.html

    def test_no_borra_los_archivos_de_otros_usuarios(self, app, cliente, almacen_dir):
        from conftest import Navegador
        otro = Navegador(app).entrar(nombre="Beto", correo="beto@correo.com")
        (almacen_dir / "audio" / "1").mkdir(parents=True, exist_ok=True)
        (almacen_dir / "audio" / "1" / "beto.mp3").write_bytes(b"x")
        cliente.entrar()                                                  # Ana es el usuario 2
        cliente.post("/eliminar_cuenta", {"password": "Clave1234"})
        assert (almacen_dir / "audio" / "1" / "beto.mp3").exists()

    def test_contrasena_vacia(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/eliminar_cuenta", {"password": ""})
        assert error_de(r.html, "password") == "Escribe tu contraseña para confirmar"
        assert len(usuarios(bd)) == 1

    def test_contrasena_incorrecta(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/eliminar_cuenta", {"password": "Equivocada1"})
        assert error_de(r.html, "password") == "La contraseña es incorrecta"
        assert len(usuarios(bd)) == 1

    def test_si_un_archivo_no_se_puede_borrar_el_usuario_no_ve_el_error(self, cliente, bd, monkeypatch, caplog):
        cliente.entrar()

        def falla(_id):
            raise OSError("disco bloqueado")
        monkeypatch.setattr(archivos, "borrar_carpetas_usuario", falla)
        r = cliente.post("/eliminar_cuenta", {"password": "Clave1234"})
        assert r.estado == 303 and r.ubicacion == "/login"
        assert usuarios(bd) == []
        assert any("E109" in registro.getMessage() for registro in caplog.records)


# ============================================================================ RF10
class TestRF10Inicio:
    def test_flujo_principal(self, cliente):
        cliente.entrar(nombre="Ana López")
        r = cliente.get("/index")
        assert r.estado == 200
        assert "Hola, Ana López" in r.html
        assert re.search(r'href="/subir_cancion"[^>]*>.*Subir una canción', r.html, re.S)
        for titulo, texto, ruta in [("Repertorio", "Canciones y partituras", "/repertorio"),
                                    ("Práctica", "Rutinas y sesiones de estudio", "/rutinas"),
                                    ("Estadísticas", "Tiempo dedicado a la práctica", "/estadisticas"),
                                    ("Mi cuenta", "Datos personales y contraseña", "/mi_cuenta")]:
            fila = re.search(rf'<a class="enlace-fila" href="{ruta}">(.*?)</a>', r.html, re.S)
            assert fila and titulo in fila.group(1) and texto in fila.group(1), titulo
        assert 'aria-label="Navegación principal"' in r.html

    def test_raiz_redirige_a_index(self, cliente):
        cliente.entrar()
        r = cliente.get("/")
        assert r.estado == 303 and r.ubicacion == "/index"

    def test_el_nombre_se_escapa(self, cliente):
        cliente.entrar(nombre="<script>alert(1)</script>")
        r = cliente.get("/index")
        assert "<script>alert(1)</script>" not in r.html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.html

    def test_sin_sesion_aplica_rnt01(self, cliente):
        assert cliente.get("/index").ubicacion == "/login"


# ============================================================================ RF11
class TestRF11TemaOscuro:
    def test_interruptor_apagado_por_defecto(self, cliente):
        cliente.entrar()
        r = cliente.get("/index")
        assert 'data-tema="claro"' in r.html
        assert "Tema oscuro" in r.html and 'role="switch"' in r.html
        assert not re.search(r"data-interruptor-tema[^>]*checked", r.html)

    def test_flujo_principal(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/cambiar_tema", {"tema": "oscuro"}, ajax=True)
        assert r.estado == 200 and r.json["ok"] is True
        assert usuarios(bd)[0]["tema"] == "oscuro"
        html = cliente.get("/index").html
        assert 'data-tema="oscuro"' in html                              # el servidor lo escribe antes de enviar el HTML
        assert re.search(r"data-interruptor-tema[^>]*checked", html)
        # y se recuerda en el siguiente inicio de sesión
        cliente.post("/cerrar_sesion")
        cliente.iniciar_sesion()
        assert 'data-tema="oscuro"' in cliente.get("/index").html
        # al desactivar
        cliente.post("/cambiar_tema", {"tema": "claro"}, ajax=True)
        assert usuarios(bd)[0]["tema"] == "claro"

    def test_tema_invalido(self, cliente, bd):
        cliente.entrar()
        r = cliente.post("/cambiar_tema", {"tema": "rojo"}, ajax=True)
        assert r.estado == 400 and r.json["ok"] is False
        assert usuarios(bd)[0]["tema"] == "claro"

    def test_si_no_se_puede_guardar_responde_error_json(self, cliente, bd):
        cliente.entrar()
        bd.tablas_con_fallo.add("usuarios")
        r = cliente.post("/cambiar_tema", {"tema": "oscuro"}, ajax=True)
        assert r.estado == 500 and r.json["ok"] is False and r.json["codigo"] == "E111"

    def test_el_script_muestra_el_mensaje_de_error_del_requerimiento(self):
        from pathlib import Path
        js = (Path(__file__).resolve().parent.parent / "static/js/script.js").read_text(encoding="utf-8")
        assert "No se pudo guardar tu preferencia de tema" in js
