"""RF09 - Eliminar mi cuenta (ruta privada /eliminar_cuenta, con confirmación de RNT10)."""
import logging

from mvc.controllers.comun import capturar, formulario, redirigir, render, usuario
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import archivos, seguridad, sesion

logger = logging.getLogger(__name__)

MSG_PASSWORD_VACIA = "Escribe tu contraseña para confirmar"
MSG_PASSWORD_INCORRECTA = "La contraseña es incorrecta"


class EliminarCuenta:

    @capturar("RF09")
    def GET(self):
        return render.eliminar_cuenta("")

    @capturar("RF09")
    def POST(self):
        id_usuario = usuario()
        password = formulario().get("password") or ""
        if not password:
            return render.eliminar_cuenta(MSG_PASSWORD_VACIA)

        modelo = ModelUsuarios()
        hash_guardado = modelo.obtenerHash(id_usuario)
        if hash_guardado is None:
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")
        if not seguridad.verificar_password(hash_guardado, password):
            return render.eliminar_cuenta(MSG_PASSWORD_INCORRECTA)   # no se elimina nada

        # DELETE FROM usuarios WHERE id_usuario = ?;
        # Una sola instrucción: las llaves foráneas ON DELETE CASCADE eliminan canciones, secciones,
        # rutinas, días, bloques y sesiones. Es atómica: o se borra todo o no se borra nada.
        modelo.eliminarUsuario(id_usuario)

        # RF09.6 y RF09.2 (error): los archivos se borran DESPUÉS de confirmar la baja en la base.
        # Si algún archivo no se puede borrar, solo se registra en el log; el usuario no ve el error.
        try:
            archivos.borrar_carpetas_usuario(id_usuario)
        except Exception as error:  # noqa: BLE001
            logger.error("E109 | usuario=%s | no se pudieron borrar los archivos: %s",
                         id_usuario, type(error).__name__)

        sesion.cerrar()
        redirigir("/login", "Tu cuenta fue eliminada")
