"""RF11 - Cambiar al tema oscuro (opcional). Ruta privada /cambiar_tema, solo POST, la usa JavaScript.

El navegador cambia el tema al instante (data-tema en <html>); aquí solo se guarda la preferencia
en usuarios.tema y en la cookie de sesión, para que el siguiente HTML ya salga con el tema correcto.
"""
import logging

from mvc.controllers.comun import capturar, formulario, json_error, json_ok, texto, usuario
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import sesion

logger = logging.getLogger(__name__)


class CambiarTema:

    @capturar("RF11", como_json=True)
    def POST(self):
        tema = texto(formulario(), "tema")
        if tema not in ("claro", "oscuro"):
            return json_error("Tema no válido")
        # UPDATE usuarios SET tema = ? WHERE id_usuario = ?;
        if not ModelUsuarios().actualizarTema(usuario(), tema):
            return json_error("No se pudo guardar tu preferencia de tema", "404 Not Found")
        sesion.cambiar_tema(tema)   # solo si la base lo guardó
        return json_ok(tema=tema)
