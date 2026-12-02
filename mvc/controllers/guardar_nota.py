"""RF54 - Guardar las notas de la sesión (ruta /guardar_nota/<id firmado de la sesión>).

Solo POST: lo envía sesion.js. La nota reemplaza el valor de `notas_personales` y se muestra en el detalle de
la sesión del historial (RF61).
"""
from mvc.controllers.comun import capturar, formulario, json_error, json_ok, sesion_propia, usuario
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import practica, validaciones


def nota_del_formulario(form) -> str:
    """Nota sin espacios al inicio ni al final y con saltos de línea «\\n» (los navegadores mandan «\\r\\n»,
    y un salto cuenta como un solo carácter en el contador de la pantalla)."""
    return validaciones.limpiar(form.get("nota")).replace("\r\n", "\n").replace("\r", "\n")


class GuardarNota:

    @capturar("RF54", como_json=True)
    def POST(self, token):
        sesion = sesion_propia(token, como_json=True)
        if sesion["estado"] != "en_curso":
            # RF54, alt. 3: el servidor rechaza el cambio y el área de texto queda deshabilitada
            return json_error(practica.MSG_SESION_TERMINADA, "409 Conflict")

        nota = nota_del_formulario(formulario())
        if mensaje := validaciones.error_nota(nota):
            return json_error("Revisa la nota", errores={"nota": mensaje})

        # UPDATE sesiones_practica SET notas_personales = ? WHERE id_sesion = ? AND id_usuario = ?;
        ModelSesionesPractica().guardarNota(sesion["id_sesion"], usuario(), nota)
        return json_ok(mensaje="Nota guardada")
