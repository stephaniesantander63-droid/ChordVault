"""RF36 - Crear una sección de la canción (ruta /crear_seccion/<id firmado de la canción>, solo POST).

Responde JSON: el visor guarda la sección sin recargar la página.
"""
from mvc.controllers.comun import (NoEncontradoJson, cancion_propia, capturar, formulario, json_error, json_ok, texto)
from mvc.controllers.secciones import datos_del_panel, secciones_de
from mvc.models.model_secciones import ModelSecciones
from mvc.services import partitura, validaciones

MSG_REVISA = "Revisa los datos de la sección"
MSG_GUARDADA = "Sección guardada"


class CrearSeccion:

    @capturar("RF36", como_json=True)
    def POST(self, token):
        cancion = cancion_propia(token, como_json=True)        # RNT02: la canción debe ser del usuario
        if cancion["estado_conversion"] != "lista":
            raise NoEncontradoJson()                           # sin partitura no hay compases a los que apuntar
        form = formulario()

        # «Que ambos existan en la partitura»: el total de compases sale del JSON de la canción
        total_compases = len(partitura.leer_documento(cancion.get("archivo_partitura"))["compases"])
        datos, errores = validaciones.validar_seccion(
            texto(form, "tipo"), form.get("compas_inicio"), form.get("compas_fin"), total_compases)
        if errores:                                            # RF36, alt. 1 a 6: no se inserta nada
            return json_error(MSG_REVISA, errores=errores)

        ModelSecciones().insertarSeccion(cancion["id_cancion"], datos["tipo"],
                                         datos["compas_inicio"], datos["compas_fin"])
        return json_ok(mensaje=MSG_GUARDADA, **datos_del_panel(secciones_de(cancion)))
