"""RF21 - Filtrar canciones por artista (ruta /filtrar_artista?artista=...).

La petición también trae `q`, `genero` y `tono` para que el filtro respete la búsqueda y los demás filtros.
"""
from mvc.controllers.comun import capturar, formulario
from mvc.controllers.repertorio import respuesta_lista


class FiltrarArtista:

    @capturar("RF21", como_json=True)
    def GET(self):
        return respuesta_lista(formulario())
