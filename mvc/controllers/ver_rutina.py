"""RF43 - Consultar el detalle de una rutina (ruta /ver_rutina/<id firmado>).

También tiene las dos funciones que arman los paneles que se actualizan sin recargar la página:
la lista de bloques (RF46 y RF47) y la lista de días (RF48 y RF49).
"""
from typing import Any

from mvc.controllers.comun import capturar, parcial, render, rutina_propia, usuario
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.models.model_rutina_dias import ModelRutinaDias
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import catalogos, formato, practica


def datos_de_bloques(id_rutina: int) -> dict[str, Any]:
    """Lista de bloques ya armada (HTML), su número y la duración total, para actualizar el panel."""
    bloques = ModelBloquesRutina().obtenerBloques(id_rutina)
    minutos = practica.minutos_de(bloques)
    return {
        "bloques": bloques,
        "total_bloques": len(bloques),
        "minutos": minutos,
        "duracion_total": formato.minutos_texto(minutos),
        "html": str(parcial.bloques(bloques)),
    }


def datos_de_dias(id_rutina: int) -> dict[str, Any]:
    """Días asignados ya armados (HTML), para actualizar el panel «Días de práctica»."""
    dias = ModelRutinaDias().obtenerDias(id_rutina)
    for dia in dias:
        dia["nombre"] = catalogos.DIAS[dia["dia_semana"]]
    return {"dias": dias, "html": str(parcial.dias_rutina(dias))}


class VerRutina:

    @capturar("RF43")
    def GET(self, token):
        rutina = rutina_propia(token)                      # 404 si no existe o es de otro usuario (RNT02)
        id_rutina = rutina["id_rutina"]
        bloques = ModelBloquesRutina().obtenerBloques(id_rutina)
        dias = ModelRutinaDias().obtenerDias(id_rutina)
        for dia in dias:
            dia["nombre"] = catalogos.DIAS[dia["dia_semana"]]
        preparada = ModelSesionesPractica().buscarPreparada(usuario(), id_rutina)     # trae la meta ya guardada
        meta = (preparada or {}).get("meta") or ""
        return render.ver_rutina(rutina, bloques, dias, practica.minutos_de(bloques), meta)
