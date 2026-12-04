"""Pruebas del proyecto completo: instalación, secretos, esquema SQL, estilos y accesibilidad.

No prueban reglas de negocio (eso lo hacen los archivos test_modulo*.py y test_transversales.py).
Vigilan que el proyecto se pueda instalar, ejecutar y subir a GitHub sin sorpresas:

  - requirements.txt trae todo lo del proyecto base del profesor y todo lo que importa el código,
  - .env.example documenta cada variable que lee el programa y no trae llaves reales,
  - .gitignore protege .env, .secret_key, logs/ y almacen/ (se comprueba con git de verdad),
  - sql/chordvault.sql dice lo mismo que la base falsa de las pruebas y que los límites de los formularios,
  - los estilos usan solo variables de color (el tema claro/oscuro nunca se rompe) y cuidan el celular,
  - las pantallas tienen una estructura accesible básica (un h1, etiquetas, ids únicos, enlaces con nombre).
"""
import ast
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest

import fake_supabase
from mvc.models import conexion
from mvc.services import errores

RAIZ = Path(__file__).resolve().parent.parent

# Carpetas y archivos que existen en tu computadora pero NO se suben a GitHub
CARPETAS_LOCALES = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "almacen", "logs", "node_modules"}
ARCHIVOS_LOCALES = {".env", ".secret_key"}
EXTENSIONES_DE_TEXTO = {".py", ".md", ".txt", ".json", ".sql", ".html", ".js", ".css", ".svg", ".example", ".ini"}
NOMBRES_DE_TEXTO = {".gitignore", ".gitattributes"}


def archivos_del_proyecto() -> list[Path]:
    """Todos los archivos que se subirían a GitHub (sin entornos virtuales, caches, logs ni archivos locales)."""
    encontrados: list[Path] = []
    for carpeta, subcarpetas, nombres in os.walk(RAIZ):
        subcarpetas[:] = sorted(d for d in subcarpetas if d not in CARPETAS_LOCALES)
        for nombre in sorted(nombres):
            if nombre not in ARCHIVOS_LOCALES and not nombre.endswith(".pyc"):
                encontrados.append(Path(carpeta) / nombre)
    return encontrados


def es_texto(ruta: Path) -> bool:
    return ruta.suffix in EXTENSIONES_DE_TEXTO or ruta.name in NOMBRES_DE_TEXTO


def leer(relativa: str) -> str:
    return (RAIZ / relativa).read_text(encoding="utf-8")


def sin_comentarios_css(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


# ============================================================================ dependencias
# Las 38 líneas de requirements.txt del proyecto base del profesor (supabase_demo): no deben faltar.
BASE_DEL_PROFESOR = """
annotated-types==0.8.0 anyio==4.16.0 certifi==2026.10.23 cffi==2.1.1 cheroot==11.1.2 cryptography==50.0.2
deprecation==2.1.0 dotenv==0.9.9 h11==0.16.0 h2==4.4.1 hpack==4.2.0 httpcore==1.0.9 httpx==0.28.1
hyperframe==6.1.0 idna==3.20 jaraco.functools==4.6.0 more-itertools==11.2.1 multidict==7.2.1 multipart==2.0.1
packaging==26.3 postgrest==2.33.0 propcache==0.5.4 pycparser==3.12 pydantic==2.14.2 pydantic_core==2.50.2
PyJWT==2.15.1 python-dotenv==1.2.4 realtime==2.33.0 storage3==2.33.0 StrEnum==0.5.0 supabase==2.33.0
supabase-auth==2.33.0 supabase-functions==2.33.0 typing-inspection==0.4.4 typing_extensions==4.16.0
web-py==0.76 websockets==15.0.1 yarl==1.25.1
""".split()

# nombre con el que se importa  ->  nombre del paquete en requirements
PAQUETES = {"web": "web-py", "dotenv": "python-dotenv", "supabase": "supabase", "postgrest": "postgrest",
            "werkzeug": "Werkzeug", "numpy": "numpy", "pandas": "pandas", "mido": "mido", "soundfile": "soundfile"}
PAQUETES_OPCIONALES = {"librosa": "librosa", "basic_pitch": "basic-pitch",       # requirements-audio.txt
                       "demucs": "demucs", "torch": "torch", "torchaudio": "torchaudio"}   # requirements-separacion.txt
PAQUETES_DE_PRUEBAS = {"pytest": "pytest", "lameenc": "lameenc", "pglast": "pglast"}   # requirements-dev.txt
MODULOS_PROPIOS = {"mvc", "config", "app", "conftest", "fake_supabase", "audio_prueba", "servidor_demo"}


def normalizar(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def lineas_utiles(archivo: str) -> list[str]:
    """Líneas de un requirements*.txt sin comentarios ni líneas -r."""
    lineas = []
    for linea in leer(archivo).splitlines():
        linea = re.sub(r"\s+#.*$", "", linea).strip()
        if linea and not linea.startswith(("#", "-r ", "--")):
            lineas.append(linea)
    return lineas


def requerimientos(archivo: str) -> dict[str, str | None]:
    """{paquete normalizado: versión fijada (o None si el archivo no la fija)}."""
    resultado: dict[str, str | None] = {}
    for linea in lineas_utiles(archivo):
        nombre, _, version = linea.partition("==")
        resultado[normalizar(nombre)] = version or None
    return resultado


def modulos_de_terceros(rutas: list[Path]) -> set[str]:
    """Nombres de nivel superior de todo lo que se importa (también dentro de funciones) y no es de Python ni propio."""
    nombres: set[str] = set()
    for ruta in rutas:
        for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"), filename=str(ruta))):
            if isinstance(nodo, ast.Import):
                nombres.update(alias.name.split(".")[0] for alias in nodo.names)
            elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
                nombres.add(nodo.module.split(".")[0])
    return nombres - set(sys.stdlib_module_names) - MODULOS_PROPIOS


def codigo_de_la_aplicacion() -> list[Path]:
    return [RAIZ / "app.py", RAIZ / "config.py", *sorted((RAIZ / "mvc").rglob("*.py"))]


class TestDependencias:
    def test_todas_las_versiones_estan_fijadas(self):
        for archivo in ("requirements.txt", "requirements-dev.txt"):
            for linea in lineas_utiles(archivo):
                assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*==\d[\w.+!-]*", linea), f"{archivo}: «{linea}»"

    def test_trae_todo_lo_del_proyecto_base_del_profesor(self):
        fijadas = requerimientos("requirements.txt")
        assert len(BASE_DEL_PROFESOR) == 38
        for linea in BASE_DEL_PROFESOR:
            nombre, _, version = linea.partition("==")
            assert fijadas.get(normalizar(nombre)) == version, f"falta o cambió {linea}"

    def test_cada_libreria_que_importa_el_codigo_esta_en_requirements(self):
        fijadas = requerimientos("requirements.txt")
        opcionales = requerimientos("requirements-audio.txt") | requerimientos("requirements-separacion.txt")
        for modulo in sorted(modulos_de_terceros(codigo_de_la_aplicacion())):
            if modulo in PAQUETES_OPCIONALES:
                assert normalizar(PAQUETES_OPCIONALES[modulo]) in opcionales, f"{modulo}: falta en requirements-audio.txt"
            else:
                assert modulo in PAQUETES, f"«{modulo}» no está en el mapa de este test: agrégalo a requirements.txt y aquí"
                assert normalizar(PAQUETES[modulo]) in fijadas, f"«{PAQUETES[modulo]}» falta en requirements.txt"

    def test_las_pruebas_solo_usan_librerias_declaradas(self):
        fijadas = requerimientos("requirements.txt")
        de_pruebas = requerimientos("requirements-dev.txt")
        for modulo in sorted(modulos_de_terceros(sorted((RAIZ / "tests").glob("*.py")))):
            paquete = PAQUETES.get(modulo) or PAQUETES_DE_PRUEBAS.get(modulo)
            assert paquete, f"«{modulo}» no está en el mapa de este test"
            assert normalizar(paquete) in fijadas or normalizar(paquete) in de_pruebas, f"«{paquete}» no está declarado"

    def test_requirements_dev_incluye_los_de_ejecucion(self):
        assert "-r requirements.txt" in leer("requirements-dev.txt")
        assert "-r requirements.txt" in leer("requirements-audio.txt")
        assert "-r requirements.txt" in leer("requirements-separacion.txt")

    def test_la_app_funciona_sin_los_paquetes_de_audio_opcionales(self):
        """librosa y basic-pitch solo se importan dentro de funciones y con try/except: sin ellos nada falla."""
        for ruta in codigo_de_la_aplicacion():
            arbol = ast.parse(ruta.read_text(encoding="utf-8"))
            for nodo in arbol.body:          # imports de nivel superior (los que se ejecutan al arrancar)
                if isinstance(nodo, (ast.Import, ast.ImportFrom)):
                    nombre = (nodo.module or "").split(".")[0] if isinstance(nodo, ast.ImportFrom) else nodo.names[0].name.split(".")[0]
                    assert nombre not in PAQUETES_OPCIONALES, f"{ruta.name} importa {nombre} al arrancar"

    def test_las_versiones_instaladas_son_las_fijadas(self):
        """Si falla: activa el entorno virtual y ejecuta  pip install -r requirements.txt"""
        distintas = []
        for nombre, version in requerimientos("requirements.txt").items():
            try:
                instalada = importlib.metadata.version(nombre)
            except importlib.metadata.PackageNotFoundError:
                distintas.append(f"{nombre}: no está instalado")
                continue
            if instalada != version:
                distintas.append(f"{nombre}: instalado {instalada}, fijado {version}")
        assert not distintas, "\n".join(distintas)

    def test_runtime_txt(self):
        assert leer("runtime.txt").strip() == "Python 3.14.3"

    def test_el_python_de_las_pruebas_es_compatible(self):
        assert sys.version_info >= (3, 12), "El proyecto pide Python 3.12 o superior (se usa 3.14)"


# ============================================================================ variables de entorno
VARIABLES = ["SUPABASE_URL", "SUPABASE_KEY", "SUPABASE_PUBLISHABLE_KEY", "SECRET_KEY", "COOKIE_SEGURA", "ALMACEN_DIR",
             "MAX_MB", "TRANSCRIPTOR", "AISLAR_INSTRUMENTO", "CARGAR_EJEMPLOS"]


def ejemplo() -> dict[str, str | None]:
    from dotenv import dotenv_values
    return dict(dotenv_values(RAIZ / ".env.example"))


class TestVariablesDeEntorno:
    def test_el_ejemplo_documenta_cada_variable_que_lee_el_programa(self):
        leidas = set()
        for ruta in codigo_de_la_aplicacion():
            leidas.update(re.findall(r'os\.environ\.get\(\s*"([A-Z_]+)"', ruta.read_text(encoding="utf-8")))
        leidas.update(re.findall(r'_entero_positivo\(\s*"([A-Z_]+)"', leer("config.py")))
        assert leidas == set(VARIABLES), f"el programa lee {sorted(leidas)}"
        assert set(ejemplo()) == set(VARIABLES)

    def test_el_ejemplo_solo_trae_marcadores_no_llaves_reales(self):
        datos = ejemplo()
        assert datos["SUPABASE_URL"] == "https://TU-PROYECTO.supabase.co"
        assert datos["SUPABASE_KEY"] == "TU_ANON_KEY"
        assert not datos["SUPABASE_PUBLISHABLE_KEY"], "el nombre alterno de la llave va vacío en el ejemplo"
        assert not datos["SECRET_KEY"], "SECRET_KEY va vacía: la app crea su propia clave local"
        assert not conexion._es_llave_secreta(datos["SUPABASE_KEY"])

    def test_los_valores_del_ejemplo_son_los_de_config(self):
        import config
        datos = ejemplo()
        assert int(datos["MAX_MB"]) == config.MAX_MB == 20
        assert datos["ALMACEN_DIR"] == "almacen"
        assert datos["COOKIE_SEGURA"] == "0" and config.COOKIE_SEGURA is False
        assert datos["TRANSCRIPTOR"] == "auto"
        assert datos["AISLAR_INSTRUMENTO"] == "auto"

    def test_el_ejemplo_explica_donde_conseguir_cada_cosa(self):
        texto = leer(".env.example")
        for frase in ("anon", "service_role", "secrets.token_urlsafe(48)", "HTTPS", "requirements-audio.txt"):
            assert frase in texto, frase


class TestConfiguracionDeSupabase:
    """Un .env sin editar (la plantilla) debe explicarse solo, y la llave se acepta con el nombre del panel."""

    @pytest.fixture
    def poner(self, monkeypatch):
        import config

        def poner(url: str, llave: str) -> None:
            monkeypatch.setattr(config, "SUPABASE_URL", url)
            monkeypatch.setattr(config, "SUPABASE_KEY", llave)
        return poner

    def test_la_plantilla_sin_editar_se_detecta_y_no_se_intenta_conectar(self, poner):
        import config
        datos = ejemplo()
        poner(datos["SUPABASE_URL"], datos["SUPABASE_KEY"])
        assert "valores de ejemplo" in config.problema_de_configuracion()
        with pytest.raises(conexion.ConfiguracionError, match="valores de ejemplo"):
            conexion.obtenerCliente(nuevo=True)

    @pytest.mark.parametrize("url,llave", [
        ("https://TU-PROYECTO.supabase.co", "sb_publishable_real"),      # solo la URL quedó de ejemplo
        ("https://abcdefgh.supabase.co", "TU_ANON_KEY"),                 # solo la llave quedó de ejemplo
        ("https://xxxxxxxx.supabase.co", "eyJhbGciOi..."),               # el ejemplo del README
    ])
    def test_cualquiera_de_los_dos_valores_de_ejemplo_se_detecta(self, poner, url, llave):
        import config
        poner(url, llave)
        assert "valores de ejemplo" in config.problema_de_configuracion()

    def test_una_configuracion_real_no_da_problemas(self, poner):
        import config
        poner("https://jaitgqcvllkjlmzmxruy.supabase.co", "sb_publishable_clave_de_prueba")
        assert config.problema_de_configuracion() is None
        poner("https://prueba.supabase.co", "sb_publishable_clave_de_prueba")      # lo que usan estas pruebas
        assert config.problema_de_configuracion() is None

    def test_falta_algo_o_la_url_no_empieza_con_https(self, poner):
        import config
        poner("", "")
        assert config.problema_de_configuracion() == "Faltan SUPABASE_URL y SUPABASE_KEY en el archivo .env"
        poner("jaitgqcvllkjlmzmxruy.supabase.co", "sb_publishable_clave_de_prueba")
        assert "https://" in config.problema_de_configuracion()

    @pytest.mark.parametrize("entorno,esperada", [
        ({"SUPABASE_KEY": "sb_publishable_principal"}, "sb_publishable_principal"),
        ({"SUPABASE_PUBLISHABLE_KEY": "sb_publishable_del_panel"}, "sb_publishable_del_panel"),
        ({"SUPABASE_KEY": "TU_ANON_KEY", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_del_panel"},
         "sb_publishable_del_panel"),
        ({"SUPABASE_KEY": "sb_publishable_principal", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_del_panel"},
         "sb_publishable_principal"),
        ({"SUPABASE_KEY": "TU_ANON_KEY"}, "TU_ANON_KEY"),
        ({}, ""),
    ])
    def test_la_llave_se_acepta_con_el_nombre_que_da_el_panel_de_supabase(self, monkeypatch, entorno, esperada):
        import config
        for nombre in ("SUPABASE_KEY", "SUPABASE_PUBLISHABLE_KEY"):
            monkeypatch.delenv(nombre, raising=False)
        for nombre, valor in entorno.items():
            monkeypatch.setenv(nombre, valor)
        assert config._llave_de_supabase() == esperada

    def test_al_arrancar_avisa_en_la_terminal_y_no_intenta_conectarse(self, monkeypatch, capsys):
        import app as aplicacion
        import config
        monkeypatch.setattr(config, "SUPABASE_URL", "https://TU-PROYECTO.supabase.co")
        llamadas: list[int] = []
        monkeypatch.setattr(aplicacion.conversion, "recuperar_pendientes", lambda: llamadas.append(1))
        aplicacion.arrancar()
        salida = capsys.readouterr().out
        assert "AVISO:" in salida and "valores de ejemplo" in salida and "reinicia el servidor" in salida
        assert llamadas == []

    def test_con_una_configuracion_real_si_reanuda_las_conversiones(self, monkeypatch, capsys):
        import app as aplicacion
        llamadas: list[int] = []
        monkeypatch.setattr(aplicacion.conversion, "recuperar_pendientes", lambda: llamadas.append(1))
        aplicacion.arrancar()
        assert llamadas == [1] and "AVISO" not in capsys.readouterr().out


class TestPistasDeFallo:
    """Los fallos de conexión con Supabase se explican en español en el log y en `python -m mvc.models.conexion`."""

    @staticmethod
    def error_de_api(codigo: str, mensaje: str) -> Exception:
        class ErrorDeApi(Exception):
            pass
        error = ErrorDeApi(mensaje)
        error.code = codigo
        return error

    def test_sin_dns_manda_a_revisar_la_url(self):
        class ConnectError(Exception):          # se llama igual que la de httpx: la prueba no necesita importar esa librería
            pass
        assert "SUPABASE_URL" in errores.pista(ConnectError("All connection attempts failed"))
        assert "SUPABASE_URL" in errores.pista(OSError("[Errno 11001] getaddrinfo failed"))

    def test_tabla_que_no_existe_manda_a_ejecutar_el_sql(self):
        error = self.error_de_api("PGRST205", "Could not find the table 'public.usuarios' in the schema cache")
        assert "sql/chordvault.sql" in errores.pista(error)
        assert "sql/chordvault.sql" in errores.pista(self.error_de_api("42P01", 'relation "usuarios" does not exist'))

    def test_permiso_denegado_y_llave_invalida(self):
        assert "permisos" in errores.pista(self.error_de_api("42501", "permission denied for table usuarios"))
        assert "anon/publishable" in errores.pista(self.error_de_api("", "Invalid API key"))

    def test_un_fallo_cualquiera_no_inventa_pistas(self):
        assert errores.pista(ValueError("algo distinto")) == ""

    def test_el_log_agrega_la_pista_solo_cuando_la_hay(self, caplog):
        import logging
        logger = logging.getLogger("prueba.pistas")
        with caplog.at_level(logging.ERROR, logger="prueba.pistas"):
            errores.registrar(logger, "E104", OSError("[Errno 11001] getaddrinfo failed"))
            errores.registrar(logger, "E104", ValueError("otro fallo"))
        primero, segundo = [r.getMessage() for r in caplog.records]
        assert "| pista: no se pudo llegar a Supabase" in primero
        assert "pista" not in segundo

    def test_la_comprobacion_de_conexion_traduce_el_fallo_de_cada_tabla(self, monkeypatch):
        class Consulta:
            def __getattr__(self, _):
                return lambda *a, **k: self

            def execute(self):
                raise OSError("[Errno 11001] getaddrinfo failed")

        class Cliente:
            def table(self, _):
                return Consulta()

        monkeypatch.setattr(conexion, "obtenerCliente", lambda nuevo=False: Cliente())
        resultados = conexion.probarConexion()
        assert len(resultados) == 7 and not any(bien for _, bien, _ in resultados)
        assert all("SUPABASE_URL" in detalle for _, _, detalle in resultados)


# ============================================================================ GitHub, secretos y VS Code
RUTAS_QUE_SE_IGNORAN = [".env", ".secret_key", ".venv/Scripts/python.exe", "venv/bin/python", "logs/chordvault.log",
                        "app.log", "almacen/1/audio/a.mp3", "mvc/__pycache__/x.cpython-314.pyc", "entrega.zip",
                        ".pytest_cache/v/cache/lastfailed", ".DS_Store", "Thumbs.db"]
JWT = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
LLAVE_NUEVA = re.compile(r"sb_(?:secret|publishable)_[A-Za-z0-9]{20,}")


@pytest.fixture
def repositorio_de_prueba(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git no está instalado")
    shutil.copy(RAIZ / ".gitignore", tmp_path / ".gitignore")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def ignorados_por_git(repositorio: Path, rutas: list[str]) -> set[str]:
    resultado = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=repositorio, input="\n".join(rutas),
                               capture_output=True, text=True)
    return set(resultado.stdout.split("\n")) - {""}


class TestGitYSecretos:
    def test_gitignore_protege_lo_que_no_debe_subirse(self, repositorio_de_prueba):
        assert ignorados_por_git(repositorio_de_prueba, RUTAS_QUE_SE_IGNORAN) == set(RUTAS_QUE_SE_IGNORAN)

    def test_gitignore_no_oculta_ningun_archivo_del_proyecto(self, repositorio_de_prueba):
        todos = [str(r.relative_to(RAIZ)).replace(os.sep, "/") for r in archivos_del_proyecto()]
        assert len(todos) > 100
        assert ignorados_por_git(repositorio_de_prueba, todos) == set()

    def test_el_ejemplo_de_entorno_si_se_sube_pero_el_env_no(self, repositorio_de_prueba):
        assert ignorados_por_git(repositorio_de_prueba, [".env.example", ".vscode/settings.json"]) == set()
        assert ignorados_por_git(repositorio_de_prueba, [".env", ".env.local"]) == {".env"}

    def test_ningun_archivo_trae_llaves_de_supabase_reales(self):
        for ruta in archivos_del_proyecto():
            if es_texto(ruta):
                texto = ruta.read_text(encoding="utf-8", errors="replace")
                assert not JWT.search(texto), f"{ruta.relative_to(RAIZ)} parece traer una llave JWT"
                assert not LLAVE_NUEVA.search(texto), f"{ruta.relative_to(RAIZ)} parece traer una llave sb_..."

    def test_el_codigo_no_escribe_la_llave_en_el_codigo(self):
        for ruta in codigo_de_la_aplicacion():
            assert not re.search(r"""SUPABASE_KEY\s*=\s*["'][^"']+["']""", ruta.read_text(encoding="utf-8")), ruta.name

    def test_la_llave_service_role_se_rechaza(self):
        import base64
        carga = base64.urlsafe_b64encode(json.dumps({"role": "service_role"}).encode()).decode().rstrip("=")
        assert conexion._es_llave_secreta(f"eyJhbGciOiJIUzI1NiJ9.{carga}.firma-de-prueba")
        assert conexion._es_llave_secreta("sb_secret_" + "x" * 20)
        assert not conexion._es_llave_secreta("sb_publishable_" + "x" * 20)

    def test_vscode(self):
        if not (RAIZ / ".vscode").is_dir():
            pytest.skip("Falta la carpeta .vscode: créala con los dos archivos del README (paso 3.1)")
        ajustes = json.loads(leer(".vscode/settings.json"))
        assert ajustes["python.terminal.useEnvFile"] is True            # igual que el proyecto del profesor
        lanzador = json.loads(leer(".vscode/launch.json"))
        configuraciones = {c["name"]: c for c in lanzador["configurations"]}
        servidor = configuraciones["ChordVault (http://localhost:8081)"]
        assert servidor["program"] == "${workspaceFolder}/app.py" and servidor["args"] == ["8081"]
        assert configuraciones["Probar conexión con Supabase"]["module"] == "mvc.models.conexion"

    def test_gitattributes(self):
        texto = leer(".gitattributes")
        assert "* text=auto" in texto and "static/js/vendor/*" in texto

    def test_no_se_incluye_la_licencia_del_profesor(self):
        assert not (RAIZ / "LICENSE").exists(), "La licencia del proyecto base es del profesor: no se copia"

    def test_todos_los_archivos_de_texto_son_utf8_sin_bom(self):
        for ruta in archivos_del_proyecto():
            if es_texto(ruta):
                crudo = ruta.read_bytes()
                assert not crudo.startswith(b"\xef\xbb\xbf"), f"{ruta.relative_to(RAIZ)} tiene BOM"
                crudo.decode("utf-8")


# ============================================================================ archivos estáticos y PWA
CARPETAS_ESTATICAS = ["static"] + sorted(
    str(p.relative_to(RAIZ)).replace(os.sep, "/") for p in (RAIZ / "static").rglob("*") if p.is_dir())


def pedir_estatico(ruta: str):
    """Pide un archivo al servidor de archivos estáticos de web.py (el mismo que usa `python app.py`)."""
    from wsgiref.util import setup_testing_defaults
    from web.httpserver import StaticMiddleware
    entorno = {"REQUEST_METHOD": "GET", "PATH_INFO": ruta}
    setup_testing_defaults(entorno)
    respuesta: dict = {}

    def inicio(estado, cabeceras, info=None):
        respuesta["estado"], respuesta["cabeceras"] = estado, dict(cabeceras)

    def aplicacion(entorno, inicio):
        inicio("599 LA_APLICACION", [])
        return [b""]

    cuerpo = b"".join(StaticMiddleware(aplicacion)(entorno, inicio))
    return respuesta["estado"], respuesta["cabeceras"], cuerpo


def tamano_png(ruta: Path) -> tuple[int, int]:
    import struct
    crudo = ruta.read_bytes()
    assert crudo[:8] == b"\x89PNG\r\n\x1a\n", ruta
    return struct.unpack(">II", crudo[16:24])


class TestArchivosEstaticos:
    @pytest.mark.parametrize("carpeta", CARPETAS_ESTATICAS)
    def test_cada_carpeta_estatica_tiene_su_index_en_blanco(self, carpeta):
        """Igual que el proyecto del profesor: así web.py no muestra la lista de archivos de la carpeta."""
        indice = RAIZ / carpeta / "index.html"
        assert indice.is_file() and indice.read_text(encoding="utf-8").strip() == ""

    @pytest.mark.parametrize("carpeta", CARPETAS_ESTATICAS)
    def test_el_servidor_no_muestra_el_contenido_de_las_carpetas(self, carpeta, monkeypatch):
        monkeypatch.chdir(RAIZ)
        estado, _, cuerpo = pedir_estatico("/" + carpeta + "/")
        assert estado.startswith("200") and cuerpo.strip() == b"", (carpeta, estado, cuerpo[:80])

    @pytest.mark.parametrize("ruta,tipo", [("/static/css/style.css", "text/css"), ("/static/js/script.js", "javascript"),
                                           ("/static/manifest.json", "json"), ("/static/img/logo.svg", "svg"),
                                           ("/static/img/icono-192.png", "image/png")])
    def test_el_servidor_entrega_los_archivos_con_su_tipo(self, ruta, tipo, monkeypatch):
        monkeypatch.chdir(RAIZ)
        estado, cabeceras, cuerpo = pedir_estatico(ruta)
        assert estado.startswith("200") and len(cuerpo) > 0
        assert tipo in {k.lower(): v for k, v in cabeceras.items()}.get("content-type", ""), cabeceras

    @pytest.mark.parametrize("ruta", ["/almacen/", "/logs/", "/.env", "/app.py", "/config.py", "/.secret_key",
                                      "/sql/chordvault.sql", "/mvc/models/conexion.py"])
    def test_lo_que_no_es_static_no_lo_sirve_el_servidor_de_archivos(self, ruta, monkeypatch):
        monkeypatch.chdir(RAIZ)
        estado, _, _ = pedir_estatico(ruta)
        assert estado.startswith("599"), f"{ruta} lo atendió el servidor de archivos estáticos"

    def test_manifest_para_instalar_la_app_en_el_celular(self):
        datos = json.loads(leer("static/manifest.json"))
        assert datos["display"] == "standalone" and datos["start_url"] == "/index" and datos["scope"] == "/"
        assert datos["name"] == "ChordVault" and datos["lang"] == "es-MX"
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", datos["theme_color"]) and re.fullmatch(r"#[0-9A-Fa-f]{6}", datos["background_color"])
        tamanos = {}
        for icono in datos["icons"]:
            assert icono["src"].startswith("/static/img/") and (RAIZ / icono["src"].lstrip("/")).is_file(), icono
            tamanos[(icono["sizes"], icono["purpose"])] = icono["src"]
        assert ("192x192", "any") in tamanos and ("512x512", "any") in tamanos and ("512x512", "maskable") in tamanos

    def test_los_iconos_miden_lo_que_dicen(self):
        for nombre, lado in (("icono-180.png", 180), ("icono-192.png", 192), ("icono-512.png", 512),
                             ("icono-512-maskable.png", 512)):
            assert tamano_png(RAIZ / "static/img" / nombre) == (lado, lado), nombre

    def test_el_tema_del_navegador_coincide_con_el_manifest_y_con_el_css(self):
        """La barra del navegador toma el color del encabezado: el de la hoja de estilos, en cada tema.

        El manifest (la app instalada) usa el del tema claro; la página elige entre los dos según el tema del usuario.
        """
        css = sin_comentarios_css(leer("static/css/style.css"))

        def encabezado(selector):
            return re.search(r"--encabezado-fondo:\s*(#[0-9A-Fa-f]{6})", "".join(bloques(css, selector))).group(1).upper()

        claro, oscuro = encabezado(":root"), encabezado(':root[data-tema="oscuro"]')
        assert claro != oscuro
        elegido = re.search(r"""name="theme-color" content="\$\('(#[0-9A-Fa-f]{6})' if ctx\.tema == 'oscuro' else '(#[0-9A-Fa-f]{6})'\)\"""",
                            leer("mvc/views/template.html"))
        assert elegido, "template.html debe elegir el theme-color según ctx.tema"
        assert (elegido.group(1).upper(), elegido.group(2).upper()) == (oscuro, claro)
        datos = json.loads(leer("static/manifest.json"))
        assert datos["theme_color"].upper() == claro and datos["background_color"].upper() == claro

    def test_las_librerias_incluidas_traen_su_licencia(self):
        for nombre in ("LICENSE-chartjs.txt", "LICENSE-vexflow.txt"):
            assert (RAIZ / "static/js/vendor" / nombre).stat().st_size > 200
        assert (RAIZ / "static/js/vendor/chart.umd.js").stat().st_size > 100_000
        assert (RAIZ / "static/js/vendor/vexflow.js").stat().st_size > 100_000

    def test_ninguna_pagina_usa_librerias_de_internet(self):
        """Todo se sirve desde /static: la app funciona sin CDN y sin que el celular salga a otros sitios."""
        for ruta in sorted((RAIZ / "mvc/views").rglob("*.html")) + sorted((RAIZ / "static").glob("*.json")):
            texto = ruta.read_text(encoding="utf-8")
            assert not re.search(r"""(?:src|href)\s*=\s*["']https?://""", texto), ruta.relative_to(RAIZ)


# ============================================================================ estilos y JavaScript
def bloques(css: str, selector: str) -> list[str]:
    """Contenido de las llaves de cada regla cuyo selector es exactamente `selector` (sin anidar)."""
    encontrados = []
    for m in re.finditer(re.escape(selector) + r"\s*\{", css):
        nivel, i = 1, m.end()
        while nivel and i < len(css):
            nivel += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        encontrados.append(css[m.end():i - 1])
    return encontrados


COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b(?![-\w])|\b(?:rgb|rgba|hsl|hsla|hwb|lab|lch|oklch|oklab)\(|"
                           r"(?<=[:\s,(])(?:white|black|red|green|blue|gray|grey|orange|yellow|purple|pink|navy)(?=[\s;,)])")


class TestEstilos:
    @pytest.fixture(scope="class")
    def css(self):
        return sin_comentarios_css(leer("static/css/style.css"))

    def test_las_llaves_estan_balanceadas(self, css):
        assert css.count("{") == css.count("}")

    def test_los_colores_solo_estan_en_los_dos_bloques_de_tema(self, css):
        """Un color escrito suelto en una regla no cambia con el tema oscuro y puede quedar ilegible."""
        resto = css
        for selector in (":root", ':root[data-tema="oscuro"]'):
            for cuerpo in bloques(css, selector):
                resto = resto.replace(cuerpo, "")
        sueltos = [m.group(0) for m in COLOR_LITERAL.finditer(resto)]
        assert not sueltos, f"colores escritos fuera de las variables de tema: {sueltos[:8]}"

    def test_cada_variable_usada_esta_definida(self, css):
        """Un var(--nombre) mal escrito no falla: el navegador lo ignora en silencio y el estilo se pierde."""
        definidas = set(re.findall(r"(--[\w-]+)\s*:", css))
        usadas = set(re.findall(r"var\((--[\w-]+)", css))
        assert usadas <= definidas, f"variables sin definir: {sorted(usadas - definidas)}"
        colores_de_tema = set(re.findall(r"(--[\w-]+)\s*:", "".join(bloques(css, ":root"))))
        assert {"--fondo", "--superficie", "--texto", "--acento", "--enlace", "--foco", "--borde"} <= colores_de_tema

    def test_el_tema_oscuro_solo_redefine_variables_que_existen(self, css):
        claro = set(re.findall(r"(--[\w-]+)\s*:", "".join(bloques(css, ":root"))))
        oscuro = set(re.findall(r"(--[\w-]+)\s*:", "".join(bloques(css, ':root[data-tema="oscuro"]'))))
        assert oscuro and oscuro <= claro, sorted(oscuro - claro)

    def test_los_colores_de_texto_de_cada_tema_se_ven_bien(self, css):
        """Contraste mínimo 4.5:1 (WCAG AA) en las combinaciones de texto y fondo más usadas."""
        def valores(selector):
            return dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})", "".join(bloques(css, selector))))

        def luminancia(hex_):
            canales = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            canales = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
            return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]

        def contraste(a, b):
            la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
            return (la + 0.05) / (lb + 0.05)

        claro = valores(":root")
        oscuro = {**claro, **valores(':root[data-tema="oscuro"]')}
        parejas = [("--texto", "--fondo"), ("--texto", "--superficie"), ("--texto-suave", "--superficie"),
                   ("--enlace", "--superficie"), ("--sobre-acento", "--acento"), ("--sobre-peligro", "--peligro-fondo"),
                   ("--exito-texto", "--exito-fondo"), ("--error-texto", "--error-fondo"), ("--info-texto", "--info-fondo"),
                   ("--chip-ok-texto", "--chip-ok-fondo"), ("--chip-espera-texto", "--chip-espera-fondo"),
                   ("--chip-error-texto", "--chip-error-fondo"), ("--encabezado-texto", "--encabezado-fondo")]
        for nombre, tema in (("claro", claro), ("oscuro", oscuro)):
            for texto, fondo in parejas:
                assert contraste(tema[texto], tema[fondo]) >= 4.5, f"tema {nombre}: {texto} sobre {fondo}"

    def test_cuidados_para_el_celular(self, css):
        assert "safe-area-inset-bottom" in css and "safe-area-inset-top" in css      # muescas (viewport-fit=cover)
        assert ":focus-visible" in css and "prefers-reduced-motion: reduce" in css
        assert re.search(r"input\[type=\"text\"\][^{]*\{[^}]*font-size:\s*1rem", css), "campos de 16 px: iOS no hace zoom"
        assert css.count("min-height: 44px") >= 5 and "min-height: 48px" in css       # áreas táctiles
        assert "@media (min-width: 768px)" in css

    def test_las_paginas_declaran_el_color_del_tema_del_usuario(self, cliente):
        """El navegador pinta el fondo según el tema elegido en la cuenta, no según el del teléfono."""
        assert '<meta name="color-scheme" content="light">' in cliente.get("/login").html
        cliente.entrar()
        assert '<meta name="color-scheme" content="light">' in cliente.get("/index").html
        cliente.post("/cambiar_tema", {"tema": "oscuro"}, ajax=True)
        pagina = cliente.get("/index").html
        assert '<meta name="color-scheme" content="dark">' in pagina and 'data-tema="oscuro"' in pagina

    def test_el_javascript_no_escribe_colores(self):
        for ruta in sorted((RAIZ / "static/js").glob("*.js")):
            assert not COLOR_LITERAL.search(ruta.read_text(encoding="utf-8")), f"{ruta.name} escribe un color: usa las variables CSS"

    def test_el_javascript_no_usa_eval_ni_innerhtml_con_datos(self):
        """innerHTML solo para vaciar un contenedor o para poner HTML que ya armó (y escapó) el servidor."""
        for ruta in sorted((RAIZ / "static/js").glob("*.js")):
            texto = ruta.read_text(encoding="utf-8")
            assert not re.search(r"\beval\s*\(|new Function\s*\(|document\.write", texto), ruta.name
            for numero, linea in enumerate(texto.splitlines(), 1):
                if re.search(r"\.innerHTML\s*\+?=", linea) and not re.search(r"\.innerHTML\s*=\s*(''|\"\")", linea):
                    assert "HTML ya escapado por el servidor" in linea, f"{ruta.name}:{numero}: {linea.strip()}"

    @pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
    @pytest.mark.parametrize("ruta", sorted((RAIZ / "static/js").glob("*.js")), ids=lambda r: r.name)
    def test_el_javascript_no_tiene_errores_de_sintaxis(self, ruta):
        resultado = subprocess.run(["node", "--check", str(ruta)], capture_output=True, text=True)
        assert resultado.returncode == 0, resultado.stderr

    def test_las_vistas_no_tienen_scripts_ni_manejadores_en_linea(self):
        """La política de seguridad (CSP) solo permite scripts del propio sitio: un onclick="..." no se ejecutaría."""
        for ruta in sorted((RAIZ / "mvc/views").rglob("*.html")):
            texto = ruta.read_text(encoding="utf-8")
            assert not re.search(r"<script(?![^>]*\bsrc=)", texto), f"{ruta.name}: <script> en línea"
            assert not re.search(r"\son[a-z]+\s*=\s*[\"']", texto), f"{ruta.name}: manejador de evento en línea"
            assert "javascript:" not in texto, ruta.name


# ============================================================================ SQL
def quitar_comentarios_sql(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def partes_de_primer_nivel(cuerpo: str) -> list[str]:
    partes, nivel, actual = [], 0, []
    for caracter in cuerpo:
        nivel += {"(": 1, ")": -1}.get(caracter, 0)
        if caracter == "," and nivel == 0:
            partes.append("".join(actual).strip())
            actual = []
        else:
            actual.append(caracter)
    if "".join(actual).strip():
        partes.append("".join(actual).strip())
    return partes


def esquema_del_sql() -> dict[str, SimpleNamespace]:
    """Lee sql/chordvault.sql: columnas (tipo, largo, obligatoria, valor por omisión), llaves foráneas, únicos y CHECK."""
    sql = quitar_comentarios_sql(leer("sql/chordvault.sql"))
    tablas: dict[str, SimpleNamespace] = {}
    for m in re.finditer(r"create table if not exists public\.(\w+)\s*\((.*?)\n\);", sql, re.S | re.I):
        tabla = SimpleNamespace(columnas={}, orden=[], foraneas=set(), unicos=set(), checks={}, llave="")
        for parte in partes_de_primer_nivel(m.group(2)):
            parte = " ".join(parte.split())
            if parte.lower().startswith("constraint"):
                nombre = parte.split()[1]
                if re.match(r"constraint \w+ unique", parte, re.I):
                    tabla.unicos.add(tuple(c.strip() for c in re.search(r"unique \((.*?)\)", parte, re.I).group(1).split(",")))
                elif re.match(r"constraint \w+ check", parte, re.I):
                    tabla.checks[nombre] = parte[parte.lower().index("check") + 5:].strip()
                continue
            c = re.match(r"(\w+) (bigint|integer|smallint|text|timestamptz|double precision|varchar\((\d+)\))(.*)", parte, re.I)
            assert c, f"no se entiende la columna: {parte}"
            nombre, tipo, largo, resto = c.group(1), c.group(2).split("(")[0].lower(), c.group(3), c.group(4)
            defecto = re.search(r"default (.+?)(?: not null| references| primary key|$)", resto, re.I)
            tabla.orden.append(nombre)
            tabla.columnas[nombre] = SimpleNamespace(
                tipo=tipo, largo=int(largo) if largo else None, obligatoria=bool(re.search(r"not null", resto, re.I)),
                defecto=defecto.group(1).strip() if defecto else None)
            if re.search(r"primary key", resto, re.I):
                tabla.llave = nombre
            r = re.search(r"references public\.(\w+) \((\w+)\) on delete (cascade|set null)", resto, re.I)
            if r:
                tabla.foraneas.add((nombre, r.group(1), r.group(3).upper()))
        tablas[m.group(1)] = tabla
    return tablas


class TestEsquemaSql:
    @pytest.fixture(scope="class")
    def esquema(self):
        return esquema_del_sql()

    def test_son_las_siete_tablas_del_proyecto(self, esquema):
        assert set(esquema) == set(conexion.TABLAS) == set(fake_supabase.COLUMNAS)
        assert len(esquema) == 7

    def test_las_columnas_son_las_de_la_base_falsa(self, esquema):
        for tabla, columnas in fake_supabase.COLUMNAS.items():
            assert esquema[tabla].orden == columnas, tabla
            assert esquema[tabla].llave == fake_supabase.PK[tabla], tabla

    def test_las_llaves_primarias_son_identity_bigint(self):
        sql = quitar_comentarios_sql(leer("sql/chordvault.sql"))
        assert len(re.findall(r"bigint generated by default as identity primary key", sql)) == 7

    def test_las_columnas_obligatorias_son_las_de_la_base_falsa(self, esquema):
        for tabla, obligatorias in fake_supabase.OBLIGATORIAS.items():
            en_sql = {c for c, d in esquema[tabla].columnas.items() if d.obligatoria and c != esquema[tabla].llave}
            assert en_sql == set(obligatorias), tabla

    def test_los_valores_por_omision_de_la_base_falsa_estan_en_el_sql(self, esquema):
        for tabla, defectos in fake_supabase.DEFECTOS.items():
            for columna, valor in defectos.items():
                literal = f"'{valor}'" if isinstance(valor, str) else str(valor)
                assert esquema[tabla].columnas[columna].defecto == literal, f"{tabla}.{columna}"

    def test_llaves_foraneas_y_borrado_en_cascada(self, esquema):
        for tabla in fake_supabase.COLUMNAS:
            assert esquema[tabla].foraneas == set(fake_supabase.FORANEAS.get(tabla, [])), tabla

    def test_restricciones_unicas_y_indices(self, esquema):
        sql = quitar_comentarios_sql(leer("sql/chordvault.sql"))
        for tabla in fake_supabase.COLUMNAS:
            assert esquema[tabla].unicos == set(fake_supabase.UNICOS.get(tabla, [])), tabla
        unicos = re.findall(r"create unique index if not exists (\w+)", sql)
        calculados = [nombre for lista in fake_supabase.UNICOS_CALCULADOS.values() for nombre, _ in lista]
        assert sorted(unicos) == sorted(calculados)
        assert "(id_usuario, lower(nombre))" in sql and "where estado = 'en_curso'" in sql
        assert len(re.findall(r"create index if not exists", sql)) == 5

    def test_las_validaciones_check_son_las_de_la_base_falsa(self, esquema):
        for tabla, validaciones in fake_supabase.CHECKS.items():
            assert set(esquema[tabla].checks) == {f"{tabla}_{nombre}_check" for nombre, _ in validaciones}, tabla

    def test_los_valores_permitidos_son_los_catalogos_de_la_aplicacion(self, esquema):
        from mvc.services import catalogos
        def en(tabla, columna):
            cuerpo = esquema[tabla].checks[f"{tabla}_{columna}_check"]
            return set(re.findall(r"'(\w+)'", cuerpo))
        assert en("secciones", "tipo") == set(catalogos.TIPOS_SECCION)
        assert en("lista_canciones", "estado") == set(catalogos.ESTADOS_CONVERSION)
        assert en("usuarios", "tema") == {"claro", "oscuro"}
        assert en("sesiones_practica", "estado") == {"preparada", "en_curso", "finalizada"}
        assert "between 1 and 7" in esquema["rutina_dias"].checks["rutina_dias_dia_check"]
        assert set(catalogos.DIAS) == set(range(1, 8))
        assert "between 1 and 120" in esquema["bloques_rutina"].checks["bloques_rutina_duracion_check"]

    def test_los_catalogos_caben_en_sus_columnas(self, esquema):
        from mvc.services import catalogos
        import config
        largo = lambda tabla, columna: esquema[tabla].columnas[columna].largo
        assert max(len(i) for i in catalogos.INSTRUMENTOS) <= largo("usuarios", "instrumento")
        assert max(map(len, catalogos.GENEROS)) <= largo("lista_canciones", "genero")
        assert max(map(len, catalogos.TONOS)) <= largo("lista_canciones", "tono")
        assert max(map(len, catalogos.TIPOS_SECCION)) <= largo("secciones", "tipo")
        assert max(map(len, catalogos.ESTADOS_CONVERSION)) <= largo("lista_canciones", "estado_conversion")
        assert len(config.AVISO_VERSION) <= largo("usuarios", "aviso_version")
        assert max(len("claro"), len("oscuro")) <= largo("usuarios", "tema")

    @pytest.mark.parametrize("tabla,columna,validador", [
        ("usuarios", "nombre", "error_nombre"), ("lista_canciones", "titulo", "error_titulo"),
        ("lista_canciones", "artista", "error_artista"), ("rutinas", "nombre", "error_nombre_rutina"),
        ("sesiones_practica", "nombre_rutina", "error_nombre_rutina"), ("rutinas", "descripcion", "error_descripcion_rutina"),
        ("bloques_rutina", "nombre", "error_nombre_bloque"), ("sesiones_practica", "meta", "error_meta"),
        ("sesiones_practica", "notas_personales", "error_nota")])
    def test_lo_que_acepta_el_formulario_cabe_en_la_columna(self, esquema, tabla, columna, validador):
        """El largo máximo que valida la aplicación es exactamente el varchar(N) de la columna (ni más ni menos)."""
        from mvc.services import validaciones
        funcion = getattr(validaciones, validador)
        aceptados = [n for n in range(1, 1300) if funcion("a" * n) == ""]
        assert aceptados and max(aceptados) == esquema[tabla].columnas[columna].largo

    def test_el_correo_mas_largo_que_acepta_cabe_en_la_columna(self, esquema):
        from mvc.services import validaciones
        aceptados = [n for n in range(10, 400) if validaciones.error_correo("a" * (n - 9) + "@mail.com") == ""]
        assert max(aceptados) == esquema["usuarios"].columnas["correo"].largo == 254

    def test_el_sql_es_postgresql_valido(self):
        pglast = pytest.importorskip("pglast")
        for archivo in ("sql/chordvault.sql", "sql/reiniciar.sql"):
            assert pglast.parse_sql(leer(archivo)), archivo

    def test_permisos_y_rls(self):
        sql = leer("sql/chordvault.sql")
        activo = quitar_comentarios_sql(sql)
        tablas = {f"public.{t}" for t in conexion.TABLAS}
        assert {t for t in re.findall(r"public\.\w+", re.search(r"grant .*? to anon;", activo, re.S | re.I).group(0))} == tablas
        # Opción A (activa): RLS desactivado en las 7 tablas; sin políticas no funcionaría con RLS activado (lista vacía)
        assert set(re.findall(r"alter table (public\.\w+)\s+disable row level security", activo, re.I)) == tablas
        assert not re.search(r"enable row level security|create policy", activo, re.I)
        # Opción B (comentada): RLS activado + una política abierta para anon en cada tabla
        comentado = "\n".join(l[2:] for l in sql.splitlines() if l.startswith("-- alter table") or l.startswith("-- create policy"))
        assert len(re.findall(r"enable row level security", comentado)) == 7
        assert len(re.findall(r"create policy \"ChordVault anon\" on public\.\w+\s+for all to anon using \(true\) with check \(true\)", comentado)) == 7

    def test_el_sql_se_puede_ejecutar_varias_veces(self):
        sql = quitar_comentarios_sql(leer("sql/chordvault.sql"))
        for instruccion in re.findall(r"create (?:table|index|unique index)[^;]*;", sql, re.I):
            assert "if not exists" in instruccion.lower(), instruccion[:60]
        assert not re.search(r"^\s*(insert\s+into|drop\s|delete\s+from|truncate\b)", sql, re.I | re.M), \
            "chordvault.sql no debe borrar ni insertar datos"

    def test_reiniciar_borra_solo_las_siete_tablas(self):
        activo = quitar_comentarios_sql(leer("sql/reiniciar.sql"))
        instrucciones = [i.strip() for i in activo.split(";") if i.strip()]
        assert len(instrucciones) == 7
        assert all(re.fullmatch(r"drop table if exists public\.(\w+)\s+cascade", i) for i in instrucciones)
        assert {re.search(r"public\.(\w+)", i).group(1) for i in instrucciones} == set(conexion.TABLAS)


# ============================================================================ pantallas: HTML accesible
CAMPOS_SIN_ETIQUETA = {"hidden", "submit", "button", "reset", "image"}
ENCABEZADOS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
CON_NOMBRE = {"a", "button", "summary"}


class RevisorHtml(HTMLParser):
    """Recorre una página y junta lo que una persona con lector de pantalla necesita encontrar."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.titulo = ""
        self.en_titulo = False
        self.ids: list[str] = []
        self.encabezados: list[int] = []
        self.imagenes_sin_alt: list[str] = []
        self.controles: list[tuple[str, dict, bool]] = []
        self.etiquetas_for: set[str] = set()
        self.dentro_de_label = 0
        self.abiertos: list[dict] = []
        self.sin_nombre: list[str] = []
        self.referencias: list[tuple[str, str]] = []
        self.enlaces: list[str] = []
        self.blank_sin_rel: list[str] = []
        self.mains = 0
        self.viewport = False

    def handle_starttag(self, tag, atributos):
        a = {k: (v or "") for k, v in atributos}
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "title":
            self.en_titulo = True
        elif tag == "main":
            self.mains += 1
        elif tag == "meta" and a.get("name") == "viewport":
            self.viewport = True
        if "id" in a:
            self.ids.append(a["id"])
        if tag in ENCABEZADOS:
            self.encabezados.append(ENCABEZADOS[tag])
        if tag == "img":
            if "alt" not in a:
                self.imagenes_sin_alt.append(a.get("src", "?"))
            elif a["alt"]:
                for abierto in self.abiertos:
                    abierto["texto"] += a["alt"]
        if tag == "label":
            self.dentro_de_label += 1
            if "for" in a:
                self.etiquetas_for.add(a["for"])
                self.referencias.append(("for", a["for"]))
        if tag in ("input", "select", "textarea"):
            if not (tag == "input" and a.get("type", "text") in CAMPOS_SIN_ETIQUETA):
                self.controles.append((tag, a, self.dentro_de_label > 0))
        for atributo in ("aria-labelledby", "aria-describedby", "aria-controls"):
            for destino in a.get(atributo, "").split():
                self.referencias.append((atributo, destino))
        if tag == "a":
            href = a.get("href", "")
            self.enlaces.append(href)
            if href.startswith("#") and len(href) > 1:
                self.referencias.append(("href", href[1:]))
            if a.get("target") == "_blank" and "noopener" not in a.get("rel", ""):
                self.blank_sin_rel.append(href)
        if tag in CON_NOMBRE:
            self.abiertos.append({"tag": tag, "atributos": a, "texto": ""})

    def handle_endtag(self, tag):
        if tag == "title":
            self.en_titulo = False
        elif tag == "label":
            self.dentro_de_label -= 1
        if tag in CON_NOMBRE:
            for i in range(len(self.abiertos) - 1, -1, -1):
                if self.abiertos[i]["tag"] == tag:
                    abierto = self.abiertos.pop(i)
                    a = abierto["atributos"]
                    if not (a.get("aria-label", "").strip() or a.get("aria-labelledby") or a.get("title", "").strip()
                            or abierto["texto"].strip()) and not (tag == "a" and "href" not in a):
                        self.sin_nombre.append(f"<{tag} {a}>")
                    break

    def handle_data(self, datos):
        if self.en_titulo:
            self.titulo += datos
        for abierto in self.abiertos:
            abierto["texto"] += datos


def revisar(html: str) -> list[str]:
    """Problemas de accesibilidad básicos de una página (lista vacía = todo bien)."""
    r = RevisorHtml()
    r.feed(html)
    problemas: list[str] = []
    if not r.lang:
        problemas.append("<html> sin lang")
    if not r.titulo.strip():
        problemas.append("<title> vacío")
    if not r.viewport:
        problemas.append("falta <meta name=viewport>")
    if r.mains != 1:
        problemas.append(f"hay {r.mains} <main>")
    if r.encabezados.count(1) != 1:
        problemas.append(f"hay {r.encabezados.count(1)} <h1> (debe haber uno)")
    for anterior, siguiente in zip(r.encabezados, r.encabezados[1:]):
        if siguiente > anterior + 1:
            problemas.append(f"salta de h{anterior} a h{siguiente}")
    repetidos = sorted({i for i in r.ids if r.ids.count(i) > 1})
    if repetidos:
        problemas.append(f"ids repetidos: {repetidos}")
    if r.imagenes_sin_alt:
        problemas.append(f"imágenes sin alt: {r.imagenes_sin_alt}")
    for etiqueta, a, dentro in r.controles:
        con_nombre = (dentro or a.get("id") in r.etiquetas_for or a.get("aria-label", "").strip() or a.get("aria-labelledby"))
        if not con_nombre:
            problemas.append(f"<{etiqueta} name={a.get('name')!r}> sin etiqueta")
    if r.sin_nombre:
        problemas.append(f"sin nombre accesible: {r.sin_nombre}")
    for atributo, destino in r.referencias:
        if destino not in r.ids:
            problemas.append(f"{atributo}=«{destino}» apunta a un id que no existe")
    if r.blank_sin_rel:
        problemas.append(f"target=_blank sin rel=noopener: {r.blank_sin_rel}")
    return problemas


@pytest.fixture
def cuenta_con_datos(cliente, bd):
    """Una cuenta con canciones en tres estados, rutinas, un día asignado, historial de 22 sesiones y una sesión en curso."""
    from datetime import timedelta
    import audio_prueba
    from mvc.models.model_bloques_rutina import ModelBloquesRutina
    from mvc.models.model_lista_canciones import ModelListaCanciones
    from mvc.models.model_rutina_dias import ModelRutinaDias
    from mvc.models.model_rutinas import ModelRutinas
    from mvc.models.model_secciones import ModelSecciones
    from mvc.models.model_sesiones_practica import ModelSesionesPractica
    from mvc.services import archivos, formato, partitura, seguridad

    cliente.entrar()
    uid = bd.tablas["usuarios"][0]["id_usuario"]
    token = seguridad.generar_hash

    canciones = ModelListaCanciones()
    mp3 = audio_prueba.escala_do_mayor()[0]
    lista = canciones.insertarCancion(uid, "Escala de prueba", "ChordVault", "Pop", "C", archivos.guardar_audio(uid, mp3),
                                      formato.ahora_iso())
    documento = partitura.construir([(0.0, 0.6, 60), (0.6, 1.2, 62), (1.2, 1.8, 64)], 100, 2.4)
    ruta_json = archivos.ruta_relativa_partitura(uid, lista["id_cancion"])
    archivos.guardar_json(ruta_json, documento)
    canciones.actualizarEstado(lista["id_cancion"], "lista", None, archivo_partitura=ruta_json,
                               duracion_segundos=documento["duracion_segundos"], tempo_bpm=100)
    ModelSecciones().insertarSeccion(lista["id_cancion"], "verso", 1, 1)
    con_error = canciones.insertarCancion(uid, "Audio sin notas", "Silencio", "Otro", "", archivos.guardar_audio(uid, mp3),
                                          formato.ahora_iso())
    canciones.actualizarEstado(con_error["id_cancion"], "error", "No encontramos notas en el audio")
    pendiente = canciones.insertarCancion(uid, "En la fila", "Alguien", "Rock", "G", archivos.guardar_audio(uid, mp3),
                                          formato.ahora_iso())

    rutinas, bloques, dias = ModelRutinas(), ModelBloquesRutina(), ModelRutinaDias()
    base = rutinas.insertarRutina(uid, "Calentamiento", "Escalas antes de tocar", formato.ahora_iso())
    for nombre, minutos in (("Dedos sueltos", 10), ("Escalas", 15), ("Acordes", 20)):
        bloques.insertarBloque(base["id_rutina"], nombre, minutos)
    for dia in (1, 3, formato.dia_de_hoy()):
        if not dias.existeDia(base["id_rutina"], dia):
            dias.insertarDia(base["id_rutina"], dia)
    rutinas.insertarRutina(uid, "Rutina vacía", None, formato.ahora_iso())

    sesiones = ModelSesionesPractica()
    ahora = formato.ahora_utc()
    for n in range(22):
        antes = ahora - timedelta(hours=3 * n + 2)
        sesion = sesiones.insertarSesion(uid, base["id_rutina"], base["nombre"], "Tocar sin errores" if n % 2 else None)
        sesiones.iniciarSesion(sesion["id_sesion"], uid, antes.isoformat(timespec="seconds"), 3)
        if n % 3 == 0:
            sesiones.guardarNota(sesion["id_sesion"], uid, "Me costó el cambio de acorde.")
        sesiones.finalizarSesion(sesion["id_sesion"], uid, (antes + timedelta(minutes=20 + n)).isoformat(timespec="seconds"),
                                 (20 + n) * 60, n % 4, 3)
    ultima = sesiones.obtenerFinalizadas(uid)[0]
    en_curso = sesiones.insertarSesion(uid, base["id_rutina"], base["nombre"], "Llegar a 80 bpm")
    sesiones.iniciarSesion(en_curso["id_sesion"], uid, formato.ahora_iso(), 3)

    return SimpleNamespace(rutas=[
        "/index", "/repertorio", "/subir_cancion", f"/ver_cancion/{token(lista['id_cancion'])}",
        f"/editar_cancion/{token(lista['id_cancion'])}", f"/borrar_cancion/{token(lista['id_cancion'])}",
        f"/visor/{token(lista['id_cancion'])}", f"/estado_conversion/{token(con_error['id_cancion'])}",
        f"/estado_conversion/{token(pendiente['id_cancion'])}", "/rutinas", "/crear_rutina",
        f"/ver_rutina/{token(base['id_rutina'])}", f"/editar_rutina/{token(base['id_rutina'])}",
        f"/borrar_rutina/{token(base['id_rutina'])}", "/planificador", f"/sesion/{token(en_curso['id_sesion'])}",
        "/estadisticas", "/historial", "/historial?pagina=2", f"/ver_sesion/{token(ultima['id_sesion'])}",
        "/mi_cuenta", "/editar_cuenta", "/cambiar_password", "/eliminar_cuenta", "/aviso_privacidad",
        "/repertorio?texto=escala", "/ruta-que-no-existe"])


class TestElRevisorDetectaProblemas:
    """Para confiar en que «sin problemas» significa algo: el revisor sí encuentra cada falla."""
    PAGINA = ('<html lang="es"><head><title>t</title><meta name="viewport" content="width=device-width"></head>'
              '<body><main><h1>Hola</h1>{}</main></body></html>')

    def test_una_pagina_correcta_no_tiene_problemas(self):
        bien = ('<label for="a">A</label><input id="a"><a href="#a">Ir</a><img src="x.png" alt="">'
                '<button aria-label="Cerrar"><svg></svg></button><a href="/x"><img src="x.png" alt="Logo"></a>'
                '<label>Con <input type="checkbox"></label><input type="hidden"><input type="submit" value="Ok">'
                '<h2>Sub</h2><h3>Sub sub</h3>')
        assert revisar(self.PAGINA.format(bien)) == []

    @pytest.mark.parametrize("fragmento,esperado", [
        ('<input id="a">', "sin etiqueta"),
        ('<textarea name="t"></textarea>', "sin etiqueta"),
        ('<h1>Otro</h1>', "2 <h1>"),
        ('<h3>Salto</h3>', "salta de h1 a h3"),
        ('<p id="x"></p><p id="x"></p>', "ids repetidos"),
        ('<img src="a.png">', "imágenes sin alt"),
        ('<a href="/x"></a>', "sin nombre accesible"),
        ('<button><svg></svg></button>', "sin nombre accesible"),
        ('<a href="#nada">x</a>', "apunta a un id que no existe"),
        ('<label for="z">Z</label>', "apunta a un id que no existe"),
        ('<a href="https://x.com" target="_blank">x</a>', "noopener"),
    ])
    def test_detecta_cada_falla(self, fragmento, esperado):
        assert any(esperado in problema for problema in revisar(self.PAGINA.format(fragmento))), fragmento

    def test_detecta_lo_que_falta_en_toda_la_pagina(self):
        assert any("lang" in p for p in revisar("<html><head><title>t</title></head><body><main><h1>x</h1></main></body></html>"))
        assert any("<main>" in p for p in revisar('<html lang="es"><head><title>t</title></head><body><h1>x</h1></body></html>'))
        assert any("viewport" in p for p in revisar('<html lang="es"><head><title>t</title></head><body><main><h1>x</h1></main></body></html>'))
        assert any("title" in p for p in revisar('<html lang="es"><head></head><body><main><h1>x</h1></main></body></html>'))


RUTAS_SIN_SESION = ["/login", "/registro", "/aviso_privacidad"]
RUTAS_DE_UNA_CUENTA_NUEVA = ["/index", "/repertorio", "/subir_cancion", "/rutinas", "/crear_rutina", "/planificador",
                             "/estadisticas", "/historial", "/mi_cuenta", "/editar_cuenta", "/cambiar_password",
                             "/eliminar_cuenta"]
NO_SON_PAGINAS = ("/static/", "/audio/", "/midi/", "/partitura/", "/estado_conversion_json/", "/cerrar_sesion")


def pagina(cliente, ruta: str):
    respuesta = cliente.get(ruta)
    if respuesta.estado in (301, 302, 303) and respuesta.ubicacion:
        respuesta = cliente.get(respuesta.ubicacion)
    return respuesta


class TestPantallasAccesibles:
    @pytest.mark.parametrize("ruta", RUTAS_SIN_SESION)
    def test_pantallas_sin_sesion(self, cliente, ruta):
        assert revisar(pagina(cliente, ruta).html) == []

    @pytest.mark.parametrize("ruta", RUTAS_DE_UNA_CUENTA_NUEVA)
    def test_pantallas_de_una_cuenta_nueva(self, cliente, ruta):
        cliente.entrar()
        respuesta = pagina(cliente, ruta)
        assert respuesta.estado == 200, ruta
        assert revisar(respuesta.html) == [], ruta

    def test_pantallas_de_una_cuenta_con_datos(self, cliente, cuenta_con_datos):
        malas = {}
        for ruta in cuenta_con_datos.rutas:
            respuesta = pagina(cliente, ruta)
            if ruta == "/ruta-que-no-existe":
                assert respuesta.estado == 404
            else:
                assert respuesta.estado == 200, (ruta, respuesta.estado)
            problemas = revisar(respuesta.html)
            if problemas:
                malas[ruta] = problemas
        assert malas == {}

    def test_los_errores_y_pantallas_especiales_tambien(self, cliente, monkeypatch):
        from mvc.services import sesion

        def explota():
            raise ValueError("fallo fuera de un controlador")

        cliente.entrar()
        assert revisar(cliente.get("/ruta-que-no-existe").html) == []                  # 404
        monkeypatch.setattr(sesion, "escribir_cookie", lambda: None)
        monkeypatch.setattr("mvc.services.pipeline._revisar_tamano", explota)
        r = cliente.post("/editar_cuenta", {"nombre": "Ana", "correo": "ana@correo.com", "instrumento": "Guitarra"})
        assert r.estado == 500 and "Código: E999" in r.html
        assert revisar(r.html) == []                                                    # pantalla de error

    def test_ningun_enlace_interno_esta_roto(self, cliente, cuenta_con_datos):
        """Sigue cada enlace (<a href>) de cada pantalla: ninguno debe terminar en 404 ni en error del servidor."""
        pendientes, vistos, rotos = list(cuenta_con_datos.rutas[:-1]), set(), {}
        while pendientes and len(vistos) < 120:
            ruta = pendientes.pop(0)
            if ruta in vistos:
                continue
            vistos.add(ruta)
            respuesta = pagina(cliente, ruta)
            if respuesta.estado != 200:
                rotos[ruta] = respuesta.estado
                continue
            if "text/html" not in (respuesta.cabecera("Content-Type") or ""):
                continue
            r = RevisorHtml()
            r.feed(respuesta.html)
            for href in r.enlaces:
                if href.startswith("/") and not href.startswith("//") and not href.startswith(NO_SON_PAGINAS):
                    pendientes.append(href)
        assert rotos == {}, rotos
        assert len(vistos) >= len(cuenta_con_datos.rutas) - 1

    def test_las_imagenes_y_estilos_de_cada_pantalla_existen(self, cliente, cuenta_con_datos):
        for ruta in cuenta_con_datos.rutas[:12]:
            html = pagina(cliente, ruta).html
            for destino in re.findall(r"""(?:src|href)=["'](/static/[^"'?#]+)""", html):
                assert (RAIZ / destino.lstrip("/")).is_file(), f"{ruta} usa {destino}, que no existe"


# ============================================================================ README
class TestReadme:
    @pytest.fixture(scope="class")
    def texto(self):
        return leer("README.md")

    @pytest.mark.parametrize("comando", [
        "python -m venv .venv", r".venv\Scripts\Activate.ps1", "pip install -r requirements.txt",
        "python -m mvc.models.conexion", "python app.py 8081", "python -m pytest", "pip install -r requirements-dev.txt",
        "pip install -r requirements-audio.txt", "git init", "git branch -M main",
        "git remote add origin https://github.com/stephaniesantander63-droid/ChordVault.git", "git fetch origin",
        "git reset origin/main", "git push -u origin main"])
    def test_explica_el_comando(self, texto, comando):
        assert comando in texto

    @pytest.mark.parametrize("archivo", ["sql/chordvault.sql", "sql/reiniciar.sql", ".env.example", "requirements.txt",
                                         "requirements-dev.txt", "requirements-audio.txt", "runtime.txt"])
    def test_menciona_cada_archivo_importante(self, texto, archivo):
        assert archivo in texto
        assert (RAIZ / archivo).is_file()

    def test_los_archivos_y_rutas_que_nombra_existen(self, texto):
        for ruta in set(re.findall(r"`((?:mvc|static|sql|tests)/[\w./-]+\.\w+)`", texto)):
            assert (RAIZ / ruta).is_file(), f"el README menciona {ruta}, que no existe"

    def test_los_archivos_de_vscode_del_readme_son_json_validos(self, texto):
        """La carpeta .vscode no viaja con el proyecto (la herramienta de copia no puede escribirla): va en el README."""
        bloques = re.findall(r"`\.vscode/(settings|launch)\.json`\s+```json\n(.*?)\n```", texto, re.S)
        assert sorted(nombre for nombre, _ in bloques) == ["launch", "settings"]
        datos = {nombre: json.loads(cuerpo) for nombre, cuerpo in bloques}
        assert datos["settings"]["python.terminal.useEnvFile"] is True
        assert any(c.get("args") == ["8081"] for c in datos["launch"]["configurations"])
        if (RAIZ / ".vscode").is_dir():                   # si ya la creaste, tiene que decir lo mismo que el README
            for nombre, contenido in datos.items():
                assert json.loads(leer(f".vscode/{nombre}.json")) == contenido

    def test_explica_los_codigos_de_error_y_el_rls(self, texto):
        for frase in ("E101", "E601", "E999", "RLS", "service_role", "VexFlow", "Chart.js", "OneDrive"):
            assert frase in texto, frase
