"""RF22 - Filtrar canciones por género (ruta /filtrar_genero?genero=...).

Un género que no está en el catálogo se ignora y la lista se muestra sin este filtro.
"""
from mvc.controllers.comun import capturar, formulario
from mvc.controllers.repertorio import respuesta_lista


class FiltrarGenero:

    @capturar("RF22", como_json=True)
    def GET(self):
        return respuesta_lista(formulario())
