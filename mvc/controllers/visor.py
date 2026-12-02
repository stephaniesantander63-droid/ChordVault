"""RF27 - Mostrar la partitura (ruta /visor/<id firmado>).

El servidor comprueba que la canción sea del usuario, que esté lista y que su JSON se pueda leer; la partitura
la dibuja visor.js con VexFlow a partir de /partitura/<id firmado>.
"""
import logging

from mvc.controllers.comun import cancion_propia, capturar, redirigir, render
from mvc.controllers.secciones import secciones_de
from mvc.services import errores, partitura

logger = logging.getLogger(__name__)


class Visor:

    @capturar("RF27")
    def GET(self, token):
        cancion = cancion_propia(token)                        # RF27, alt. 3: no existe o es de otro usuario
        if cancion["estado_conversion"] == "sin_audio":
            # Es una ficha del repertorio de ejemplo: sin MP3 no hay partitura que mostrar
            redirigir(f"/adjuntar_audio/{cancion['token']}",
                      "Esta canción todavía no tiene audio. Adjunta tu MP3 para generar la partitura", "info")
        if cancion["estado_conversion"] != "lista":
            # RF27, alt. 1: en proceso -> avance (RF17); con error -> ahí mismo se muestra el aviso de RF18
            redirigir(f"/estado_conversion/{cancion['token']}")
        try:
            documento = partitura.leer_documento(cancion.get("archivo_partitura"))
        except partitura.ErrorPartitura as error:              # RF27, alt. 2
            errores.registrar(logger, errores.codigo_rf("RF27"), error, cancion["id_usuario"])
            return render.visor(cancion, [], 0, False)
        return render.visor(cancion, secciones_de(cancion), len(documento["compases"]), True)
