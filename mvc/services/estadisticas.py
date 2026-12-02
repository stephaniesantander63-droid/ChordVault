"""Cálculos de las estadísticas y del historial de práctica (Módulo 6: RF56 a RF61), con pandas (RTT01).

Todo parte de las sesiones `finalizada` del usuario. Aquí no se consulta la base de datos: los controladores leen
las sesiones con el modelo y se las pasan a `tabla_de()`, que las convierte en una tabla de pandas; después cada
función calcula un dato (tiempo total, número de sesiones, promedio, minutos por día).

Los segundos se redondean siempre igual en toda la aplicación: las duraciones se muestran hacia abajo al minuto
(`formato.duracion_practica`), el promedio al minuto más cercano (RF58) y los minutos de cada día de la gráfica hacia
abajo (RF59), como las demás duraciones.
"""
import re
from datetime import date, timedelta
from typing import Any, NamedTuple

import pandas as pd

from mvc.services import catalogos, formato

DIAS_DE_LA_GRAFICA = 7                  # RF59: los últimos 7 días, incluyendo hoy
SESIONES_POR_PAGINA = 20                # RF60

# Columnas que se piden a la base de datos: no hace falta traer las notas para calcular ni para listar
COLUMNAS_ESTADISTICAS = "id_sesion,fecha_inicio,duracion_segundos"
COLUMNAS_HISTORIAL = "id_sesion,fecha_inicio,nombre_rutina,duracion_segundos,bloques_completados,bloques_totales"

MSG_SIN_SESIONES = "Aún no tienes sesiones. Completa tu primera sesión de práctica"
MSG_SIN_SESIONES_HISTORIAL = "Aún no tienes sesiones registradas"
MSG_SIN_PRACTICA_RECIENTE = "No practicaste en los últimos 7 días"
MSG_GRAFICA_FALLIDA = "No se pudo dibujar la gráfica"
SIN_DATO = "—"


# ------------------------------------------------------------------ tabla de pandas
def tabla_de(sesiones: list[dict[str, Any]]) -> pd.DataFrame:
    """Sesiones finalizadas como tabla de pandas.

    Columnas: `duracion_segundos` (entero; una sesión sin duración cuenta 0) y `inicio` (fecha y hora de inicio
    en la zona horaria de RNT11; vacía si la fecha falta o no se entiende).
    """
    duraciones = pd.Series([int(s.get("duracion_segundos") or 0) for s in sesiones], dtype="int64")
    inicios = pd.Series([s.get("fecha_inicio") for s in sesiones], dtype="object")
    inicio_local = pd.to_datetime(inicios, utc=True, format="ISO8601", errors="coerce").dt.tz_convert(formato.ZONA)
    return pd.DataFrame({"duracion_segundos": duraciones, "inicio": inicio_local})


# ------------------------------------------------------------------ RF56, RF57 y RF58: las tarjetas
def total_segundos(tabla: pd.DataFrame) -> int:
    """RF56: suma de `duracion_segundos` de todas las sesiones."""
    return int(tabla["duracion_segundos"].sum())


def cantidad_de_sesiones(tabla: pd.DataFrame) -> int:
    """RF57: número de sesiones."""
    return int(len(tabla))


def promedio_segundos(tabla: pd.DataFrame) -> float | None:
    """RF58: media de `duracion_segundos`; sin sesiones no se divide y regresa None."""
    if tabla.empty:
        return None
    return float(tabla["duracion_segundos"].mean())


def texto_total(segundos: int) -> str:
    """«12 h 40 min»; menos de una hora, «40 min»; sin sesiones, «0 min» (RF56)."""
    return formato.duracion_practica(segundos)


def texto_cantidad(cantidad: int) -> str:
    """«27» (RF57)."""
    return str(cantidad)


def texto_promedio(segundos: float | None) -> str:
    """El promedio redondeado al minuto más cercano: «28 min» o «1 h 5 min»; sin sesiones, «—» (RF58)."""
    if segundos is None:
        return SIN_DATO
    return formato.minutos_texto(formato.minutos_redondeados(segundos))


# ------------------------------------------------------------------ RF59: la gráfica
class Grafica(NamedTuple):
    fechas: list[date]          # las 7 fechas, de la más antigua a hoy
    etiquetas: list[str]        # «Lun 23», una por fecha
    minutos: list[int]          # los 7 valores (0 en los días sin práctica)
    sesiones: int               # sesiones que caen dentro de esos 7 días

    @property
    def hubo_practica(self) -> bool:
        return self.sesiones > 0

    def lista_de_textos(self) -> list[str]:
        """«Lun 23: 45 min», uno por día: es la alternativa en texto cuando no se puede dibujar la gráfica."""
        return [f"{etiqueta}: {minutos} min" for etiqueta, minutos in zip(self.etiquetas, self.minutos)]

    def resumen_para_lectores(self) -> str:
        """Texto alternativo del elemento de la gráfica, con los 7 valores (RF59.5)."""
        return f"Minutos practicados en los últimos 7 días. {'; '.join(self.lista_de_textos())}"


def etiqueta_de_dia(dia: date) -> str:
    """«Lun 23»: día de la semana abreviado y número del día del mes."""
    return f"{catalogos.DIAS_CORTOS[dia.isoweekday()]} {dia.day}"


def fechas_de_la_grafica(hoy: date) -> list[date]:
    return [hoy - timedelta(days=atras) for atras in range(DIAS_DE_LA_GRAFICA - 1, -1, -1)]


def minutos_por_dia(tabla: pd.DataFrame, hoy: date) -> Grafica:
    """RF59: agrupa las sesiones por fecha de inicio (zona horaria de RNT11), suma los segundos de cada día,
    los pasa a minutos y completa con 0 los días sin práctica. Regresa las 7 fechas y los 7 valores."""
    fechas = fechas_de_la_grafica(hoy)
    sumas: dict[date, int] = {}
    sesiones = 0
    if not tabla.empty:
        con_fecha = tabla.dropna(subset=["inicio"]).assign(dia=lambda t: t["inicio"].dt.date)
        en_la_ventana = con_fecha[con_fecha["dia"].isin(fechas)]
        sesiones = int(len(en_la_ventana))
        sumas = {dia: int(segundos) for dia, segundos in en_la_ventana.groupby("dia")["duracion_segundos"].sum().items()}
    return Grafica(
        fechas=fechas,
        etiquetas=[etiqueta_de_dia(dia) for dia in fechas],
        minutos=[sumas.get(dia, 0) // 60 for dia in fechas],
        sesiones=sesiones,
    )


# ------------------------------------------------------------------ RF60: páginas del historial
def total_de_paginas(cantidad: int) -> int:
    """Siempre hay al menos una página, aunque no haya sesiones."""
    return max(1, -(-cantidad // SESIONES_POR_PAGINA))


def pagina_pedida(texto: Any, total: int) -> int:
    """Página que se muestra según `?pagina=` de la dirección.

    Sin número (o con algo que no es un número entero) se muestra la primera. Si el número no existe (cero, negativo
    o mayor que el total) se muestra la última página (RF60, flujo alternativo 2).
    """
    texto = str(texto if texto is not None else "").strip()
    if not re.fullmatch(r"-?[0-9]+", texto):            # solo cifras ASCII: «٣» o «1.5» no son un número de página
        return 1
    if len(texto) > 18:                                  # un número descomunal tampoco existe
        return total
    numero = int(texto)
    return numero if 1 <= numero <= total else total
