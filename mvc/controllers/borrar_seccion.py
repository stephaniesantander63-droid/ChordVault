"""RF38 - Eliminar una sección (ruta /borrar_seccion/<id firmado de la sección>, solo POST).

El visor muestra antes el diálogo de confirmación (RNT10) y solo entonces envía este POST.
"""
from mvc.controllers.comun import capturar, id_firmado, json_ok, no_encontrado_json, usuario
from mvc.controllers.secciones import datos_del_panel, secciones_de
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.models.model_secciones import ModelSecciones

MSG_ELIMINADA = "Sección eliminada"


class BorrarSeccion:

    @capturar("RF38", como_json=True)
    def POST(self, token):
        id_usuario = usuario()
        id_seccion = id_firmado(token, como_json=True)
        # DELETE de la sección solo si su canción es del usuario (JOIN con lista_canciones, RNT02)
        borrada = ModelSecciones().borrarSeccion(id_seccion, id_usuario)
        if borrada is None:
            return no_encontrado_json()                        # RF38, alt. 1: el visor actualiza el panel
        cancion = ModelListaCanciones().buscarCancion(borrada["id_cancion"], id_usuario)
        return json_ok(mensaje=MSG_ELIMINADA, **datos_del_panel(secciones_de(cancion) if cancion else []))
