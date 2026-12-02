"""Modelo de la tabla `rutina_dias` (Módulo 5: RF48 a RF50).

`rutina_dias` no guarda `id_usuario`: el propietario se comprueba con la rutina (JOIN con rutinas, RNT02).
"""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase

logger = logging.getLogger(__name__)


class ModelRutinaDias(ModeloBase):

    def obtenerDias(self, id_rutina: int) -> list[dict[str, Any]]:
        # SELECT * FROM rutina_dias WHERE id_rutina = ? ORDER BY dia_semana;
        respuesta = self.supabase.table("rutina_dias").select("*").eq("id_rutina", id_rutina).execute()
        filas = sorted(respuesta.data or [], key=lambda f: f["dia_semana"])
        return [self._con_token(f, "id_rutina_dia") for f in filas]

    def obtenerDiasDeRutinas(self, ids_rutinas: list[int]) -> list[dict[str, Any]]:
        """Días de varias rutinas en una sola consulta (lista de rutinas y planificador)."""
        if not ids_rutinas:
            return []
        # SELECT * FROM rutina_dias WHERE id_rutina IN (?, ?, ...);
        respuesta = self.supabase.table("rutina_dias").select("*").in_("id_rutina", ids_rutinas).execute()
        return sorted(respuesta.data or [], key=lambda f: (f["dia_semana"], f["id_rutina"]))

    def existeDia(self, id_rutina: int, dia_semana: int) -> bool:
        # SELECT id_rutina_dia FROM rutina_dias WHERE id_rutina = ? AND dia_semana = ?;
        respuesta = (self.supabase.table("rutina_dias").select("id_rutina_dia")
                     .eq("id_rutina", id_rutina).eq("dia_semana", dia_semana).limit(1).execute())
        return bool(respuesta.data)

    def insertarDia(self, id_rutina: int, dia_semana: int) -> dict[str, Any]:
        # INSERT INTO rutina_dias(id_rutina, dia_semana) VALUES(?,?);
        respuesta = self.supabase.table("rutina_dias").insert(
            {"id_rutina": id_rutina, "dia_semana": dia_semana}).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió la asignación insertada")
        return self._con_token(respuesta.data[0], "id_rutina_dia")

    def buscarDia(self, id_rutina_dia: int, id_usuario: int) -> dict[str, Any] | None:
        """Regresa la asignación solo si su rutina pertenece al usuario."""
        # SELECT d.* FROM rutina_dias d JOIN rutinas r ON r.id_rutina = d.id_rutina
        #  WHERE d.id_rutina_dia = ? AND r.id_usuario = ?;
        respuesta = (self.supabase.table("rutina_dias").select("*")
                     .eq("id_rutina_dia", id_rutina_dia).limit(1).execute())
        if not respuesta.data:
            return None
        asignacion = respuesta.data[0]
        duena = (self.supabase.table("rutinas").select("id_rutina")
                 .eq("id_rutina", asignacion["id_rutina"]).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(asignacion, "id_rutina_dia") if duena.data else None

    def borrarDia(self, id_rutina_dia: int, id_usuario: int) -> dict[str, Any] | None:
        # DELETE FROM rutina_dias WHERE id_rutina_dia = ?  (solo si la rutina es del usuario);
        asignacion = self.buscarDia(id_rutina_dia, id_usuario)
        if asignacion is None:
            return None
        self.supabase.table("rutina_dias").delete().eq("id_rutina_dia", id_rutina_dia).execute()
        return asignacion


if __name__ == "__main__":
    modelo = ModelRutinaDias()
    print("Asignaciones de días:", len(modelo.supabase.table("rutina_dias").select("id_rutina_dia").execute().data))
