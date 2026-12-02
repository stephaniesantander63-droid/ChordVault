"""Modelo de la tabla `bloques_rutina` (Módulo 5: RF43 y RF46 a RF47, RF52 y RF53).

`bloques_rutina` no guarda `id_usuario`: el propietario se comprueba con la rutina (JOIN con rutinas, RNT02).
"""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase

logger = logging.getLogger(__name__)


class ModelBloquesRutina(ModeloBase):

    def obtenerBloques(self, id_rutina: int) -> list[dict[str, Any]]:
        """Bloques de una rutina en orden (RF43)."""
        # SELECT * FROM bloques_rutina WHERE id_rutina = ? ORDER BY orden;
        respuesta = self.supabase.table("bloques_rutina").select("*").eq("id_rutina", id_rutina).execute()
        filas = sorted(respuesta.data or [], key=lambda f: (f["orden"], f["id_bloque"]))
        return [self._con_token(f, "id_bloque") for f in filas]

    def obtenerBloquesDeRutinas(self, ids_rutinas: list[int]) -> list[dict[str, Any]]:
        """Bloques de varias rutinas en una sola consulta (lista de rutinas y planificador)."""
        if not ids_rutinas:
            return []
        # SELECT * FROM bloques_rutina WHERE id_rutina IN (?, ?, ...);
        respuesta = self.supabase.table("bloques_rutina").select("*").in_("id_rutina", ids_rutinas).execute()
        return sorted(respuesta.data or [], key=lambda f: (f["id_rutina"], f["orden"], f["id_bloque"]))

    def insertarBloque(self, id_rutina: int, nombre: str, duracion_minutos: int) -> dict[str, Any]:
        """Agrega el bloque al final: orden = mayor orden de la rutina + 1, completado = 0 (RF46)."""
        # INSERT INTO bloques_rutina(id_rutina, nombre, duracion_minutos, orden, completado)
        #  VALUES(?, ?, ?, (SELECT COALESCE(MAX(orden), 0) + 1 FROM bloques_rutina WHERE id_rutina = ?), 0);
        existentes = self.obtenerBloques(id_rutina)
        siguiente = max((b["orden"] for b in existentes), default=0) + 1
        datos = {"id_rutina": id_rutina, "nombre": nombre, "duracion_minutos": duracion_minutos,
                 "orden": siguiente, "completado": 0}
        respuesta = self.supabase.table("bloques_rutina").insert(datos).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió el bloque insertado")
        return self._con_token(respuesta.data[0], "id_bloque")

    def buscarBloque(self, id_bloque: int, id_usuario: int) -> dict[str, Any] | None:
        """Regresa el bloque solo si su rutina pertenece al usuario."""
        # SELECT b.* FROM bloques_rutina b JOIN rutinas r ON r.id_rutina = b.id_rutina
        #  WHERE b.id_bloque = ? AND r.id_usuario = ?;
        respuesta = self.supabase.table("bloques_rutina").select("*").eq("id_bloque", id_bloque).limit(1).execute()
        if not respuesta.data:
            return None
        bloque = respuesta.data[0]
        duena = (self.supabase.table("rutinas").select("id_rutina")
                 .eq("id_rutina", bloque["id_rutina"]).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(bloque, "id_bloque") if duena.data else None

    def borrarBloque(self, id_bloque: int, id_usuario: int) -> dict[str, Any] | None:
        """Borra el bloque y renumera el orden de los restantes de 1 en adelante (RF47)."""
        # DELETE FROM bloques_rutina WHERE id_bloque = ?  (solo si la rutina es del usuario);
        bloque = self.buscarBloque(id_bloque, id_usuario)
        if bloque is None:
            return None
        self.supabase.table("bloques_rutina").delete().eq("id_bloque", id_bloque).execute()
        self.renumerarBloques(bloque["id_rutina"])
        return bloque

    def renumerarBloques(self, id_rutina: int) -> None:
        # UPDATE bloques_rutina SET orden = ? WHERE id_bloque = ?;  (orden consecutivo desde 1)
        for posicion, bloque in enumerate(self.obtenerBloques(id_rutina), start=1):
            if bloque["orden"] != posicion:
                self.supabase.table("bloques_rutina").update({"orden": posicion}) \
                    .eq("id_bloque", bloque["id_bloque"]).execute()

    def reiniciarCompletados(self, id_rutina: int) -> None:
        """Al iniciar una sesión: completado = 0 y fecha_completado vacía en todos los bloques (RF52)."""
        # UPDATE bloques_rutina SET completado = 0, fecha_completado = NULL WHERE id_rutina = ?;
        self.supabase.table("bloques_rutina").update({"completado": 0, "fecha_completado": None}) \
            .eq("id_rutina", id_rutina).execute()

    def marcarCompletado(self, id_bloque: int, completado: bool, fecha_completado: str | None) -> dict[str, Any] | None:
        # UPDATE bloques_rutina SET completado = ?, fecha_completado = ? WHERE id_bloque = ?;
        datos = {"completado": 1 if completado else 0, "fecha_completado": fecha_completado if completado else None}
        respuesta = self.supabase.table("bloques_rutina").update(datos).eq("id_bloque", id_bloque).execute()
        return respuesta.data[0] if respuesta.data else None


if __name__ == "__main__":
    modelo = ModelBloquesRutina()
    print("Bloques en la base:", len(modelo.supabase.table("bloques_rutina").select("id_bloque").execute().data))
