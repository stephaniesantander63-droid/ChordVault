"""Modelo de la tabla `lista_canciones` (Módulos 2 y 3: RF12 a RF26).

Toda consulta del usuario incluye la condición de propietario `id_usuario` (RNT02).
Los métodos marcados "uso interno" los usa solo la conversión en segundo plano (RF15 a RF18).
"""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase

logger = logging.getLogger(__name__)

ESTADOS_EN_PROCESO = ("pendiente", "convirtiendo_midi", "generando_partitura")


class ModelListaCanciones(ModeloBase):

    def insertarCancion(self, id_usuario: int, titulo: str, artista: str, genero: str, tono: str,
                        archivo_mp3: str, fecha_subida: str) -> dict[str, Any]:
        # INSERT INTO lista_canciones(id_usuario, titulo, artista, genero, tono, archivo_mp3,
        #                             estado_conversion, fecha_subida) VALUES(?,?,?,?,?,?,'pendiente',?);
        datos = {
            "id_usuario": id_usuario,
            "titulo": titulo,
            "artista": artista,
            "genero": genero or None,
            "tono": tono or None,
            "archivo_mp3": archivo_mp3,
            "estado_conversion": "pendiente",
            "fecha_subida": fecha_subida,
        }
        respuesta = self.supabase.table("lista_canciones").insert(datos).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió la canción insertada")
        return self._con_token(respuesta.data[0], "id_cancion")

    def insertarVarias(self, filas: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Inserta muchas canciones con una sola petición (el repertorio de ejemplo). Todas las filas deben traer
        las mismas columnas: PostgREST rechaza un lote donde unas filas tienen más llaves que otras."""
        # INSERT INTO lista_canciones(...) VALUES (...), (...), ...;
        if not filas:
            return []
        respuesta = self.supabase.table("lista_canciones").insert(filas).execute()
        return [self._con_token(f, "id_cancion") for f in (respuesta.data or [])]

    def obtenerClaves(self, id_usuario: int) -> set[tuple[str, str]]:
        """(título, artista) de cada canción del usuario, sin distinguir mayúsculas: sirve para no repetir los ejemplos."""
        # SELECT titulo, artista FROM lista_canciones WHERE id_usuario = ?;
        respuesta = (self.supabase.table("lista_canciones").select("titulo,artista")
                     .eq("id_usuario", id_usuario).execute())
        return {(f["titulo"].casefold(), f["artista"].casefold()) for f in (respuesta.data or [])}

    def adjuntarAudio(self, id_cancion: int, id_usuario: int, archivo_mp3: str) -> dict[str, Any] | None:
        """Le pone un MP3 a una ficha «sin_audio» y la deja `pendiente` para convertirla. La condición sobre el
        estado evita que dos envíos casi simultáneos conviertan dos veces la misma canción."""
        # UPDATE lista_canciones SET archivo_mp3=?, estado_conversion='pendiente', mensaje_error=NULL
        #  WHERE id_cancion=? AND id_usuario=? AND estado_conversion='sin_audio';
        datos = {"archivo_mp3": archivo_mp3, "estado_conversion": "pendiente", "mensaje_error": None,
                 "archivo_midi": None, "archivo_partitura": None}
        respuesta = (self.supabase.table("lista_canciones").update(datos)
                     .eq("id_cancion", id_cancion).eq("id_usuario", id_usuario)
                     .eq("estado_conversion", "sin_audio").execute())
        return self._con_token(respuesta.data[0], "id_cancion") if respuesta.data else None

    def obtenerCanciones(self, id_usuario: int) -> list[dict[str, Any]]:
        """Canciones del usuario ordenadas por título sin distinguir mayúsculas (RF19)."""
        # SELECT * FROM lista_canciones WHERE id_usuario = ? ORDER BY lower(titulo);
        respuesta = self.supabase.table("lista_canciones").select("*").eq("id_usuario", id_usuario).execute()
        filas = respuesta.data or []
        filas.sort(key=lambda f: (f["titulo"].casefold(), f["id_cancion"]))
        return [self._con_token(f, "id_cancion") for f in filas]

    def filtrarCanciones(self, id_usuario: int, texto: str = "", artista: str = "",
                         genero: str = "", tono: str = "") -> list[dict[str, Any]]:
        """Búsqueda y filtros combinados (RF20 a RF23): se muestran las canciones que cumplen todo.

        La búsqueda se hace en Python con casefold(): no distingue mayúsculas y los caracteres
        % y _ cuentan como letras normales, no como comodines.
        """
        canciones = self.obtenerCanciones(id_usuario)
        texto_normal = texto.strip().casefold()
        resultado = []
        for cancion in canciones:
            if texto_normal and texto_normal not in cancion["titulo"].casefold() \
                    and texto_normal not in cancion["artista"].casefold():
                continue
            if artista and cancion["artista"] != artista:
                continue
            if genero and cancion.get("genero") != genero:
                continue
            if tono and cancion.get("tono") != tono:
                continue
            resultado.append(cancion)
        return resultado

    def obtenerArtistas(self, id_usuario: int) -> list[str]:
        """Artistas sin repetir y en orden alfabético (opciones del filtro de RF21)."""
        # SELECT DISTINCT artista FROM lista_canciones WHERE id_usuario = ? ORDER BY artista;
        respuesta = self.supabase.table("lista_canciones").select("artista").eq("id_usuario", id_usuario).execute()
        unicos = {fila["artista"] for fila in (respuesta.data or [])}
        return sorted(unicos, key=lambda nombre: (nombre.casefold(), nombre))

    def contarPorTono(self, id_usuario: int) -> dict[str, int]:
        """Cuántas canciones tiene el usuario en cada tono, para el círculo de tonos del inicio.

        Las canciones sin tono se cuentan bajo la clave «» (texto vacío).
        """
        # SELECT tono, COUNT(*) FROM lista_canciones WHERE id_usuario = ? GROUP BY tono;
        respuesta = self.supabase.table("lista_canciones").select("tono").eq("id_usuario", id_usuario).execute()
        cuentas: dict[str, int] = {}
        for fila in respuesta.data or []:
            tono = fila.get("tono") or ""
            cuentas[tono] = cuentas.get(tono, 0) + 1
        return cuentas

    def buscarCancion(self, id_cancion: int, id_usuario: int) -> dict[str, Any] | None:
        # SELECT * FROM lista_canciones WHERE id_cancion = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("lista_canciones").select("*")
                     .eq("id_cancion", id_cancion).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(respuesta.data[0], "id_cancion") if respuesta.data else None

    def actualizarCancion(self, id_cancion: int, id_usuario: int, titulo: str, artista: str,
                          genero: str, tono: str) -> dict[str, Any] | None:
        # UPDATE lista_canciones SET titulo=?, artista=?, genero=?, tono=?
        #  WHERE id_cancion=? AND id_usuario=?;
        datos = {"titulo": titulo, "artista": artista, "genero": genero or None, "tono": tono or None}
        respuesta = (self.supabase.table("lista_canciones").update(datos)
                     .eq("id_cancion", id_cancion).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def borrarCancion(self, id_cancion: int, id_usuario: int) -> dict[str, Any] | None:
        """Borra la fila (sus secciones se eliminan en cascada) y regresa la fila borrada
        para que el controlador pueda borrar sus archivos (RF26)."""
        # DELETE FROM lista_canciones WHERE id_cancion = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("lista_canciones").delete()
                     .eq("id_cancion", id_cancion).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    # ------------------------------------------------------------ uso interno: conversión
    def buscarParaConversion(self, id_cancion: int) -> dict[str, Any] | None:
        """(uso interno) La conversión en segundo plano no tiene sesión; el id sale de la base."""
        # SELECT * FROM lista_canciones WHERE id_cancion = ?;
        respuesta = self.supabase.table("lista_canciones").select("*").eq("id_cancion", id_cancion).limit(1).execute()
        return respuesta.data[0] if respuesta.data else None

    def actualizarEstado(self, id_cancion: int, estado: str, mensaje_error: str | None = None,
                         **campos: Any) -> None:
        """(uso interno) Guarda la etapa de la conversión y, opcionalmente, rutas y duración."""
        # UPDATE lista_canciones SET estado_conversion=?, mensaje_error=?, ... WHERE id_cancion=?;
        datos: dict[str, Any] = {"estado_conversion": estado, "mensaje_error": mensaje_error}
        datos.update(campos)
        self.supabase.table("lista_canciones").update(datos).eq("id_cancion", id_cancion).execute()

    def obtenerEnProceso(self) -> list[dict[str, Any]]:
        """(uso interno) Canciones que quedaron sin terminar si el servidor se reinició."""
        # SELECT id_cancion, id_usuario, estado_conversion FROM lista_canciones
        #  WHERE estado_conversion IN ('pendiente','convirtiendo_midi','generando_partitura');
        respuesta = (self.supabase.table("lista_canciones")
                     .select("id_cancion,id_usuario,estado_conversion")
                     .in_("estado_conversion", list(ESTADOS_EN_PROCESO)).execute())
        return respuesta.data or []


if __name__ == "__main__":
    modelo = ModelListaCanciones()
    print("Canciones en la base:", len(modelo.supabase.table("lista_canciones").select("id_cancion").execute().data))
