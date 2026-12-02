"""RF12 - Subir una canción, RF13 - Validar el formato MP3 y RF14 - Validar el tamaño (ruta /subir_cancion)."""
import logging
from typing import Any

import web

import config
from mvc.controllers.comun import capturar, formulario, render, texto, usuario
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import archivos, conversion, formato, validaciones

logger = logging.getLogger(__name__)

MSG_VOLVER_A_SELECCIONAR = "Vuelve a seleccionar el archivo"


def formulario_con_errores(errores: dict[str, str], valores: dict[str, str] | None = None) -> str:
    """Pantalla «Subir canción». Con errores, conserva lo que escribió el usuario y le pide volver a
    elegir el archivo, porque el navegador no puede conservarlo (RF12, flujo alternativo 5).

    El procesador de peticiones también la usa cuando la solicitud completa excede MAX_CONTENT_LENGTH
    (RF14, flujo alternativo 2).
    """
    return str(render.subir_cancion(valores or {}, errores, bool(errores)))


def _leer_archivo(parte: Any) -> tuple[str | None, bytes]:
    """(nombre original, contenido) del archivo recibido; (None, b"") si no se seleccionó ninguno.

    El nombre solo sirve para revisar la extensión: nunca se usa como ruta (RNT05).
    Se lee como máximo MAX_BYTES + 1 para poder saber si lo excede sin cargar archivos enormes.
    """
    if isinstance(parte, list):                       # el campo llegó repetido: se usa el primero
        parte = parte[0] if parte else None
    nombre = getattr(parte, "filename", None)
    archivo = getattr(parte, "file", None)
    if not nombre or archivo is None:
        return None, b""
    archivo.seek(0)
    contenido = archivo.read(config.MAX_BYTES + 1)
    archivo.close()
    return str(nombre), contenido


def error_de_archivo(nombre: str, contenido: bytes) -> str:
    """RF13 y RF14: regresa el mensaje bajo el campo, o '' si el archivo es válido.

    Orden: extensión, vacío, tamaño y, al final, los primeros bytes del contenido.
    """
    if not nombre.lower().endswith(".mp3"):
        return archivos.MSG_FORMATO
    if len(contenido) == 0:
        return archivos.MSG_VACIO
    if mensaje := archivos.validar_tamano(len(contenido)):
        return mensaje
    return archivos.validar_formato_mp3(nombre, contenido)


class SubirCancion:

    @capturar("RF12")
    def GET(self):
        usuario()
        return formulario_con_errores({})

    @capturar("RF12")
    def POST(self):
        id_usuario = usuario()
        form = formulario()
        titulo = texto(form, "titulo")
        artista = texto(form, "artista")
        genero = texto(form, "genero")
        tono = texto(form, "tono")
        valores = {"titulo": titulo, "artista": artista, "genero": genero, "tono": tono}

        err = validaciones.validar_cancion(titulo, artista, genero, tono)

        nombre_archivo, contenido = _leer_archivo(form.get("archivo"))
        if nombre_archivo is None:
            err["archivo"] = archivos.MSG_SIN_ARCHIVO                       # RF12 alt. 2
        elif mensaje := error_de_archivo(nombre_archivo, contenido):
            err["archivo"] = mensaje                                         # RF13 y RF14

        if err:                                                              # no se guarda nada ni se inserta ninguna fila
            return formulario_con_errores(err, valores)

        ruta = archivos.guardar_audio(id_usuario, contenido)                 # RF12.5: almacen/audio/{id}/{ts}_{uuid}.mp3
        try:
            # INSERT INTO lista_canciones(...) VALUES(..., 'pendiente', fecha_subida);
            cancion = ModelListaCanciones().insertarCancion(id_usuario, titulo, artista, genero, tono, ruta,
                                                            formato.ahora_iso())
        except Exception:
            archivos.borrar_archivo(ruta)                                    # RF12 alt. 4: no queda el MP3 huérfano
            raise                                                            # @capturar lo registra con E201

        conversion.iniciar(cancion["id_cancion"])                            # RF15: segundo plano
        raise web.seeother(f"/estado_conversion/{cancion['token']}")         # RF12.6
