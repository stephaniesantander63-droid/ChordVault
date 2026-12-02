"""RF61 - Consultar el detalle de una sesión (ruta /ver_sesion/<id firmado>).

Solo se abren las sesiones `finalizada` del usuario que inició sesión. Si la sesión no existe, todavía no termina o es
de otro usuario, la respuesta es la misma pantalla «No encontrado» con código 404 (RNT02.3).
"""
from typing import Any

from mvc.controllers.comun import capturar, no_encontrado, render, sesion_propia
from mvc.services import formato


def datos_de_la_sesion(sesion: dict[str, Any]) -> dict[str, str]:
    """Los siete datos que muestra el detalle (RF61.2), ya con su formato."""
    completados = int(sesion.get("bloques_completados") or 0)
    totales = int(sesion.get("bloques_totales") or 0)
    return {
        "fecha": formato.fecha(sesion.get("fecha_inicio")),                                    # DD/MM/AAAA
        "inicio": formato.hora(sesion.get("fecha_inicio")),                                    # HH:MM
        "fin": formato.hora(sesion.get("fecha_fin")),
        "duracion": formato.duracion_practica(sesion.get("duracion_segundos"), menos_de_un_minuto=True),
        "meta": sesion.get("meta") or "Sin meta",
        "bloques": f"{completados} de {totales}",
        "notas": sesion.get("notas_personales") or "Sin notas",
    }


class VerSesion:

    @capturar("RF61")
    def GET(self, token):
        sesion = sesion_propia(token)                    # 404 si no existe o es de otro usuario (RNT02)
        if sesion["estado"] != "finalizada":             # una sesión preparada o en curso aún no tiene detalle
            no_encontrado()
        return render.ver_sesion(sesion, datos_de_la_sesion(sesion))
