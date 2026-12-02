"""Conexión compartida a Supabase (solo con la anon/publishable key).

Todos los modelos usan el mismo cliente: así la aplicación no abre una conexión por tabla.
Para comprobar que .env y las 7 tablas están bien, ejecuta:

    python -m mvc.models.conexion
"""
import base64
import json
import logging
import threading
from typing import Any

from supabase import Client, create_client

import config
from mvc.services import errores, seguridad

logger = logging.getLogger(__name__)

TABLAS: tuple[str, ...] = (
    "usuarios", "lista_canciones", "secciones", "rutinas",
    "rutina_dias", "bloques_rutina", "sesiones_practica",
)

_cliente: Client | None = None
_candado = threading.Lock()


class ConfiguracionError(RuntimeError):
    """Falta o es incorrecta la configuración de Supabase en .env."""


def _es_llave_secreta(llave: str) -> bool:
    """Detecta una llave service_role / secret, que NO debe usarse en este proyecto."""
    if llave.startswith("sb_secret_"):
        return True
    partes = llave.split(".")
    if len(partes) == 3:
        try:
            relleno = "=" * (-len(partes[1]) % 4)
            carga = json.loads(base64.urlsafe_b64decode(partes[1] + relleno))
            return carga.get("role") == "service_role"
        except Exception:  # noqa: BLE001 - si no se puede leer, se asume que no es JWT
            return False
    return False


def _crear() -> Client:
    problema = config.problema_de_configuracion()      # falta algo, o .env sigue con los valores de ejemplo
    if problema:
        raise ConfiguracionError(problema)
    if _es_llave_secreta(config.SUPABASE_KEY):
        raise ConfiguracionError(
            "SUPABASE_KEY es una llave secreta (service_role). Usa la anon/publishable key; "
            "la llave secreta nunca se usa en este proyecto ni se sube a GitHub"
        )
    return create_client(config.SUPABASE_URL, config.SUPABASE_KEY)


def obtenerCliente(nuevo: bool = False) -> Client:
    """Regresa el cliente compartido (o uno nuevo si nuevo=True)."""
    global _cliente
    if nuevo:
        return _crear()
    with _candado:
        if _cliente is None:
            _cliente = _crear()
        return _cliente


def reiniciarCliente() -> None:
    """Olvida el cliente compartido (se usa en las pruebas)."""
    global _cliente
    with _candado:
        _cliente = None


class ModeloBase:
    """Base de los modelos: guarda el cliente de Supabase y agrega el token firmado de cada fila."""

    def __init__(self) -> None:
        self.supabase: Client = obtenerCliente()

    @staticmethod
    def _con_token(fila: dict[str, Any], campo_id: str) -> dict[str, Any]:
        """Copia la fila y le agrega 'token' = "id:firma" para usarlo en las URL."""
        nueva = dict(fila)
        nueva["token"] = seguridad.generar_hash(int(fila[campo_id]))
        return nueva


def probarConexion() -> list[tuple[str, bool, str]]:
    """Consulta cada tabla y regresa (tabla, funciona, detalle)."""
    resultados: list[tuple[str, bool, str]] = []
    try:
        cliente = obtenerCliente()
    except Exception as error:  # noqa: BLE001
        return [("conexión", False, str(error))]
    for tabla in TABLAS:
        try:
            # SELECT * FROM <tabla> LIMIT 1;
            cliente.table(tabla).select("*").limit(1).execute()
            resultados.append((tabla, True, "ok"))
        except Exception as error:  # noqa: BLE001
            resultados.append((tabla, False, errores.pista(error) or str(error)[:120]))
    return resultados


if __name__ == "__main__":
    print("Comprobando la conexión con Supabase...")
    salida = probarConexion()
    for nombre, bien, detalle in salida:
        print(f"  [{'OK' if bien else 'FALLA'}] {nombre}: {detalle}")
    if all(bien for _, bien, _ in salida):
        print("Todo listo: las 7 tablas responden.")
    else:
        print("Revisa .env (SUPABASE_URL y SUPABASE_KEY) y ejecuta sql/chordvault.sql en el SQL Editor de Supabase.")
