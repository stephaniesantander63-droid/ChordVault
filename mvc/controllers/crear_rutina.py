"""RF41 - Crear una rutina (ruta /crear_rutina)."""
from postgrest.exceptions import APIError

from mvc.controllers.comun import capturar, es_duplicado, formulario, redirigir, render, texto, usuario
from mvc.models.model_rutinas import ModelRutinas
from mvc.services import formato, practica


class CrearRutina:

    @capturar("RF41")
    def GET(self):
        return render.crear_rutina({"nombre": "", "descripcion": ""}, {})

    @capturar("RF41")
    def POST(self):
        id_usuario = usuario()
        form = formulario()
        valores = {"nombre": texto(form, "nombre"), "descripcion": texto(form, "descripcion")}
        errores = practica.errores_de_rutina(id_usuario, valores["nombre"], valores["descripcion"])
        if errores:
            return render.crear_rutina(valores, errores)       # no se inserta nada y se conserva lo escrito

        # INSERT INTO rutinas(id_usuario, nombre, descripcion, fecha_creacion) VALUES(?,?,?,?);
        try:
            rutina = ModelRutinas().insertarRutina(id_usuario, valores["nombre"], valores["descripcion"],
                                                   formato.ahora_iso())
        except APIError as error:
            if not es_duplicado(error):
                raise
            return render.crear_rutina(valores, {"nombre": practica.MSG_NOMBRE_REPETIDO})
        redirigir(f"/ver_rutina/{rutina['token']}", "Rutina creada. Ahora agrega sus bloques de estudio")
