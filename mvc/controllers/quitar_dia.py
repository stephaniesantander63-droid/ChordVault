"""RF49 - Quitar una rutina de un día (ruta /quitar_dia/<id firmado de la asignación>).

Solo POST. No pide confirmación porque no borra datos de práctica (RF49.2).
"""
from mvc.controllers.comun import capturar, id_firmado, json_ok, no_encontrado_json, usuario
from mvc.controllers.ver_rutina import datos_de_dias
from mvc.models.model_rutina_dias import ModelRutinaDias


class QuitarDia:

    @capturar("RF49", como_json=True)
    def POST(self, token):
        id_asignacion = id_firmado(token, como_json=True)
        # DELETE FROM rutina_dias WHERE id_rutina_dia = ?  (solo si la rutina es del usuario: JOIN con rutinas);
        borrada = ModelRutinaDias().borrarDia(id_asignacion, usuario())
        if borrada is None:
            return no_encontrado_json()                 # no existe o es de otro usuario: no se modifica nada
        return json_ok(mensaje="Día quitado", **datos_de_dias(borrada["id_rutina"]))
