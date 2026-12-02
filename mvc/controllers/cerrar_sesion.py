"""RF05 - Cerrar sesión (ruta privada /cerrar_sesion).

Solo existe POST: si se abre la dirección escrita (GET), web.py responde «Método no permitido» (405)
y la sesión no se cierra. No se agrega GET a propósito (RF05, flujo de error 2).
"""
import logging

from mvc.controllers.comun import capturar, redirigir
from mvc.services import sesion

logger = logging.getLogger(__name__)


class CerrarSesion:

    @capturar("RF05")
    def POST(self):
        sesion.cerrar()
        redirigir("/login", "Sesión cerrada correctamente")
