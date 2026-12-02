"""RF08 - Cambiar mi contraseña (ruta privada /cambiar_password)."""
import logging

from mvc.controllers.comun import capturar, formulario, redirigir, render, usuario
from mvc.controllers.registro import MSG_PASSWORDS_DISTINTAS
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import seguridad, sesion, validaciones

logger = logging.getLogger(__name__)

MSG_ACTUAL_INCORRECTA = "La contraseña actual es incorrecta"
MSG_NUEVA_IGUAL = "La contraseña nueva debe ser distinta de la actual"


class CambiarPassword:

    @capturar("RF08")
    def GET(self):
        return render.cambiar_password({})

    @capturar("RF08")
    def POST(self):
        id_usuario = usuario()
        form = formulario()
        # Las contraseñas no se recortan (RNT08.6 solo aplica a campos de texto)
        actual = form.get("actual") or ""
        nueva = form.get("nueva") or ""
        confirmar = form.get("confirmar") or ""

        modelo = ModelUsuarios()
        # SELECT password_hash FROM usuarios WHERE id_usuario = ?;
        hash_guardado = modelo.obtenerHash(id_usuario)
        if hash_guardado is None:
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")

        err: dict[str, str] = {}
        actual_correcta = bool(actual) and seguridad.verificar_password(hash_guardado, actual)
        if not actual_correcta:
            err["actual"] = MSG_ACTUAL_INCORRECTA
        if mensaje := validaciones.error_password(nueva):
            err["nueva"] = mensaje
        elif actual_correcta and nueva == actual:
            err["nueva"] = MSG_NUEVA_IGUAL
        if confirmar != nueva:
            err["confirmar"] = MSG_PASSWORDS_DISTINTAS

        if err:
            return render.cambiar_password(err)   # no se modifica el hash; los tres campos quedan vacíos

        modelo.actualizarPassword(id_usuario, seguridad.cifrar_password(nueva))
        # RF08.5: sesión nueva (token CSRF nuevo) conservando el tema elegido
        sesion.iniciar(id_usuario, sesion.tema())
        redirigir("/mi_cuenta", "Contraseña actualizada correctamente")
