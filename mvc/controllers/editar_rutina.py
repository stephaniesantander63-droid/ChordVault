"""RF44 - Editar una rutina (ruta /editar_rutina/<id firmado>)."""
from postgrest.exceptions import APIError

from mvc.controllers.comun import (capturar, es_duplicado, formulario, no_encontrado, redirigir, render,
                                   rutina_propia, texto, usuario)
from mvc.models.model_rutinas import ModelRutinas
from mvc.services import practica


class EditarRutina:

    @capturar("RF44")
    def GET(self, token):
        rutina = rutina_propia(token)
        valores = {"nombre": rutina["nombre"], "descripcion": rutina.get("descripcion") or ""}
        return render.editar_rutina(rutina, valores, {})

    @capturar("RF44")
    def POST(self, token):
        rutina = rutina_propia(token)
        id_usuario = usuario()
        form = formulario()
        valores = {"nombre": texto(form, "nombre"), "descripcion": texto(form, "descripcion")}
        # Al revisar si el nombre está repetido se ignora la propia rutina (RF44.4)
        errores = practica.errores_de_rutina(id_usuario, valores["nombre"], valores["descripcion"],
                                             excluir_id=rutina["id_rutina"])
        if errores:
            return render.editar_rutina(rutina, valores, errores)      # la fila no se modifica

        # UPDATE rutinas SET nombre=?, descripcion=? WHERE id_rutina=? AND id_usuario=?;
        # Las sesiones ya registradas conservan su nombre_rutina: no se tocan (RF44, alt. 2).
        try:
            actualizada = ModelRutinas().actualizarRutina(rutina["id_rutina"], id_usuario, valores["nombre"],
                                                          valores["descripcion"])
        except APIError as error:
            if not es_duplicado(error):
                raise
            return render.editar_rutina(rutina, valores, {"nombre": practica.MSG_NOMBRE_REPETIDO})
        if actualizada is None:
            no_encontrado()
        redirigir(f"/ver_rutina/{rutina['token']}", "Rutina actualizada correctamente")
