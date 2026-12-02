"""Adjuntar un MP3 a una canción «sin audio» (ruta /adjuntar_audio/<id firmado>).

Las fichas del repertorio de ejemplo (y cualquier canción que quede sin audio) no tienen archivo. Aquí el usuario
sube el suyo; las reglas son las mismas de «Subir canción» (RF13 y RF14) y la conversión a MIDI y partitura sigue
el camino normal (RF15 a RF18).
"""
import logging

import web

from mvc.controllers.comun import cancion_propia, capturar, formulario, redirigir, render, usuario
from mvc.controllers.subir_cancion import _leer_archivo, error_de_archivo
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, conversion

logger = logging.getLogger(__name__)

MSG_YA_TIENE_AUDIO = "Esta canción ya tiene audio"


def _pantalla(cancion: dict, errores_campo: dict[str, str]) -> str:
    return str(render.adjuntar_audio(cancion, errores_campo, bool(errores_campo)))


class AdjuntarAudio:

    @capturar("RF12")
    def GET(self, token):
        cancion = cancion_propia(token)                           # 404 si no existe o es de otro usuario (RNT02)
        if cancion["estado_conversion"] != "sin_audio":
            redirigir(f"/ver_cancion/{cancion['token']}")
        return _pantalla(cancion, {})

    @capturar("RF12")
    def POST(self, token):
        id_usuario = usuario()
        cancion = cancion_propia(token)
        if cancion["estado_conversion"] != "sin_audio":
            redirigir(f"/ver_cancion/{cancion['token']}", MSG_YA_TIENE_AUDIO, "info")

        nombre_archivo, contenido = _leer_archivo(formulario().get("archivo"))
        if nombre_archivo is None:
            return _pantalla(cancion, {"archivo": archivos.MSG_SIN_ARCHIVO})
        if mensaje := error_de_archivo(nombre_archivo, contenido):
            return _pantalla(cancion, {"archivo": mensaje})        # RF13 y RF14: no se guarda nada

        ruta = archivos.guardar_audio(id_usuario, contenido)
        try:
            actualizada = ModelListaCanciones().adjuntarAudio(cancion["id_cancion"], id_usuario, ruta)
        except Exception:
            archivos.borrar_archivo(ruta)                          # no queda el MP3 huérfano
            raise
        if actualizada is None:                                    # otro envío se adelantó
            archivos.borrar_archivo(ruta)
            redirigir(f"/ver_cancion/{cancion['token']}", MSG_YA_TIENE_AUDIO, "info")

        conversion.iniciar(cancion["id_cancion"])                  # RF15: segundo plano
        raise web.seeother(f"/estado_conversion/{cancion['token']}")
