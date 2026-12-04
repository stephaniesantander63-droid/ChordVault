"""RF02 - Registrar un usuario y RF03 - Aceptar el aviso de privacidad (ruta pública /registro)."""
import logging

import config
from mvc.controllers.comun import capturar, formulario, redirigir, render, texto
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import catalogos, ejemplos, errores, formato, plantillas, seguridad, validaciones

logger = logging.getLogger(__name__)

MSG_CORREO_REPETIDO = "Este correo ya está registrado"
MSG_PASSWORDS_DISTINTAS = "Las contraseñas no coinciden"
MSG_ACEPTAR_AVISO = "Debes aceptar el Aviso de Privacidad para crear tu cuenta"
MSG_INSTRUMENTO = "Elige el instrumento que vas a transcribir"


def _pantalla(valores: dict, errores_campo: dict):
    return render.registro(valores, errores_campo)


def _cargar_ejemplos(id_usuario: int) -> None:
    """La cuenta nueva empieza con el repertorio de ejemplo. Si algo falla solo se registra en el log (E102):
    crear la cuenta no depende de esto y el botón «Cargar canciones de ejemplo» permite reintentarlo."""
    try:
        ejemplos.sembrar(id_usuario)
    except Exception as error:  # noqa: BLE001
        errores.registrar(logger, errores.codigo_rf("RF02"), error, id_usuario)


class Registro:

    @capturar("RF02")
    def GET(self):
        # RF01: si el aviso no se puede mostrar, tampoco se muestra el formulario
        if not plantillas.aviso_disponible():
            raise RuntimeError("No se encontró el texto del aviso de privacidad")
        return _pantalla({}, {})

    @capturar("RF02")
    def POST(self):
        form = formulario()
        nombre = texto(form, "nombre")
        correo = texto(form, "correo").lower()          # RF02 paso 4: el correo se guarda en minúsculas
        instrumento = texto(form, "instrumento")
        password = form.get("password") or ""             # las contraseñas NO se recortan
        confirmar = form.get("confirmar") or ""
        # RF03.2: si el campo de la casilla no llega, se trata como casilla sin marcar
        acepta = form.get("aviso") == "1"

        valores = {"nombre": nombre, "correo": correo, "instrumento": instrumento, "aviso": acepta}
        err: dict[str, str] = {}

        if mensaje := validaciones.error_nombre(nombre):
            err["nombre"] = mensaje
        if mensaje := validaciones.error_correo(correo):
            err["correo"] = mensaje
        if instrumento not in catalogos.INSTRUMENTOS:
            err["instrumento"] = MSG_INSTRUMENTO
        if mensaje := validaciones.error_password(password):
            err["password"] = mensaje
        if confirmar != password:
            err["confirmar"] = MSG_PASSWORDS_DISTINTAS
        if not acepta:
            err["aviso"] = MSG_ACEPTAR_AVISO

        modelo = ModelUsuarios()
        # SELECT id_usuario FROM usuarios WHERE correo = ?;
        if "correo" not in err and modelo.correoExiste(correo):
            err["correo"] = MSG_CORREO_REPETIDO

        if err:
            return _pantalla(valores, err)   # no se inserta ninguna fila (RF02.6)

        ahora = formato.ahora_iso()
        try:
            nuevo = modelo.insertarUsuario(nombre, correo, seguridad.cifrar_password(password),
                                           config.AVISO_VERSION, ahora, ahora, instrumento)
        except Exception as error:  # noqa: BLE001
            # Dos registros simultáneos con el mismo correo: la restricción UNIQUE de la base responde
            if "23505" in str(error) or "duplicate key" in str(error).lower():
                return _pantalla(valores, {"correo": MSG_CORREO_REPETIDO})
            raise

        if config.CARGAR_EJEMPLOS and nuevo:
            _cargar_ejemplos(nuevo["id_usuario"])
        redirigir("/login", "Cuenta creada correctamente. Ahora puedes iniciar sesión")
