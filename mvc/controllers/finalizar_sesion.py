"""RF55 - Finalizar y registrar la sesión de práctica (ruta /finalizar_sesion/<id firmado de la sesión>).

Solo POST: lo envía sesion.js cuando el usuario confirma en el diálogo. La duración la calcula el servidor
con su propio reloj (`fecha_fin - fecha_inicio`), no el navegador.
"""
from mvc.controllers.comun import capturar, json_error, json_ok, sesion_propia, usuario
from mvc.controllers.sesion_practica import datos_del_resumen
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import formato, practica


class FinalizarSesion:

    @capturar("RF55", como_json=True)
    def POST(self, token):
        sesion = sesion_propia(token, como_json=True)
        id_usuario = usuario()

        if sesion["estado"] == "preparada":
            return json_error(practica.MSG_SESION_TERMINADA, "409 Conflict")        # nunca se inició
        if sesion["estado"] == "finalizada":
            return self._resumen(sesion, "La sesión ya estaba guardada", ya_finalizada=True)   # RF55, alt. 1

        ahora = formato.ahora_utc()
        duracion = practica.segundos_transcurridos(sesion["fecha_inicio"], ahora)
        # La rutina pudo eliminarse durante la sesión: sin bloques no hay nada que contar
        bloques = ModelBloquesRutina().obtenerBloques(sesion["id_rutina"]) if sesion.get("id_rutina") else []
        completados = practica.contar_completados(bloques)
        totales = max(int(sesion.get("bloques_totales") or 0), completados)     # nunca «6 de 5» si se agregaron bloques

        # UPDATE sesiones_practica SET estado='finalizada', fecha_fin=?, duracion_segundos=?, bloques_completados=?
        #  WHERE id_sesion = ? AND id_usuario = ? AND estado = 'en_curso';
        guardada = ModelSesionesPractica().finalizarSesion(sesion["id_sesion"], id_usuario,
                                                           ahora.isoformat(timespec="milliseconds"), duracion,
                                                           completados, totales)
        if guardada is None:
            # Otra pestaña (o un doble toque) la finalizó justo antes: no se modifica y se muestra lo ya guardado
            actual = ModelSesionesPractica().buscarSesion(sesion["id_sesion"], id_usuario)
            return self._resumen(actual or sesion, "La sesión ya estaba guardada", ya_finalizada=True)
        return self._resumen(guardada, "Sesión guardada", ya_finalizada=False)

    @staticmethod
    def _resumen(sesion, mensaje: str, ya_finalizada: bool) -> str:
        return json_ok(mensaje=mensaje, ya_finalizada=ya_finalizada, **datos_del_resumen(sesion))
