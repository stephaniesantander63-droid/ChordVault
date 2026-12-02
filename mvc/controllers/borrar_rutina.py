"""RF45 - Eliminar una rutina (ruta /borrar_rutina/<id firmado>): confirmación (GET) y borrado (POST)."""
from mvc.controllers.comun import capturar, no_encontrado, redirigir, render, rutina_propia, usuario
from mvc.models.model_rutinas import ModelRutinas
from mvc.models.model_sesiones_practica import ModelSesionesPractica


class BorrarRutina:

    @capturar("RF45")
    def GET(self, token):
        rutina = rutina_propia(token)                   # RNT10: pantalla de confirmación
        return render.borrar_rutina(rutina)

    @capturar("RF45")
    def POST(self, token):
        rutina = rutina_propia(token)                   # no existe o es ajena: «No encontrado» y no se borra nada
        id_usuario = usuario()
        # Primero las sesiones `preparada` (solo guardan una meta) y después la rutina. Si algo fallara entre
        # los dos pasos solo se perdería esa meta; al revés quedarían sesiones preparadas sin rutina.
        # DELETE FROM sesiones_practica WHERE id_rutina=? AND id_usuario=? AND estado='preparada';
        ModelSesionesPractica().borrarPreparadasDeRutina(rutina["id_rutina"], id_usuario)
        # DELETE FROM rutinas WHERE id_rutina = ? AND id_usuario = ?;
        # En una sola sentencia: ON DELETE CASCADE elimina sus bloques y sus días, y ON DELETE SET NULL deja
        # en NULL el id_rutina de sus sesiones en_curso y finalizada (el historial se conserva).
        borrada = ModelRutinas().borrarRutina(rutina["id_rutina"], id_usuario)
        if borrada is None:
            no_encontrado()
        redirigir("/rutinas", "Rutina eliminada correctamente")
