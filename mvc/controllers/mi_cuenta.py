"""RF06 - Consultar mis datos personales (ruta privada /mi_cuenta)."""
import logging

from mvc.controllers.comun import capturar, redirigir, render, usuario
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import sesion

logger = logging.getLogger(__name__)


class MiCuenta:

    @capturar("RF06")
    def GET(self):
        # SELECT ... FROM usuarios WHERE id_usuario = ?;  (solo el usuario de la sesión, RNT02.2)
        perfil = ModelUsuarios().buscarPerfil(usuario())
        if not perfil:
            # RF06 (error): la fila ya no existe
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")
        return render.mi_cuenta(perfil)
