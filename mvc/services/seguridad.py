"""Funciones de seguridad: ids firmados, cookies firmadas, contraseñas y tokens CSRF.

- Ids en la URL: "{id}:{firma}" con HMAC-SHA256 (misma idea que la base del profesor,
  para que nadie pueda cambiar el número a mano). La firma NO sustituye la verificación
  del propietario (RNT02): solo evita que se adivinen o enumeren identificadores.
- Cookie de sesión firmada con SECRET_KEY (RNT01, RTT07).
- Contraseñas con werkzeug.security (hash con sal automática, RNT03).
"""
import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

import config

_CLAVE: bytes = config.SECRET_KEY.encode("utf-8")


def _firma(mensaje: bytes) -> str:
    return hmac.new(_CLAVE, mensaje, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- ids firmados
def generar_hash(id_registro: int) -> str:
    """Genera "id:firma" a partir de un id numérico."""
    id_texto = str(int(id_registro))
    return f"{id_texto}:{_firma(id_texto.encode('utf-8'))}"


def validar_hash(token: str | None) -> int | None:
    """Regresa el id si la firma es correcta; si no, None (se trata igual que 'no existe')."""
    if not token or not isinstance(token, str) or not token.isascii():
        return None
    id_texto, separador, _ = token.partition(":")
    if not separador or not id_texto.isdecimal() or len(id_texto) > 18:
        return None
    if hmac.compare_digest(generar_hash(int(id_texto)), token):
        return int(id_texto)
    return None


# ---------------------------------------------------------------- cookies firmadas
def firmar_datos(datos: dict[str, Any]) -> str:
    """Convierte un diccionario en 'cuerpo.firma' seguro para guardarse en una cookie."""
    crudo = json.dumps(datos, separators=(",", ":")).encode("utf-8")
    cuerpo = base64.urlsafe_b64encode(crudo).decode("ascii").rstrip("=")
    return f"{cuerpo}.{_firma(b'cookie|' + cuerpo.encode('ascii'))}"


def leer_datos_firmados(valor: str | None) -> dict[str, Any] | None:
    """Regresa el diccionario si la firma coincide; None si falta, fue alterado o no se entiende."""
    if not valor or not isinstance(valor, str) or not valor.isascii():
        return None
    try:
        cuerpo, separador, firma = valor.rpartition(".")
        if not separador or not hmac.compare_digest(_firma(b"cookie|" + cuerpo.encode("ascii")), firma):
            return None
        relleno = "=" * (-len(cuerpo) % 4)
        datos = json.loads(base64.urlsafe_b64decode(cuerpo + relleno))
        return datos if isinstance(datos, dict) else None
    except Exception:  # noqa: BLE001 - cualquier cookie rara se descarta
        return None


# ---------------------------------------------------------------- CSRF
def nuevo_token_csrf() -> str:
    return secrets.token_urlsafe(32)


def tokens_iguales(esperado: str | None, recibido: str | None) -> bool:
    """Compara dos tokens en tiempo constante (hmac.compare_digest)."""
    if not esperado or not recibido:
        return False
    return hmac.compare_digest(esperado.encode("utf-8"), str(recibido).encode("utf-8"))


# ---------------------------------------------------------------- contraseñas
def cifrar_password(password: str) -> str:
    """Hash con sal automática (RNT03). Nunca se guarda la contraseña en texto plano."""
    try:
        return generate_password_hash(password)
    except (ValueError, AttributeError):  # Python sin hashlib.scrypt
        return generate_password_hash(password, method="pbkdf2:sha256")


_hash_de_relleno: str | None = None


def verificar_password(hash_guardado: str | None, password: str) -> bool:
    """Compara con check_password_hash. Si no hay hash (correo inexistente) hace un cálculo
    de relleno para que la respuesta tarde parecido y no revele si el correo existe."""
    global _hash_de_relleno
    try:
        if not hash_guardado:
            if _hash_de_relleno is None:
                _hash_de_relleno = cifrar_password("relleno-" + secrets.token_hex(8))
            check_password_hash(_hash_de_relleno, password)
            return False
        return check_password_hash(hash_guardado, password)
    except Exception:  # noqa: BLE001
        return False
