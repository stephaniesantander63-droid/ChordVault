"""Cargar canciones de ejemplo (ruta /cargar_ejemplos).

Sirve para cuentas que ya existían antes de que hubiera repertorio de ejemplo, o para recuperar las que se
eliminaron. Solo agrega lo que falta: nunca duplica ni toca las canciones propias del usuario.
"""
import logging

from mvc.controllers.comun import capturar, redirigir, usuario
from mvc.services import ejemplos

logger = logging.getLogger(__name__)


class CargarEjemplos:

    @capturar("RF19")
    def GET(self):
        redirigir("/repertorio")                 # esta acción solo se hace con el botón (POST con token CSRF)

    @capturar("RF19")
    def POST(self):
        resultado = ejemplos.sembrar(usuario())
        redirigir("/repertorio", ejemplos.mensaje(resultado), "exito" if resultado["fichas"] + resultado["piezas"] else "info")
