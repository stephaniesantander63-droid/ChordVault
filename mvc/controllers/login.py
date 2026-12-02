"""RF04 - Iniciar sesión (ruta pública /login)."""
import logging

from mvc.controllers.comun import capturar, formulario, redirigir, render, texto
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import seguridad, sesion

logger = logging.getLogger(__name__)

# RNT03.5: el mismo mensaje para "correo inexistente" y "contraseña incorrecta"
MSG_CREDENCIALES = "Correo o contraseña incorrectos"


class Login:

    @capturar("RF04")
    def GET(self):
        return render.login("", {}, "")

    @capturar("RF04")
    def POST(self):
        form = formulario()
        correo = texto(form, "correo").lower()
        password = form.get("password") or ""

        err: dict[str, str] = {}
        if not correo:
            err["correo"] = "Escribe tu correo"
        if not password:
            err["password"] = "Escribe tu contraseña"
        if err:
            return render.login(correo, err, "")

        # SELECT id_usuario, password_hash, tema FROM usuarios WHERE correo = ?;
        usuario = ModelUsuarios().buscarPorCorreo(correo)
        hash_guardado = usuario["password_hash"] if usuario else None
        if not seguridad.verificar_password(hash_guardado, password) or not usuario:
            # El campo de contraseña queda vacío y el de correo conserva lo escrito (RF04.2)
            return render.login(correo, {}, MSG_CREDENCIALES)

        # RF04.4: sesión nueva con el id_usuario, vencimiento de 8 horas y token CSRF nuevo
        sesion.iniciar(usuario["id_usuario"], usuario.get("tema") or "claro")
        redirigir("/index")
