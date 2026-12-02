"""RF24 - Consultar los datos de una canción (ruta /ver_cancion/<id firmado>)."""
from mvc.controllers.comun import cancion_propia, capturar, render


class VerCancion:

    @capturar("RF24")
    def GET(self, token):
        cancion = cancion_propia(token)        # 404 si no existe o es de otro usuario (RNT02)
        return render.ver_cancion(cancion)
