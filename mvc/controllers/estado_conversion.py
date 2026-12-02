"""RF17 - Informar el avance de la conversión y RF18 - Avisar cuando la conversión falla.

    /estado_conversion/<id firmado>        pantalla con la barra de avance
    /estado_conversion_json/<id firmado>   estado actual (el JavaScript lo consulta cada 2 segundos)
"""
import logging
from typing import Any

from mvc.controllers.comun import (capturar, id_firmado, json_ok, no_encontrado, no_encontrado_json, redirigir,
                                   render, usuario)
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import catalogos, conversion, errores

logger = logging.getLogger(__name__)

TITULO_ERROR = "No se pudo procesar la canción"        # RF18.2


def avance(estado: str) -> tuple[str, int]:
    """Etapa y porcentaje de cada estado (RF17.3). El estado `error` no usa la barra."""
    if estado == "error":
        return TITULO_ERROR, 0
    if estado == "sin_audio":
        return "Sin audio", 0
    return catalogos.AVANCE_CONVERSION.get(estado, ("En cola...", 10))


def _cancion_del_usuario(token: str) -> dict[str, Any] | None:
    return ModelListaCanciones().buscarCancion(id_firmado(token), usuario())


def _limpiar_si_fallo(cancion: dict[str, Any]) -> None:
    """RF18.4: si la canción está en `error`, no deben quedar el MIDI ni el JSON incompletos.

    Casi siempre ya se borraron al marcar el error; esto lo vuelve a comprobar (es inofensivo repetirlo)
    y, si todavía hay rutas guardadas, las borra y las deja en blanco. Si un archivo no se puede borrar,
    borrar_archivo lo registra en el log y aquí se muestra el aviso de todos modos (RF18, alt. 1).
    """
    if cancion["estado_conversion"] != "error":
        return
    if cancion.get("archivo_midi") or cancion.get("archivo_partitura"):
        try:
            conversion.limpiar_incompletos(cancion["id_usuario"], cancion["id_cancion"])
            ModelListaCanciones().actualizarEstado(cancion["id_cancion"], "error", cancion.get("mensaje_error"),
                                                   archivo_midi=None, archivo_partitura=None)
        except Exception as error:  # noqa: BLE001 - RF18, alt. 1: se registra (E207) y el aviso se muestra igual
            errores.registrar(logger, errores.codigo_rf("RF18"), error, cancion["id_usuario"])


class EstadoConversion:

    @capturar("RF17")
    def GET(self, token):
        cancion = _cancion_del_usuario(token)
        if cancion is None:
            no_encontrado()                                  # RF17 alt. 2: no existe o es de otro usuario
        if cancion["estado_conversion"] == "sin_audio":
            redirigir(f"/ver_cancion/{cancion['token']}")    # no hay conversión en marcha
        _limpiar_si_fallo(cancion)
        etapa, porcentaje = avance(cancion["estado_conversion"])
        return render.estado_conversion(cancion, etapa, porcentaje)


class EstadoConversionJson:

    @capturar("RF17", como_json=True)
    def GET(self, token):
        cancion = _cancion_del_usuario(token)
        if cancion is None:
            return no_encontrado_json()
        _limpiar_si_fallo(cancion)
        estado = cancion["estado_conversion"]
        etapa, porcentaje = avance(estado)
        return json_ok(
            estado=estado,
            etapa=etapa,
            porcentaje=porcentaje,
            mensaje_error=cancion.get("mensaje_error") if estado == "error" else None,
        )
