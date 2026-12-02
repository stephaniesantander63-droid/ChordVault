"""RF50 - Consultar el planificador semanal (ruta /planificador, pantalla «Mi semana»)."""
from mvc.controllers.comun import capturar, render, usuario
from mvc.services import formato, practica


class Planificador:

    @capturar("RF50")
    def GET(self):
        por_dia, hay_rutinas = practica.semana(usuario())
        # El día de hoy se calcula en la zona horaria de RNT11 (America/Mexico_City), no en la del servidor
        return render.planificador(por_dia, hay_rutinas, formato.dia_de_hoy())
