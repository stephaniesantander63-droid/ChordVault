"""RF26 - Eliminar una canción (ruta /borrar_cancion/<id firmado>): confirmación (GET) y borrado (POST)."""
import logging

from mvc.controllers.comun import (cancion_propia, capturar, id_firmado, no_encontrado, redirigir, render, usuario)
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos

logger = logging.getLogger(__name__)


def borrar_archivos_de(fila: dict) -> bool:
    """RF26.5: borra el MP3, el MIDI y el JSON de la canción. Además de las rutas que guardó la fila se
    borran las rutas estándar de esa canción, por si la conversión alcanzó a escribir un archivo que la
    fila todavía no registraba. Si alguno no se puede borrar, borrar_archivo lo registra en el log
    (RNT07) y el usuario no ve el error (RF26, flujo alternativo 2)."""
    rutas = {
        fila.get("archivo_mp3"),
        fila.get("archivo_midi"),
        fila.get("archivo_partitura"),
        archivos.ruta_relativa_midi(fila["id_usuario"], fila["id_cancion"]),
        archivos.ruta_relativa_partitura(fila["id_usuario"], fila["id_cancion"]),
    }
    todo_bien = True
    for ruta in sorted(r for r in rutas if r):
        todo_bien = archivos.borrar_archivo(ruta) and todo_bien
    return todo_bien


class BorrarCancion:

    @capturar("RF26")
    def GET(self, token):
        cancion = cancion_propia(token)                 # RNT10: pantalla de confirmación
        return render.borrar_cancion(cancion)

    @capturar("RF26")
    def POST(self, token):
        id_usuario = usuario()
        id_cancion = id_firmado(token)
        # DELETE FROM lista_canciones WHERE id_cancion = ? AND id_usuario = ?;
        # Una sola sentencia: ON DELETE CASCADE elimina las secciones dentro de la misma transacción de Postgres.
        borrada = ModelListaCanciones().borrarCancion(id_cancion, id_usuario)
        if borrada is None:
            no_encontrado()                             # no existe o es de otro usuario: no se borra nada
        borrar_archivos_de(borrada)                     # solo después de que la fila ya se eliminó
        redirigir("/repertorio", "Canción eliminada correctamente")
