"""RF07 - Corregir mis datos personales (ruta privada /editar_cuenta)."""
import logging

from mvc.controllers.comun import capturar, formulario, redirigir, render, texto, usuario
from mvc.controllers.registro import MSG_CORREO_REPETIDO, MSG_INSTRUMENTO
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import catalogos, instrumentos, sesion, validaciones

logger = logging.getLogger(__name__)


class EditarCuenta:

    @capturar("RF07")
    def GET(self):
        perfil = ModelUsuarios().buscarPerfil(usuario())
        if not perfil:
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")
        valores = {"nombre": perfil["nombre"], "correo": perfil["correo"],
                   "instrumento": instrumentos.perfil_de(perfil.get("instrumento")).nombre}
        return render.editar_cuenta(valores, {})

    @capturar("RF07")
    def POST(self):
        id_usuario = usuario()
        form = formulario()
        nombre = texto(form, "nombre")
        correo = texto(form, "correo").lower()
        instrumento = texto(form, "instrumento")
        valores = {"nombre": nombre, "correo": correo, "instrumento": instrumento}

        err: dict[str, str] = {}
        if mensaje := validaciones.error_nombre(nombre):
            err["nombre"] = mensaje
        if mensaje := validaciones.error_correo(correo):
            err["correo"] = mensaje
        if instrumento not in catalogos.INSTRUMENTOS:
            err["instrumento"] = MSG_INSTRUMENTO

        modelo = ModelUsuarios()
        # RF07.4: al buscar si el correo ya existe se ignora la fila del propio usuario
        if "correo" not in err and modelo.correoExiste(correo, excluir_id=id_usuario):
            err["correo"] = MSG_CORREO_REPETIDO
        if err:
            return render.editar_cuenta(valores, err)   # no se modifica la fila

        try:
            actualizado = modelo.actualizarDatos(id_usuario, nombre, correo, instrumento)
        except Exception as error:  # noqa: BLE001
            if "23505" in str(error) or "duplicate key" in str(error).lower():
                return render.editar_cuenta(valores, {"correo": MSG_CORREO_REPETIDO})
            raise
        if not actualizado:
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")
        redirigir("/mi_cuenta", "Datos actualizados correctamente")
