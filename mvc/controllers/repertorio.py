"""RF19 - Consultar la lista de canciones (ruta /repertorio).

Este archivo también tiene lo que comparten RF20 a RF23 (búsqueda y tres filtros): los cuatro se pueden
usar a la vez, así que cada petición trae los cuatro valores y la lista muestra las canciones que cumplen
todas las condiciones activas.
"""
import logging
from typing import Any

import web

from mvc.controllers.comun import capturar, formulario, json_ok, parcial, render, texto, usuario
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import catalogos, ejemplos, plantillas

logger = logging.getLogger(__name__)

MAX_BUSQUEDA = 100


def leer_filtros(form: web.Storage) -> dict[str, str]:
    """Texto de búsqueda y filtros de una petición, ya limpios.

    - La búsqueda se recorta a 100 caracteres y un texto de solo espacios cuenta como vacío (RF20).
    - Un género o un tono que no está en el catálogo se ignora (RF22 y RF23, flujo alternativo 2).
    """
    genero = texto(form, "genero")
    tono = texto(form, "tono")
    return {
        "q": texto(form, "q")[:MAX_BUSQUEDA].strip(),
        "artista": texto(form, "artista"),
        "genero": genero if genero in catalogos.GENEROS else "",
        "tono": tono if tono in catalogos.TONOS else "",
    }


def contador(total: int) -> str:
    """«12 canciones» o «1 canción» (RF19.2)."""
    return plantillas.plural(total, "canción", "canciones")


def respuesta_lista(form: web.Storage) -> str:
    """JSON que usan RF20 a RF23: la lista (HTML) y el contador, para actualizarlos sin recargar."""
    id_usuario = usuario()
    filtros = leer_filtros(form)
    modelo = ModelListaCanciones()
    canciones = modelo.filtrarCanciones(id_usuario, filtros["q"], filtros["artista"], filtros["genero"],
                                        filtros["tono"])
    tiene_canciones = bool(canciones) or bool(modelo.obtenerArtistas(id_usuario))
    return json_ok(
        total=len(canciones),
        contador=contador(len(canciones)),
        html=str(parcial.lista_canciones(canciones, tiene_canciones, filtros["q"])),
    )


def _ejemplos_faltantes(id_usuario: int) -> int:
    """Cuántos ejemplos no tiene la cuenta (si es mayor que cero se ofrece el botón «Cargar canciones de ejemplo»).
    Es un detalle secundario: si falla, el repertorio se muestra igual, sin el botón."""
    try:
        return ejemplos.faltantes(id_usuario)
    except Exception as error:  # noqa: BLE001
        logger.error("No se pudo contar los ejemplos que faltan: %s: %s", type(error).__name__, error)
        return 0


class Repertorio:

    @capturar("RF19")
    def GET(self):
        id_usuario = usuario()
        filtros = leer_filtros(formulario())            # sin JavaScript, el formulario manda estos valores por GET
        modelo = ModelListaCanciones()
        artistas = modelo.obtenerArtistas(id_usuario)   # RF21.1: sin repetir y en orden alfabético
        canciones = modelo.filtrarCanciones(id_usuario, filtros["q"], filtros["artista"], filtros["genero"],
                                            filtros["tono"])
        return render.repertorio(canciones, bool(artistas), artistas, filtros, contador(len(canciones)),
                                 _ejemplos_faltantes(id_usuario))
