"""RF37 - Consultar las secciones de la canción (ruta /secciones/<id firmado>).

Además de la ruta, este archivo tiene lo que comparten las tres acciones de secciones: crear (RF36),
consultar (RF37) y eliminar (RF38) regresan el panel completo ya ordenado, para que el visor lo actualice
sin recargar la página.
"""
from typing import Any

from mvc.controllers.comun import cancion_propia, capturar, json_ok, parcial
from mvc.models.model_secciones import ModelSecciones
from mvc.services import catalogos


def secciones_de(cancion: dict[str, Any]) -> list[dict[str, Any]]:
    """Secciones de la canción por compás de inicio y, si coinciden, por compás de fin (RF37.2).

    Cada una trae la etiqueta lista para mostrar («Coro») y su token firmado para la URL de eliminar.
    """
    filas = ModelSecciones().obtenerSecciones(cancion["id_cancion"])
    return [
        {
            "token": fila["token"],
            "tipo": fila["tipo"],
            "etiqueta": catalogos.TIPOS_SECCION.get(fila["tipo"], fila["tipo"]),
            "compas_inicio": fila["compas_inicio"],
            "compas_fin": fila["compas_fin"],
        }
        for fila in filas
    ]


def datos_del_panel(secciones: list[dict[str, Any]]) -> dict[str, Any]:
    """Lo que necesita el JavaScript: la lista (para escribir los tipos sobre la partitura) y el HTML del panel."""
    return {"secciones": secciones, "html": str(parcial.secciones(secciones))}


class Secciones:

    @capturar("RF37", como_json=True)
    def GET(self, token):
        cancion = cancion_propia(token, como_json=True)        # RNT02: solo las canciones del usuario
        return json_ok(**datos_del_panel(secciones_de(cancion)))
