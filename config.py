"""Configuración de ChordVault.

Lee el archivo .env (con python-dotenv) y define las constantes del proyecto.
Las llaves nunca se escriben en el código: viven en .env, que no se sube a GitHub
(el repositorio solo incluye .env.example).
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

# Carpeta donde vive este archivo = raíz del proyecto
RAIZ: Path = Path(__file__).resolve().parent

load_dotenv(RAIZ / ".env")


def _entero_positivo(nombre: str, defecto: int) -> int:
    """Lee una variable de entorno entera y positiva; si no es válida usa el valor por omisión."""
    try:
        valor = int((os.environ.get(nombre) or "").strip() or defecto)
    except ValueError:
        return defecto
    return valor if valor > 0 else defecto


def _clave_secreta() -> str:
    """Regresa la SECRET_KEY de .env (mínimo 32 caracteres).

    Si falta o es muy corta se crea una clave aleatoria una sola vez y se guarda en
    el archivo local .secret_key (también fuera de GitHub), para que la aplicación
    arranque sin fallar y las sesiones sigan siendo válidas al reiniciar el servidor.
    """
    valor = (os.environ.get("SECRET_KEY") or "").strip()
    if len(valor) >= 32:
        return valor

    archivo = RAIZ / ".secret_key"
    try:
        if archivo.exists():
            guardada = archivo.read_text(encoding="utf-8").strip()
            if len(guardada) >= 32:
                return guardada
        nueva = secrets.token_urlsafe(48)
        archivo.write_text(nueva, encoding="utf-8")
    except OSError:
        nueva = secrets.token_urlsafe(48)  # sin permisos de escritura: clave solo de esta ejecución

    print(
        "AVISO: SECRET_KEY no está en .env (o tiene menos de 32 caracteres). "
        "Se usa una clave local generada automáticamente. Agrega SECRET_KEY a .env para controlarla."
    )
    return nueva


# --- Supabase (solo la anon key; nunca la service_role) ---
# Textos de la plantilla .env.example (o del ejemplo del README) que alguien pudo olvidar cambiar.
_MARCADORES_DE_EJEMPLO = ("tu-proyecto", "tu_proyecto", "tu_anon_key", "tu-anon-key", "xxxxxxxx", "...")


def _parece_ejemplo(valor: str) -> bool:
    """True si el valor sigue siendo un marcador de la plantilla y no un dato real."""
    minusculas = valor.lower()
    return any(marcador in minusculas for marcador in _MARCADORES_DE_EJEMPLO)


def _llave_de_supabase() -> str:
    """La llave anon/publishable. Se escribe SUPABASE_KEY, pero también se acepta SUPABASE_PUBLISHABLE_KEY,
    que es como el panel de Supabase (Connect > Flask) llama a la misma llave. Si vienen las dos, gana la
    que no sea de ejemplo."""
    principal = (os.environ.get("SUPABASE_KEY") or "").strip()
    alterna = (os.environ.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    if principal and not _parece_ejemplo(principal):
        return principal
    return alterna or principal


SUPABASE_URL: str = (os.environ.get("SUPABASE_URL") or "").strip()
SUPABASE_KEY: str = _llave_de_supabase()

# --- Seguridad (RNT01, RNT03, RTT07) ---
SECRET_KEY: str = _clave_secreta()
COOKIE_SEGURA: bool = (os.environ.get("COOKIE_SEGURA") or "0").strip() == "1"
SESION_SEGUNDOS: int = 8 * 60 * 60  # la sesión vence a las 8 horas de haberse iniciado
AVISO_VERSION: str = "1.0"
# Datos que se muestran en el Aviso de Privacidad (RF01). Cámbialos en .env antes de publicar la app.
AVISO_RESPONSABLE: str = (os.environ.get("AVISO_RESPONSABLE") or
                          "El equipo de desarrollo de ChordVault (proyecto escolar)").strip()
AVISO_CONTACTO: str = (os.environ.get("AVISO_CONTACTO") or
                       "Con el equipo de desarrollo, a través del profesor responsable del proyecto").strip()

# --- Archivos (RNT05, RTT04) ---
_almacen = Path((os.environ.get("ALMACEN_DIR") or "almacen").strip())
ALMACEN_DIR: Path = (_almacen if _almacen.is_absolute() else RAIZ / _almacen).resolve()
MAX_MB: int = _entero_positivo("MAX_MB", 20)
MAX_BYTES: int = MAX_MB * 1024 * 1024               # 20 971 520 bytes con el valor por omisión
MAX_CONTENT_LENGTH: int = (MAX_MB + 1) * 1024 * 1024  # el archivo más el resto del formulario

# --- Conversión de audio (RTT05) ---
MAX_CONVERSIONES: int = 2

# --- Repertorio de ejemplo ---
# Con 1 (valor por omisión), cada cuenta nueva empieza con canciones de ejemplo (fichas de éxitos y piezas que sí
# suenan). Con 0 las cuentas nuevas empiezan vacías; el botón «Cargar canciones de ejemplo» sigue disponible.
CARGAR_EJEMPLOS: bool = (os.environ.get("CARGAR_EJEMPLOS") or "1").strip() != "0"

# --- Fechas y horas (RNT11) ---
ZONA_HORARIA: str = "America/Mexico_City"

# --- Registro de eventos (RNT07) ---
LOG_DIR: Path = RAIZ / "logs"
LOG_ARCHIVO: Path = LOG_DIR / "chordvault.log"


def supabase_configurado() -> bool:
    """True si .env trae la URL y la llave de Supabase."""
    return bool(SUPABASE_URL and SUPABASE_KEY)


def problema_de_configuracion() -> str | None:
    """Una frase que explica qué está mal en .env (falta algo o quedaron los valores de ejemplo), o None."""
    if not supabase_configurado():
        return "Faltan SUPABASE_URL y SUPABASE_KEY en el archivo .env"
    if _parece_ejemplo(SUPABASE_URL) or _parece_ejemplo(SUPABASE_KEY):
        return ("SUPABASE_URL o SUPABASE_KEY todavía tienen los valores de ejemplo de .env.example: "
                "pega tu Project URL y tu llave anon/publishable de Supabase")
    if not SUPABASE_URL.startswith(("http://", "https://")):
        return "SUPABASE_URL debe empezar con https:// (cópiala completa desde Project Settings > API)"
    return None
