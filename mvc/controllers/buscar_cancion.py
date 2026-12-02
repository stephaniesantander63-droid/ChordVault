"""RF20 - Buscar canciones por título o artista (ruta /buscar_cancion?q=...).

La petición también trae `artista`, `genero` y `tono` para que la búsqueda respete los filtros activos.
"""
from mvc.controllers.comun import capturar, formulario
from mvc.controllers.repertorio import respuesta_lista


class BuscarCancion:

    @capturar("RF20", como_json=True)
    def GET(self):
        return respuesta_lista(formulario())
