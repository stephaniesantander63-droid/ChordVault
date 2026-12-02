"""RF23 - Filtrar canciones por tono (ruta /filtrar_tono?tono=...).

Un tono que no está en el catálogo se ignora y la lista se muestra sin este filtro.
"""
from mvc.controllers.comun import capturar, formulario
from mvc.controllers.repertorio import respuesta_lista


class FiltrarTono:

    @capturar("RF23", como_json=True)
    def GET(self):
        return respuesta_lista(formulario())
