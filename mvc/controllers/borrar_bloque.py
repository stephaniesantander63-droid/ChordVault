"""RF47 - Eliminar un bloque de estudio (ruta /borrar_bloque/<id firmado del bloque>).

Solo POST: lo envía rutina.js después de que el usuario confirma en el diálogo (RNT10).
"""
from mvc.controllers.comun import capturar, id_firmado, json_ok, no_encontrado_json, usuario
from mvc.controllers.ver_rutina import datos_de_bloques
from mvc.models.model_bloques_rutina import ModelBloquesRutina


class BorrarBloque:

    @capturar("RF47", como_json=True)
    def POST(self, token):
        id_bloque = id_firmado(token, como_json=True)
        # DELETE FROM bloques_rutina WHERE id_bloque = ?  (solo si la rutina del bloque es del usuario: JOIN con
        # rutinas), y después UPDATE bloques_rutina SET orden = ? para dejar el orden de 1 en adelante.
        borrado = ModelBloquesRutina().borrarBloque(id_bloque, usuario())
        if borrado is None:
            return no_encontrado_json()                 # no existe o es de otro usuario: no se elimina nada
        return json_ok(mensaje="Bloque eliminado", **datos_de_bloques(borrado["id_rutina"]))
