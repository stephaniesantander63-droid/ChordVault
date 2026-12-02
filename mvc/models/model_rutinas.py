"""Modelo de la tabla `rutinas` (Módulo 5: RF41 a RF45)."""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase

logger = logging.getLogger(__name__)


class ModelRutinas(ModeloBase):

    def insertarRutina(self, id_usuario: int, nombre: str, descripcion: str, fecha_creacion: str) -> dict[str, Any]:
        # INSERT INTO rutinas(id_usuario, nombre, descripcion, fecha_creacion) VALUES(?,?,?,?);
        datos = {"id_usuario": id_usuario, "nombre": nombre,
                 "descripcion": descripcion or None, "fecha_creacion": fecha_creacion}
        respuesta = self.supabase.table("rutinas").insert(datos).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió la rutina insertada")
        return self._con_token(respuesta.data[0], "id_rutina")

    def obtenerRutinas(self, id_usuario: int) -> list[dict[str, Any]]:
        """Rutinas del usuario ordenadas por nombre (RF42)."""
        # SELECT * FROM rutinas WHERE id_usuario = ? ORDER BY lower(nombre);
        respuesta = self.supabase.table("rutinas").select("*").eq("id_usuario", id_usuario).execute()
        filas = respuesta.data or []
        filas.sort(key=lambda f: (f["nombre"].casefold(), f["id_rutina"]))
        return [self._con_token(f, "id_rutina") for f in filas]

    def buscarRutina(self, id_rutina: int, id_usuario: int) -> dict[str, Any] | None:
        # SELECT * FROM rutinas WHERE id_rutina = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("rutinas").select("*")
                     .eq("id_rutina", id_rutina).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(respuesta.data[0], "id_rutina") if respuesta.data else None

    def nombreExiste(self, id_usuario: int, nombre: str, excluir_id: int | None = None) -> bool:
        """True si el usuario ya tiene otra rutina con ese nombre, sin distinguir mayúsculas (RF41 y RF44)."""
        # SELECT id_rutina, nombre FROM rutinas WHERE id_usuario = ?;
        respuesta = self.supabase.table("rutinas").select("id_rutina,nombre").eq("id_usuario", id_usuario).execute()
        buscado = nombre.casefold()
        return any(f["nombre"].casefold() == buscado and f["id_rutina"] != excluir_id
                   for f in (respuesta.data or []))

    def actualizarRutina(self, id_rutina: int, id_usuario: int, nombre: str, descripcion: str) -> dict[str, Any] | None:
        # UPDATE rutinas SET nombre=?, descripcion=? WHERE id_rutina=? AND id_usuario=?;
        respuesta = (self.supabase.table("rutinas")
                     .update({"nombre": nombre, "descripcion": descripcion or None})
                     .eq("id_rutina", id_rutina).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def borrarRutina(self, id_rutina: int, id_usuario: int) -> dict[str, Any] | None:
        """Borra la rutina; sus bloques y días se eliminan en cascada y las sesiones
        en_curso o finalizada conservan su historial con id_rutina en NULL (RF45)."""
        # DELETE FROM rutinas WHERE id_rutina = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("rutinas").delete()
                     .eq("id_rutina", id_rutina).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None


if __name__ == "__main__":
    modelo = ModelRutinas()
    print("Rutinas en la base:", len(modelo.supabase.table("rutinas").select("id_rutina").execute().data))
