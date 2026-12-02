"""Ruta protegida /midi/<id firmado>: entrega el MIDI de la canción (audio/midi)."""
from mvc.controllers.comun import cancion_propia, capturar, entregar_archivo, ruta_de_archivo


class ArchivoMidi:

    @capturar("RF27")
    def GET(self, token):
        cancion = cancion_propia(token)                        # RNT02
        return entregar_archivo(ruta_de_archivo(cancion, "archivo_midi"), "audio/midi", descarga="cancion.mid")
