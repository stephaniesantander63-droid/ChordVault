"""RF52 - Iniciar una sesión de práctica (ruta /iniciar_sesion_practica/<id firmado de la rutina>).

Solo POST. Deja la sesión `en_curso` con la hora de inicio del servidor y abre /sesion/<id firmado>, donde
sesion.js corre el cronómetro. El usuario solo puede tener una sesión `en_curso` a la vez.
"""
from postgrest.exceptions import APIError

from mvc.controllers.comun import capturar, es_duplicado, redirigir, rutina_propia, usuario
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import formato


def abrir_la_que_esta_en_curso(en_curso: dict) -> None:
    redirigir(f"/sesion/{en_curso['token']}", "Ya tienes una sesión en curso", "info")        # RF52, alt. 2


class IniciarSesionPractica:

    @capturar("RF52")
    def POST(self, token):
        rutina = rutina_propia(token)
        id_usuario = usuario()
        sesiones = ModelSesionesPractica()

        en_curso = sesiones.buscarEnCurso(id_usuario)
        if en_curso is not None:
            abrir_la_que_esta_en_curso(en_curso)

        modelo_bloques = ModelBloquesRutina()
        bloques = modelo_bloques.obtenerBloques(rutina["id_rutina"])
        if not bloques:
            # El botón ya viene deshabilitado; esto cubre una petición hecha a mano (RF52, alt. 1)
            redirigir(f"/ver_rutina/{rutina['token']}", "Agrega al menos un bloque para iniciar", "error")

        # Se usa la sesión `preparada` de la rutina (con su meta) o, si no existe, se inserta una nueva
        sesion = sesiones.buscarPreparada(id_usuario, rutina["id_rutina"])
        if sesion is None:
            sesion = sesiones.insertarSesion(id_usuario, rutina["id_rutina"], rutina["nombre"])

        # Primero se limpian los bloques y después se inicia la sesión: si algo fallara entre los dos pasos,
        # lo peor que queda son bloques sin marcar, nunca una sesión iniciada con marcas de la vez anterior.
        # UPDATE bloques_rutina SET completado = 0, fecha_completado = NULL WHERE id_rutina = ?;
        modelo_bloques.reiniciarCompletados(rutina["id_rutina"])
        # UPDATE sesiones_practica SET estado='en_curso', fecha_inicio=?, bloques_totales=?, nombre_rutina=? ...;
        try:
            sesiones.iniciarSesion(sesion["id_sesion"], id_usuario, formato.ahora_iso_preciso(), len(bloques),
                                   rutina["nombre"])
        except APIError as error:
            # El índice único «una sesión en_curso por usuario» detuvo un segundo envío casi simultáneo
            if not es_duplicado(error):
                raise
            otra = sesiones.buscarEnCurso(id_usuario)
            if otra is None:
                raise
            abrir_la_que_esta_en_curso(otra)
        redirigir(f"/sesion/{sesion['token']}")
