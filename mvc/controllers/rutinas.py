"""RF42 - Consultar las rutinas (ruta /rutinas, pantalla «Práctica»)."""
from mvc.controllers.comun import capturar, render, usuario
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import practica


class Rutinas:

    @capturar("RF42")
    def GET(self):
        id_usuario = usuario()
        rutinas = practica.tarjetas_de_rutinas(id_usuario)                 # ordenadas por nombre
        en_curso = ModelSesionesPractica().buscarEnCurso(id_usuario)       # RF42.5: aviso con «Continuar»
        return render.rutinas(rutinas, en_curso)
