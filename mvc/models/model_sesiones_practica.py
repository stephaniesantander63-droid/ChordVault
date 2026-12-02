"""Modelo de la tabla `sesiones_practica` (Módulos 5 y 6: RF51 a RF61).

Estados: `preparada` (ya tiene meta, aún no inicia), `en_curso` (el cronómetro corre) y
`finalizada` (ya está en el historial). El usuario solo puede tener una sesión `en_curso` a la vez.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from mvc.models.conexion import ModeloBase
from mvc.services import formato

logger = logging.getLogger(__name__)

LOTE = 1000                                              # filas que Supabase entrega como máximo por consulta
_SIN_FECHA = datetime.min.replace(tzinfo=timezone.utc)   # las sesiones sin fecha de inicio quedan al final


class ModelSesionesPractica(ModeloBase):

    def insertarSesion(self, id_usuario: int, id_rutina: int, nombre_rutina: str, meta: str | None = None,
                       estado: str = "preparada") -> dict[str, Any]:
        # INSERT INTO sesiones_practica(id_usuario, id_rutina, nombre_rutina, estado, meta) VALUES(?,?,?,?,?);
        datos = {"id_usuario": id_usuario, "id_rutina": id_rutina, "nombre_rutina": nombre_rutina,
                 "estado": estado, "meta": meta or None}
        respuesta = self.supabase.table("sesiones_practica").insert(datos).execute()
        if not respuesta.data:
            raise RuntimeError("La base de datos no devolvió la sesión insertada")
        return self._con_token(respuesta.data[0], "id_sesion")

    def buscarPreparada(self, id_usuario: int, id_rutina: int) -> dict[str, Any] | None:
        # SELECT * FROM sesiones_practica WHERE id_usuario=? AND id_rutina=? AND estado='preparada';
        respuesta = (self.supabase.table("sesiones_practica").select("*")
                     .eq("id_usuario", id_usuario).eq("id_rutina", id_rutina).eq("estado", "preparada")
                     .limit(1).execute())
        return self._con_token(respuesta.data[0], "id_sesion") if respuesta.data else None

    def buscarEnCurso(self, id_usuario: int) -> dict[str, Any] | None:
        # SELECT * FROM sesiones_practica WHERE id_usuario = ? AND estado = 'en_curso';
        respuesta = (self.supabase.table("sesiones_practica").select("*")
                     .eq("id_usuario", id_usuario).eq("estado", "en_curso").limit(1).execute())
        return self._con_token(respuesta.data[0], "id_sesion") if respuesta.data else None

    def buscarSesion(self, id_sesion: int, id_usuario: int) -> dict[str, Any] | None:
        # SELECT * FROM sesiones_practica WHERE id_sesion = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("sesiones_practica").select("*")
                     .eq("id_sesion", id_sesion).eq("id_usuario", id_usuario).limit(1).execute())
        return self._con_token(respuesta.data[0], "id_sesion") if respuesta.data else None

    def actualizarMeta(self, id_sesion: int, id_usuario: int, meta: str) -> dict[str, Any] | None:
        # UPDATE sesiones_practica SET meta = ? WHERE id_sesion = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("sesiones_practica").update({"meta": meta})
                     .eq("id_sesion", id_sesion).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def iniciarSesion(self, id_sesion: int, id_usuario: int, fecha_inicio: str, bloques_totales: int,
                      nombre_rutina: str | None = None) -> dict[str, Any] | None:
        """Pasa la sesión a `en_curso` (RF52). Si la rutina cambió de nombre después de guardar la meta,
        `nombre_rutina` deja la sesión con el nombre actual."""
        # UPDATE sesiones_practica SET estado='en_curso', fecha_inicio=?, bloques_totales=?, nombre_rutina=?
        #  WHERE id_sesion = ? AND id_usuario = ?;
        datos = {"estado": "en_curso", "fecha_inicio": fecha_inicio, "bloques_totales": bloques_totales,
                 "fecha_fin": None, "duracion_segundos": None, "bloques_completados": None}
        if nombre_rutina:
            datos["nombre_rutina"] = nombre_rutina
        respuesta = (self.supabase.table("sesiones_practica").update(datos)
                     .eq("id_sesion", id_sesion).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def guardarNota(self, id_sesion: int, id_usuario: int, nota: str) -> dict[str, Any] | None:
        # UPDATE sesiones_practica SET notas_personales = ? WHERE id_sesion = ? AND id_usuario = ?;
        respuesta = (self.supabase.table("sesiones_practica").update({"notas_personales": nota})
                     .eq("id_sesion", id_sesion).eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def finalizarSesion(self, id_sesion: int, id_usuario: int, fecha_fin: str, duracion_segundos: int,
                        bloques_completados: int, bloques_totales: int | None = None) -> dict[str, Any] | None:
        """Guarda el cierre de la sesión: queda `finalizada` y aparece en el historial (RF55).

        Solo actúa sobre una sesión `en_curso`: si ya estaba finalizada (doble toque u otra pestaña) no
        modifica nada y regresa None (RF55, flujo alternativo 1).
        """
        # UPDATE sesiones_practica SET estado='finalizada', fecha_fin=?, duracion_segundos=?,
        #        bloques_completados=?, bloques_totales=? WHERE id_sesion = ? AND id_usuario = ? AND estado='en_curso';
        datos = {"estado": "finalizada", "fecha_fin": fecha_fin, "duracion_segundos": duracion_segundos,
                 "bloques_completados": bloques_completados}
        if bloques_totales is not None:
            datos["bloques_totales"] = bloques_totales
        respuesta = (self.supabase.table("sesiones_practica").update(datos)
                     .eq("id_sesion", id_sesion).eq("id_usuario", id_usuario).eq("estado", "en_curso").execute())
        return respuesta.data[0] if respuesta.data else None

    def obtenerFinalizadas(self, id_usuario: int, columnas: str = "*") -> list[dict[str, Any]]:
        """Sesiones finalizadas del usuario, de la más reciente a la más antigua (RF56 a RF61).

        `columnas` permite pedir solo lo que se necesita: las estadísticas y el historial no necesitan las
        notas, que son lo más largo de cada fila. `id_sesion` y `fecha_inicio` siempre se piden porque de ellas
        dependen el orden y el token firmado de cada sesión.
        Se piden por lotes porque Supabase entrega como máximo 1000 filas por consulta; sin eso, quien practica
        mucho vería totales incompletos sin ningún aviso.
        """
        # SELECT <columnas> FROM sesiones_practica WHERE id_usuario = ? AND estado = 'finalizada'
        #  ORDER BY id_sesion  (de LOTE en LOTE)   y después ordenadas por fecha_inicio DESC;
        if columnas.strip() != "*":
            pedidas = [c.strip() for c in columnas.split(",") if c.strip()]
            columnas = ",".join(dict.fromkeys(["id_sesion", "fecha_inicio", *pedidas]))
        filas: list[dict[str, Any]] = []
        desde = 0
        while True:
            respuesta = (self.supabase.table("sesiones_practica").select(columnas)
                         .eq("id_usuario", id_usuario).eq("estado", "finalizada")
                         .order("id_sesion").range(desde, desde + LOTE - 1).execute())
            lote = respuesta.data or []
            filas.extend(lote)
            if len(lote) < LOTE:
                break
            desde += LOTE
        filas.sort(key=lambda f: (formato.a_datetime(f.get("fecha_inicio")) or _SIN_FECHA, f["id_sesion"]), reverse=True)
        return [self._con_token(f, "id_sesion") for f in filas]

    def borrarPreparadasDeRutina(self, id_rutina: int, id_usuario: int) -> None:
        """Al eliminar una rutina se borran sus sesiones `preparada` (RF45)."""
        # DELETE FROM sesiones_practica WHERE id_rutina=? AND id_usuario=? AND estado='preparada';
        (self.supabase.table("sesiones_practica").delete()
         .eq("id_rutina", id_rutina).eq("id_usuario", id_usuario).eq("estado", "preparada").execute())


if __name__ == "__main__":
    modelo = ModelSesionesPractica()
    print("Sesiones en la base:", len(modelo.supabase.table("sesiones_practica").select("id_sesion").execute().data))
