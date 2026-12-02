"""Pantalla de la sesión de práctica (ruta /sesion/<id firmado>), parte de RF52, RF53, RF54 y RF55.

- `en_curso`: nombre de la rutina, meta, cronómetro, bloques con casilla, notas y «Finalizar sesión».
- `finalizada`: el resumen ya guardado (RF55, alt. 1: otra pestaña o un doble toque ya la finalizó).
- `preparada`: todavía no inicia; se regresa a la rutina.

Se guarda con el código E512 (RF52).
"""
from typing import Any

from mvc.controllers.comun import capturar, parcial, redirigir, render, sesion_propia
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.services import formato, practica, seguridad


def datos_del_resumen(sesion: dict[str, Any]) -> dict[str, Any]:
    """Lo que muestra el resumen de una sesión finalizada: duración «MM:SS» y bloques completados."""
    completados = int(sesion.get("bloques_completados") or 0)
    totales = int(sesion.get("bloques_totales") or 0)
    segundos = int(sesion.get("duracion_segundos") or 0)
    return {
        "duracion_segundos": segundos,
        "duracion": formato.cronometro(segundos),
        "completados": completados,
        "totales": totales,
        "html": str(parcial.resumen_sesion(formato.cronometro(segundos), completados, totales)),
    }


class SesionPractica:

    @capturar("RF52")
    def GET(self, token):
        sesion = sesion_propia(token)                     # 404 si no existe o es de otro usuario (RNT02)
        estado = sesion["estado"]

        if estado == "finalizada":
            return render.sesion_resumen(sesion, **datos_del_resumen(sesion))
        if estado != "en_curso":                          # preparada: aún no se inicia
            if sesion.get("id_rutina"):
                redirigir(f"/ver_rutina/{seguridad.generar_hash(sesion['id_rutina'])}")
            redirigir("/rutinas")

        # La rutina pudo eliminarse durante la sesión: entonces id_rutina es NULL y ya no hay bloques
        bloques = ModelBloquesRutina().obtenerBloques(sesion["id_rutina"]) if sesion.get("id_rutina") else []
        ahora = formato.ahora_utc()
        segundos = practica.segundos_transcurridos(sesion["fecha_inicio"], ahora)
        completados = practica.contar_completados(bloques)
        return render.sesion(
            sesion,
            bloques,
            completados,
            practica.contador_bloques(completados, len(bloques)),      # «2 de 5 bloques»
            segundos,
            practica.milisegundos(sesion["fecha_inicio"]),     # hora de inicio del servidor, en ms
            int(ahora.timestamp() * 1000),                     # y la hora del servidor ahora, para corregir el reloj
        )
