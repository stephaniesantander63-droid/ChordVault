"""RF46 - Agregar un bloque de estudio a una rutina (ruta /agregar_bloque/<id firmado de la rutina>).

Solo POST: lo envía rutina.js sin recargar la página y responde JSON con la lista ya actualizada.
"""
from mvc.controllers.comun import capturar, formulario, json_error, json_ok, rutina_propia, texto
from mvc.controllers.ver_rutina import datos_de_bloques
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.services import practica


class AgregarBloque:

    @capturar("RF46", como_json=True)
    def POST(self, token):
        rutina = rutina_propia(token, como_json=True)
        form = formulario()
        nombre = texto(form, "nombre")
        modelo = ModelBloquesRutina()
        actuales = len(modelo.obtenerBloques(rutina["id_rutina"]))
        duracion, errores = practica.errores_de_bloque(nombre, texto(form, "duracion"), actuales)
        if errores:
            # No se inserta ninguna fila; el formulario sigue abierto con lo escrito (RF46, alt. 4)
            return json_error("Revisa los datos del bloque", errores=errores)

        # INSERT INTO bloques_rutina(id_rutina, nombre, duracion_minutos, orden, completado)
        #  VALUES(?, ?, ?, (SELECT COALESCE(MAX(orden), 0) + 1 FROM bloques_rutina WHERE id_rutina = ?), 0);
        modelo.insertarBloque(rutina["id_rutina"], nombre, duracion)
        return json_ok(mensaje="Bloque agregado", **datos_de_bloques(rutina["id_rutina"]))
