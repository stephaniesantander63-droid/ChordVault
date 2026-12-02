"""Modelo de la tabla `secciones` (Módulo 4: RF36 a RF38).

`secciones` no guarda `id_usuario`: el propietario se comprueba con la canción
(equivale a un JOIN con lista_canciones, RNT02).
"""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase

logger = logging.getLogger(__name__)


class ModelSecciones(ModeloBase):

    def obtenerSecciones(self, id_cancion: int) -> list[dict[str, Any]]:
        """Secciones de una canción por compás de inicio y, si coinciden, por compás de fin (RF37)."""
        # SELECT * FROM secciones WHERE id_cancion = ? ORDER BY compas_inicio, compas_fin;
        respuesta = self.supabase.table("secciones").select("*").eq("id_cancion", id_cancion).execute()
        filas = respuesta.data or []
        filas.sort(key=lambda f: (f["compas_inicio"], f["compas_fin"], f["id_seccion"]))
        return [self._con_token(f, "id_seccion") for f in filas]

    def insertarSeccion(self, id_cancion: int, tipo: str, compas_inicio: int, compas_fin: int) -> dict[str, Any]:
        # INSERT INTO secciones(id_cancion, tipo, compas_inicio, compas_fin) VALUES(?,?,?,?);
        datos = {"id_cancion": id_cancion, "tipo": tipo, "compas_inicio": compas_inicio, "compas_fin": compas_fin}
        respuesta = self.supabase.table("secciones").insert(datos).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió la sección insertada")
        return self._con_token(respuesta.data[0], "id_seccion")

    def buscarSeccion(self, id_seccion: int, id_usuario: int) -> dict[str, Any] | None:
        """Regresa la sección solo si su canción pertenece al usuario."""
        # SELECT s.* FROM secciones s JOIN lista_canciones c ON c.id_cancion = s.id_cancion
        #  WHERE s.id_seccion = ? AND c.id_usuario = ?;
        respuesta = self.supabase.table("secciones").select("*").eq("id_seccion", id_seccion).limit(1).execute()
        if not respuesta.data:
            return None
        seccion = respuesta.data[0]
        duena = (self.supabase.table("lista_canciones").select("id_cancion")
                 .eq("id_cancion", seccion["id_cancion"]).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(seccion, "id_seccion") if duena.data else None

    def borrarSeccion(self, id_seccion: int, id_usuario: int) -> dict[str, Any] | None:
        # DELETE FROM secciones WHERE id_seccion = ?  (solo si la canción es del usuario);
        seccion = self.buscarSeccion(id_seccion, id_usuario)
        if seccion is None:
            return None
        self.supabase.table("secciones").delete().eq("id_seccion", id_seccion).execute()
        return seccion


if __name__ == "__main__":
    modelo = ModelSecciones()
    print("Secciones en la base:", len(modelo.supabase.table("secciones").select("id_seccion").execute().data))
