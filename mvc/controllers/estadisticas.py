"""RF56 a RF59 - Estadísticas de práctica (ruta /estadisticas, pantalla «Mis estadísticas»).

Las tres tarjetas (tiempo total, sesiones realizadas y promedio) y la gráfica de minutos por día salen de las mismas
sesiones `finalizada` del usuario, que se leen una sola vez. Cada dato se calcula por separado y con su propio código
de error (RF56 -> E601, RF57 -> E602, RF58 -> E603, RF59 -> E604): si uno falla, esa tarjeta muestra el mensaje con su
código y las demás siguen mostrándose. Si falla la lectura de las sesiones, toda la pantalla responde con E601.
"""
import logging
from typing import Any, Callable, NamedTuple

from mvc.controllers.comun import capturar, render, usuario
from mvc.models.model_sesiones_practica import ModelSesionesPractica
from mvc.services import errores, estadisticas, formato

logger = logging.getLogger(__name__)


class Calculo(NamedTuple):
    """Resultado de un dato de la pantalla: su valor, o el mensaje de error con su código si falló."""
    valor: Any
    error: str


def calcular(rf: str, funcion: Callable[[], Any]) -> Calculo:
    """Ejecuta un cálculo; si falla lo registra con el código del RF y regresa el mensaje para mostrarlo."""
    try:
        return Calculo(funcion(), "")
    except Exception as error:  # noqa: BLE001 - un dato fallido no debe tirar toda la pantalla
        codigo = errores.codigo_rf(rf)
        errores.registrar(logger, codigo, error, usuario())
        return Calculo(None, errores.mensaje_fallo(codigo))


class Estadisticas:

    @capturar("RF56")
    def GET(self):
        # SELECT id_sesion, fecha_inicio, duracion_segundos FROM sesiones_practica
        #  WHERE id_usuario = ? AND estado = 'finalizada';
        sesiones = ModelSesionesPractica().obtenerFinalizadas(usuario(), estadisticas.COLUMNAS_ESTADISTICAS)
        tabla = estadisticas.tabla_de(sesiones)
        hoy = formato.hoy_local()                                   # el día de hoy en la zona horaria de RNT11

        total = calcular("RF56", lambda: estadisticas.texto_total(estadisticas.total_segundos(tabla)))
        cantidad = calcular("RF57", lambda: estadisticas.texto_cantidad(estadisticas.cantidad_de_sesiones(tabla)))
        promedio = calcular("RF58", lambda: estadisticas.texto_promedio(estadisticas.promedio_segundos(tabla)))
        grafica = calcular("RF59", lambda: estadisticas.minutos_por_dia(tabla, hoy))
        return render.estadisticas(total, cantidad, promedio, grafica, len(sesiones) > 0)
