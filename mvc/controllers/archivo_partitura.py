"""Ruta protegida /partitura/<id firmado>: entrega el JSON de la partitura (application/json). Lo pide visor.js (RF27.3)."""
from mvc.controllers.comun import cancion_propia, capturar, entregar_archivo, ruta_de_archivo


class ArchivoPartitura:

    @capturar("RF27", como_json=True)
    def GET(self, token):
        cancion = cancion_propia(token, como_json=True)        # RNT02
        return entregar_archivo(ruta_de_archivo(cancion, "archivo_partitura", como_json=True),
                                "application/json; charset=utf-8")
