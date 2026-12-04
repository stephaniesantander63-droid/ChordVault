"""Modelo de la tabla `usuarios` (Módulo 1: cuenta, RF02 a RF09 y RF11).

Los métodos dejan subir las excepciones: el controlador las registra con su código E1xx
(decorador `capturar`) y muestra el mensaje de RNT07.
"""
import logging
from typing import Any

from mvc.models.conexion import ModeloBase
from mvc.services import catalogos

logger = logging.getLogger(__name__)

# Columnas que se pueden mostrar. El hash de la contraseña nunca sale de aquí (RF06).
COLUMNAS_PERFIL = "id_usuario,nombre,correo,instrumento,tema,aviso_version,aviso_fecha,fecha_registro"


class ModelUsuarios(ModeloBase):

    def insertarUsuario(self, nombre: str, correo: str, password_hash: str,
                        aviso_version: str, aviso_fecha: str, fecha_registro: str,
                        instrumento: str = catalogos.INSTRUMENTO_POR_OMISION) -> dict[str, Any] | None:
        # INSERT INTO usuarios(nombre, correo, instrumento, password_hash, tema, aviso_version,
        #                      aviso_fecha, fecha_registro) VALUES(?,?,?,?,'claro',?,?,?);
        datos = {
            "nombre": nombre,
            "correo": correo,
            "instrumento": instrumento,                 # «Guitarra» o «Piano»
            "password_hash": password_hash,
            "tema": "claro",
            "aviso_version": aviso_version,
            "aviso_fecha": aviso_fecha,
            "fecha_registro": fecha_registro,
        }
        respuesta = self.supabase.table("usuarios").insert(datos).execute()
        return respuesta.data[0] if respuesta.data else None

    def buscarPorCorreo(self, correo: str) -> dict[str, Any] | None:
        """Para iniciar sesión (RF04): trae el hash de la contraseña."""
        # SELECT id_usuario, password_hash, tema FROM usuarios WHERE correo = ?;
        respuesta = (self.supabase.table("usuarios")
                     .select("id_usuario,password_hash,tema")
                     .eq("correo", correo).limit(1).execute())
        return respuesta.data[0] if respuesta.data else None

    def correoExiste(self, correo: str, excluir_id: int | None = None) -> bool:
        """True si el correo ya pertenece a otra cuenta (RF02 y RF07)."""
        # SELECT id_usuario FROM usuarios WHERE correo = ?;
        respuesta = self.supabase.table("usuarios").select("id_usuario").eq("correo", correo).execute()
        return any(fila["id_usuario"] != excluir_id for fila in (respuesta.data or []))

    def buscarPerfil(self, id_usuario: int) -> dict[str, Any] | None:
        # SELECT id_usuario, nombre, correo, instrumento, tema, aviso_version, aviso_fecha,
        #        fecha_registro FROM usuarios WHERE id_usuario = ?;
        respuesta = (self.supabase.table("usuarios").select(COLUMNAS_PERFIL)
                     .eq("id_usuario", id_usuario).limit(1).execute())
        return respuesta.data[0] if respuesta.data else None

    def obtenerHash(self, id_usuario: int) -> str | None:
        """Hash de la contraseña actual, solo para compararlo en RF08 y RF09."""
        # SELECT password_hash FROM usuarios WHERE id_usuario = ?;
        respuesta = (self.supabase.table("usuarios").select("password_hash")
                     .eq("id_usuario", id_usuario).limit(1).execute())
        return respuesta.data[0]["password_hash"] if respuesta.data else None

    def instrumentoDe(self, id_usuario: int) -> str | None:
        """Instrumento de la cuenta («Guitarra» o «Piano»); la conversión en segundo plano lo necesita (RF15)."""
        # SELECT instrumento FROM usuarios WHERE id_usuario = ?;
        respuesta = (self.supabase.table("usuarios").select("instrumento")
                     .eq("id_usuario", id_usuario).limit(1).execute())
        return respuesta.data[0].get("instrumento") if respuesta.data else None

    def actualizarDatos(self, id_usuario: int, nombre: str, correo: str,
                        instrumento: str | None = None) -> dict[str, Any] | None:
        # UPDATE usuarios SET nombre=?, correo=?, instrumento=? WHERE id_usuario=?;
        datos = {"nombre": nombre, "correo": correo}
        if instrumento is not None:
            datos["instrumento"] = instrumento
        respuesta = self.supabase.table("usuarios").update(datos).eq("id_usuario", id_usuario).execute()
        return respuesta.data[0] if respuesta.data else None

    def actualizarPassword(self, id_usuario: int, password_hash: str) -> dict[str, Any] | None:
        # UPDATE usuarios SET password_hash=? WHERE id_usuario=?;
        respuesta = (self.supabase.table("usuarios").update({"password_hash": password_hash})
                     .eq("id_usuario", id_usuario).execute())
        return respuesta.data[0] if respuesta.data else None

    def actualizarTema(self, id_usuario: int, tema: str) -> dict[str, Any] | None:
        # UPDATE usuarios SET tema=? WHERE id_usuario=?;
        respuesta = self.supabase.table("usuarios").update({"tema": tema}).eq("id_usuario", id_usuario).execute()
        return respuesta.data[0] if respuesta.data else None

    def eliminarUsuario(self, id_usuario: int) -> dict[str, Any] | None:
        """Borra la fila; las llaves foráneas ON DELETE CASCADE eliminan todos sus datos (RF09)."""
        # DELETE FROM usuarios WHERE id_usuario = ?;
        respuesta = self.supabase.table("usuarios").delete().eq("id_usuario", id_usuario).execute()
        return respuesta.data[0] if respuesta.data else None


if __name__ == "__main__":
    modelo = ModelUsuarios()
    print("Usuarios registrados:", len(modelo.supabase.table("usuarios").select("id_usuario").execute().data))
