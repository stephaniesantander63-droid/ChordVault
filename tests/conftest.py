"""Preparación común de las pruebas (pytest).

Cada prueba recibe:
  - `app`:     la aplicación web.py con la base de datos falsa (tests/fake_supabase.py),
  - `cliente`: un navegador de prueba con cookies, que sabe enviar formularios con el token CSRF.
"""
import http.cookies
import os
import re
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode, urlparse

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

# Antes de importar config: valores de prueba y carpeta de archivos temporal (nunca se toca almacen/ real)
os.environ["SUPABASE_URL"] = "https://prueba.supabase.co"
os.environ["SUPABASE_KEY"] = "sb_publishable_clave_de_prueba"
os.environ["SECRET_KEY"] = "clave-secreta-de-pruebas-0123456789-abcdefghij"
os.environ["COOKIE_SEGURA"] = "0"
os.environ["CARGAR_EJEMPLOS"] = "0"      # las cuentas de prueba empiezan vacías (test_ejemplos.py lo activa cuando lo necesita)
_ALMACEN_TMP = tempfile.mkdtemp(prefix="chordvault_almacen_")
os.environ["ALMACEN_DIR"] = _ALMACEN_TMP

import fake_supabase  # noqa: E402
from mvc.models import conexion  # noqa: E402

conexion.create_client = fake_supabase.crear_cliente_falso  # el modelo usa el cliente falso

import app as aplicacion  # noqa: E402  (importa los controladores)


def _peticion_binaria(app, ruta: str, metodo: str, cuerpo: bytes, cabeceras: dict):
    """Igual que app.request(), pero con un cuerpo en bytes (app.request solo acepta texto y dañaría
    un MP3 dentro de un formulario multipart)."""
    import web
    partes = urlparse(ruta)
    entorno = {"HTTP_HOST": "0.0.0.0:8080", "REQUEST_METHOD": metodo, "PATH_INFO": partes.path,
               "QUERY_STRING": partes.query or "", "HTTPS": "False", "wsgi.input": BytesIO(cuerpo),
               "CONTENT_LENGTH": str(len(cuerpo))}
    for nombre, valor in cabeceras.items():
        entorno["HTTP_" + nombre.upper().replace("-", "_")] = valor
    if "HTTP_CONTENT_LENGTH" in entorno:
        entorno["CONTENT_LENGTH"] = entorno.pop("HTTP_CONTENT_LENGTH")
    if "HTTP_CONTENT_TYPE" in entorno:
        entorno["CONTENT_TYPE"] = entorno.pop("HTTP_CONTENT_TYPE")
    respuesta = web.storage()

    def iniciar_respuesta(estado, encabezados):
        respuesta.status = estado
        respuesta.headers = dict(encabezados)
        respuesta.header_items = encabezados

    respuesta.data = b"".join(app.wsgifunc()(entorno, iniciar_respuesta))
    return respuesta


class Respuesta:
    """Resultado de una petición de prueba."""

    def __init__(self, bruto) -> None:
        self.estado = int(bruto.status.split()[0])
        self.texto_estado = bruto.status
        self.cabeceras = bruto.header_items
        self.cuerpo = bruto.data if isinstance(bruto.data, bytes) else str(bruto.data).encode("utf-8")

    @property
    def html(self) -> str:
        return self.cuerpo.decode("utf-8", errors="replace")

    def cabecera(self, nombre: str) -> str | None:
        for clave, valor in self.cabeceras:
            if clave.lower() == nombre.lower():
                return valor
        return None

    def cabeceras_todas(self, nombre: str) -> list[str]:
        return [v for k, v in self.cabeceras if k.lower() == nombre.lower()]

    @property
    def ubicacion(self) -> str | None:
        """Encabezado Location sin el servidor (solo ruta y consulta), por ejemplo «/login»."""
        destino = self.cabecera("Location")
        if not destino:
            return None
        partes = urlparse(destino)
        return partes.path + (f"?{partes.query}" if partes.query else "")

    @property
    def json(self):
        import json
        return json.loads(self.html)


class Navegador:
    """Cliente de prueba con cookies (como un navegador)."""

    def __init__(self, app) -> None:
        self.app = app
        self.cookies: dict[str, str] = {}

    def _enviar(self, ruta: str, metodo: str = "GET", datos=None, cabeceras=None, **extra) -> Respuesta:
        cabs = dict(cabeceras or {})
        if self.cookies:
            cabs["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if isinstance(datos, (bytes, bytearray)):
            bruto = _peticion_binaria(self.app, ruta, metodo, bytes(datos), cabs)
        else:
            bruto = self.app.request(ruta, method=metodo, data=datos, headers=cabs, **extra)
        for clave, valor in bruto.header_items:
            if clave.lower() == "set-cookie":
                galleta = http.cookies.SimpleCookie()
                galleta.load(valor)
                for nombre, morsel in galleta.items():
                    vencida = morsel["expires"] and ("1970" in morsel["expires"] or morsel["max-age"] == "0")
                    if morsel.value == "" or vencida:
                        self.cookies.pop(nombre, None)
                    else:
                        self.cookies[nombre] = morsel.coded_value   # tal como lo guardaría el navegador
        return Respuesta(bruto)

    def get(self, ruta: str, **kw) -> Respuesta:
        return self._enviar(ruta, "GET", **kw)

    def post(self, ruta: str, datos: dict | None = None, csrf: str | bool = True, ajax: bool = False,
             **kw) -> Respuesta:
        """POST de formulario. `csrf=True` agrega el token de la sesión; `csrf=False` no lo envía."""
        campos = dict(datos or {})
        if csrf is True:
            campos["csrf"] = self.csrf()
        elif isinstance(csrf, str):
            campos["csrf"] = csrf
        cabs = {"Content-Type": "application/x-www-form-urlencoded"}
        if ajax:
            cabs["X-Requested-With"] = "XMLHttpRequest"
        cabs.update(kw.pop("cabeceras", None) or {})        # p. ej. {"Host": "192.168.1.65:8081"}
        return self._enviar(ruta, "POST", urlencode(campos, doseq=True), cabs, **kw)

    def post_multipart(self, ruta: str, campos: dict, archivos: dict | None = None, csrf: bool = True,
                       ajax: bool = False) -> Respuesta:
        """POST multipart/form-data. archivos = {campo: (nombre, bytes, tipo)}."""
        limite = "----pruebaChordVault7MA4YWxkTrZu0gW"
        todos = dict(campos)
        if csrf:
            todos["csrf"] = self.csrf()
        partes: list[bytes] = []
        for nombre, valor in todos.items():
            partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        for nombre, (archivo, contenido, tipo) in (archivos or {}).items():
            partes.append((f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"; '
                           f'filename="{archivo}"\r\nContent-Type: {tipo}\r\n\r\n').encode() + contenido + b"\r\n")
        partes.append(f"--{limite}--\r\n".encode())
        cuerpo = b"".join(partes)
        cabs = {"Content-Type": f"multipart/form-data; boundary={limite}", "Content-Length": str(len(cuerpo))}
        if ajax:
            cabs["X-Requested-With"] = "XMLHttpRequest"
        return self._enviar(ruta, "POST", cuerpo, cabs)

    def csrf(self) -> str:
        """Token CSRF de la sesión actual (etiqueta <meta name="csrf"> de cualquier página)."""
        for ruta in ("/index", "/login"):
            pagina = self.get(ruta)
            if pagina.estado in (301, 302, 303) and pagina.ubicacion:
                pagina = self.get(pagina.ubicacion)
            m = re.search(r'name="csrf" content="([^"]+)"', pagina.html)
            if m:
                return m.group(1)
        raise AssertionError("No se pudo obtener el token CSRF")

    # --- atajos
    def registrar(self, nombre="Ana López", correo="ana@correo.com", password="Clave1234", **extra) -> Respuesta:
        datos = {"nombre": nombre, "correo": correo, "instrumento": "Guitarra", "password": password,
                 "confirmar": password, "aviso": "1"}
        datos.update(extra)
        return self.post("/registro", datos)

    def iniciar_sesion(self, correo="ana@correo.com", password="Clave1234") -> Respuesta:
        return self.post("/login", {"correo": correo, "password": password})

    def entrar(self, nombre="Ana López", correo="ana@correo.com", password="Clave1234") -> "Navegador":
        """Registra (si hace falta) e inicia sesión."""
        self.registrar(nombre, correo, password)
        respuesta = self.iniciar_sesion(correo, password)
        assert respuesta.estado in (301, 302, 303), respuesta.html[:400]
        return self


@pytest.fixture(autouse=True)
def base_limpia():
    """Cada prueba empieza con la base de datos falsa vacía y la carpeta de archivos vacía."""
    fake_supabase.ALMACEN.reiniciar()
    conexion.reiniciarCliente()
    import shutil
    raiz_almacen = Path(_ALMACEN_TMP)
    for hijo in raiz_almacen.glob("*"):
        if hijo.is_dir():
            shutil.rmtree(hijo, ignore_errors=True)
        else:
            hijo.unlink(missing_ok=True)            # archivos sueltos que dejó otra prueba
    from mvc.services import archivos
    archivos.asegurar_carpetas()
    yield


@pytest.fixture
def app():
    return aplicacion.app


@pytest.fixture
def cliente(app) -> Navegador:
    return Navegador(app)


@pytest.fixture
def almacen_dir() -> Path:
    return Path(_ALMACEN_TMP)


@pytest.fixture
def bd():
    return fake_supabase.ALMACEN


def aviso(html: str) -> str | None:
    """Texto del aviso (div.aviso dentro de #zona-avisos) de una página, o None."""
    import html as _html
    m = re.search(r'<div id="zona-avisos"[^>]*>\s*<div class="aviso aviso-(\w+)" role="(\w+)">(.*?)</div>', html, re.S)
    return _html.unescape(m.group(3)).strip() if m else None


def error_de(html: str, campo: str) -> str:
    """Mensaje de error que aparece bajo un campo (p#err-<campo>)."""
    import html as _html
    m = re.search(rf'<p class="error-campo" id="err-{campo}" role="alert">(.*?)</p>', html, re.S)
    return _html.unescape(m.group(1)).strip() if m else ""
