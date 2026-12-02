"""Ruta protegida /audio/<id firmado>: entrega el MP3 original (audio/mpeg) con soporte de rangos (RF28 a RF33).

Con «Range: bytes=...» responde 206: así el navegador puede adelantar, retroceder y mover la barra de progreso.
"""
from mvc.controllers.comun import cancion_propia, capturar, entregar_archivo, ruta_de_archivo


class ArchivoAudio:

    @capturar("RF28")
    def GET(self, token):
        cancion = cancion_propia(token)                        # RNT02
        return entregar_archivo(ruta_de_archivo(cancion, "archivo_mp3"), "audio/mpeg", con_rangos=True)
