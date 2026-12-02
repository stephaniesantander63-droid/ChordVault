"""RF60 - Consultar el historial de sesiones (ruta /historial, pantalla «Historial de práctica»).

Muestra las sesiones `finalizada` del usuario, de la más reciente a la más antigua, 20 por página. La página se
pide con `?pagina=N`: sin número se muestra la primera y, si el número no existe, la última (RF60, alt. 2).
"""
from typing import Any

from mvc.controllers.comun import capturar, formulario, render, usuario
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import estadisticas, formato, practica


def tarjeta_de(sesion: dict[str, Any]) -> dict[str, str]:
    """Lo que muestra la tarjeta de una sesión (RF60.3): fecha y hora de inicio, rutina, duración y bloques."""
    return {
        "token": sesion["token"],
        "fecha_hora": formato.fecha_hora(sesion.get("fecha_inicio")),                       # «23/11/2026 18:30»
        "nombre": sesion.get("nombre_rutina") or "",
        "duracion": formato.duracion_practica(sesion.get("duracion_segundos"), menos_de_un_minuto=True),
        "bloques": practica.contador_bloques(int(sesion.get("bloques_completados") or 0),
                                             int(sesion.get("bloques_totales") or 0)),     # «3 de 5 bloques»
    }


class Historial:

    @capturar("RF60")
    def GET(self):
        # SELECT id_sesion, fecha_inicio, nombre_rutina, duracion_segundos, bloques_completados, bloques_totales
        #  FROM sesiones_practica WHERE id_usuario = ? AND estado = 'finalizada' ORDER BY fecha_inicio DESC;
        sesiones = ModelSesionesPractica().obtenerFinalizadas(usuario(), estadisticas.COLUMNAS_HISTORIAL)
        total_paginas = estadisticas.total_de_paginas(len(sesiones))
        pagina = estadisticas.pagina_pedida(formulario().get("pagina"), total_paginas)
        primera = (pagina - 1) * estadisticas.SESIONES_POR_PAGINA
        visibles = sesiones[primera:primera + estadisticas.SESIONES_POR_PAGINA]
        return render.historial([tarjeta_de(sesion) for sesion in visibles], pagina, total_paginas, len(sesiones) > 0)
