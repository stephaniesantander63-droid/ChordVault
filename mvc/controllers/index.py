"""RF10 - Mostrar la pantalla de inicio (rutas privadas /index y /)."""
import logging

from mvc.controllers.comun import capturar, redirigir, render, usuario
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_usuarios import ModelUsuarios
from mvc.services import errores, plantillas, sesion

logger = logging.getLogger(__name__)


class Raiz:
    """La dirección «/» solo redirige a /index (RF10.1)."""

    def GET(self):
        redirigir("/index")


def canciones_por_tono(id_usuario: int) -> dict[str, int]:
    """Canciones del usuario en cada tono, para la tabla de tonalidades del inicio.

    Es solo informativa: si la consulta falla, el inicio se muestra igual con la tabla vacía.
    """
    try:
        return ModelListaCanciones().contarPorTono(id_usuario)
    except Exception as error:  # noqa: BLE001
        logger.warning("RF10: no se pudieron contar las canciones por tono (%s)", errores.pista(error) or type(error).__name__)
        return {}


class Index:

    @capturar("RF10")
    def GET(self):
        perfil = ModelUsuarios().buscarPerfil(usuario())
        if not perfil:
            sesion.cerrar()
            redirigir("/login", "Tu cuenta ya no existe", "error")
        cuentas = canciones_por_tono(usuario())
        return render.index(perfil["nombre"], plantillas.tonalidades(cuentas), sum(cuentas.values()))
