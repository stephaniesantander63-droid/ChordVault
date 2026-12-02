"""RF48 - Asignar una rutina a un día de la semana (ruta /asignar_dia/<id firmado de la rutina>).

Solo POST: lo envía rutina.js y responde JSON con el panel «Días de práctica» ya actualizado.
"""
from postgrest.exceptions import APIError

from mvc.controllers.comun import capturar, es_duplicado, formulario, json_error, json_ok, rutina_propia, texto
from mvc.controllers.ver_rutina import datos_de_dias
from mvc.models.model_rutina_dias import ModelRutinaDias
from mvc.services import catalogos, practica


def _rechazo(mensaje: str) -> str:
    return json_error("Revisa el día elegido", errores={"dia_semana": mensaje})


class AsignarDia:

    @capturar("RF48", como_json=True)
    def POST(self, token):
        rutina = rutina_propia(token, como_json=True)
        dia = practica.dia_valido(texto(formulario(), "dia_semana"))
        if dia is None:
            return _rechazo(practica.MSG_DIA_OBLIGATORIO)               # no se eligió un día de 1 a 7
        modelo = ModelRutinaDias()
        if modelo.existeDia(rutina["id_rutina"], dia):
            return _rechazo(practica.MSG_DIA_REPETIDO)

        # INSERT INTO rutina_dias(id_rutina, dia_semana) VALUES(?,?);
        try:
            modelo.insertarDia(rutina["id_rutina"], dia)
        except APIError as error:
            if not es_duplicado(error):                                 # (id_rutina, dia_semana) es único
                raise
            return _rechazo(practica.MSG_DIA_REPETIDO)
        return json_ok(mensaje=f"Rutina asignada al {catalogos.DIAS[dia].lower()}", **datos_de_dias(rutina["id_rutina"]))
