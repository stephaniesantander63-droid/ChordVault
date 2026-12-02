"""RF51 - Asignar una meta a la sesión (ruta /guardar_meta/<id firmado de la rutina>).

Solo POST: lo envía rutina.js. La meta vive en la sesión `preparada` de esa rutina: si el usuario no tiene una
se crea, y si ya la tiene se actualiza su meta.
"""
from mvc.controllers.comun import capturar, formulario, json_error, json_ok, rutina_propia, texto, usuario
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import validaciones


class GuardarMeta:

    @capturar("RF51", como_json=True)
    def POST(self, token):
        rutina = rutina_propia(token, como_json=True)
        id_usuario = usuario()
        meta = texto(formulario(), "meta")
        if mensaje := validaciones.error_meta(meta):
            return json_error("Revisa la meta", errores={"meta": mensaje})        # no se guarda nada

        modelo = ModelSesionesPractica()
        preparada = modelo.buscarPreparada(id_usuario, rutina["id_rutina"])
        if preparada is None:
            # INSERT INTO sesiones_practica(id_usuario, id_rutina, nombre_rutina, estado, meta)
            #  VALUES(?, ?, ?, 'preparada', ?);
            modelo.insertarSesion(id_usuario, rutina["id_rutina"], rutina["nombre"], meta)
        else:
            # UPDATE sesiones_practica SET meta = ? WHERE id_sesion = ? AND id_usuario = ?;
            modelo.actualizarMeta(preparada["id_sesion"], id_usuario, meta)
        return json_ok(mensaje="Meta guardada", meta=meta)
