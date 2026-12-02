"""RF01 - Consultar el aviso de privacidad (ruta pública /aviso_privacidad)."""
import logging

import web

import config
from mvc.controllers.comun import capturar, render
from mvc.services import plantillas

logger = logging.getLogger(__name__)


class AvisoPrivacidad:

    @capturar("RF01")
    def GET(self):
        # RF01 (flujo de error): si el texto no se puede cargar, se muestra el error E101
        # y el formulario de registro tampoco se muestra (ver registro.py).
        if not plantillas.aviso_disponible():
            raise RuntimeError("No se encontró el texto del aviso de privacidad")
        return render.aviso_privacidad(config.AVISO_VERSION, config.AVISO_RESPONSABLE, config.AVISO_CONTACTO)
