"""Datos y reglas de la práctica (Módulo 5): rutinas, bloques, días de la semana y sesiones.

Los controladores de RF41 a RF55 usan estas funciones para no repetir cálculos: la duración total de una
rutina, el texto de los días asignados («Lun, Mié»), el planificador semanal, las validaciones que además
consultan la base de datos (nombre de rutina repetido, máximo de bloques) y el contador de la sesión.
"""
from typing import Any

from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.models.model_rutina_dias import ModelRutinaDias
from mvc.models.model_rutinas import ModelRutinas
from mvc.services import catalogos, formato, validaciones
from mvc.services.plantillas import plural

MSG_NOMBRE_REPETIDO = "Ya tienes una rutina con ese nombre"
MSG_LIMITE_BLOQUES = f"Una rutina puede tener hasta {catalogos.MAX_BLOQUES_POR_RUTINA} bloques"
MSG_DIA_OBLIGATORIO = "Selecciona un día"
MSG_DIA_REPETIDO = "Esta rutina ya está asignada a ese día"
MSG_SESION_TERMINADA = "La sesión ya no está en curso"


# ------------------------------------------------------------------ rutinas y bloques
def minutos_de(bloques: list[dict[str, Any]]) -> int:
    """Duración total de una rutina: la suma de `duracion_minutos` de sus bloques (RF42 y RF43)."""
    return sum(int(bloque["duracion_minutos"]) for bloque in bloques)


def texto_bloques(cantidad: int) -> str:
    """«1 bloque» / «3 bloques» (RF42.3)."""
    return plural(cantidad, "bloque", "bloques")


def texto_dias(dias: list[int]) -> str:
    """Días asignados con su abreviatura, de lunes a domingo: «Lun, Mié» (RF42.3 y RNT11)."""
    ordenados = sorted({d for d in dias if d in catalogos.DIAS_CORTOS})
    return ", ".join(catalogos.DIAS_CORTOS[d] for d in ordenados) if ordenados else "Sin días asignados"


def tarjetas_de_rutinas(id_usuario: int) -> list[dict[str, Any]]:
    """Rutinas del usuario ordenadas por nombre, cada una con su número de bloques, su duración total
    y sus días. Usa una sola consulta de bloques y una de días para todas las rutinas (RF42 y RF50)."""
    rutinas = ModelRutinas().obtenerRutinas(id_usuario)
    ids = [rutina["id_rutina"] for rutina in rutinas]
    bloques_de: dict[int, list[dict[str, Any]]] = {i: [] for i in ids}
    for bloque in ModelBloquesRutina().obtenerBloquesDeRutinas(ids):
        bloques_de.setdefault(bloque["id_rutina"], []).append(bloque)
    dias_de: dict[int, list[int]] = {i: [] for i in ids}
    for fila in ModelRutinaDias().obtenerDiasDeRutinas(ids):
        dias_de.setdefault(fila["id_rutina"], []).append(fila["dia_semana"])

    tarjetas = []
    for rutina in rutinas:
        bloques = bloques_de[rutina["id_rutina"]]
        dias = sorted(dias_de[rutina["id_rutina"]])
        minutos = minutos_de(bloques)
        tarjetas.append({
            **rutina,
            "num_bloques": len(bloques),
            "texto_bloques": texto_bloques(len(bloques)),
            "minutos": minutos,
            "texto_duracion": formato.minutos_texto(minutos),
            "dias": dias,
            "texto_dias": texto_dias(dias),
        })
    return tarjetas


def semana(id_usuario: int) -> tuple[dict[int, list[dict[str, Any]]], bool]:
    """Planificador (RF50): rutinas de cada día, de lunes (1) a domingo (7), ordenadas por nombre.

    Regresa (rutinas por día, si hay alguna rutina asignada a la semana).
    """
    por_dia: dict[int, list[dict[str, Any]]] = {numero: [] for numero in catalogos.DIAS}
    for tarjeta in tarjetas_de_rutinas(id_usuario):
        for dia in tarjeta["dias"]:
            if dia in por_dia:
                por_dia[dia].append(tarjeta)
    return por_dia, any(por_dia.values())


# ------------------------------------------------------------------ validaciones con la base de datos
def errores_de_rutina(id_usuario: int, nombre: str, descripcion: str, excluir_id: int | None = None) -> dict[str, str]:
    """Errores del formulario de una rutina (RF41 y RF44), por campo. Al editar, `excluir_id` evita que la
    propia rutina cuente como «nombre repetido»."""
    errores: dict[str, str] = {}
    if mensaje := validaciones.error_nombre_rutina(nombre):
        errores["nombre"] = mensaje
    elif ModelRutinas().nombreExiste(id_usuario, nombre, excluir_id):
        errores["nombre"] = MSG_NOMBRE_REPETIDO
    if mensaje := validaciones.error_descripcion_rutina(descripcion):
        errores["descripcion"] = mensaje
    return errores


def errores_de_bloque(nombre: str, duracion_texto: str, bloques_actuales: int) -> tuple[int | None, dict[str, str]]:
    """Errores del formulario de un bloque (RF46). Regresa (duración ya convertida a entero, errores).
    El mensaje del límite de 20 bloques no es de un campo: va con la clave «general»."""
    errores: dict[str, str] = {}
    if mensaje := validaciones.error_nombre_bloque(nombre):
        errores["nombre"] = mensaje
    duracion, mensaje = validaciones.error_duracion_bloque(duracion_texto)
    if mensaje:
        errores["duracion"] = mensaje
    if bloques_actuales >= catalogos.MAX_BLOQUES_POR_RUTINA:
        errores["general"] = MSG_LIMITE_BLOQUES
    return duracion, errores


def dia_valido(texto: str) -> int | None:
    """Número de día (1 a 7) escrito en el formulario de RF48, o None si no sirve."""
    numero = validaciones.a_entero(texto)
    return numero if numero in catalogos.DIAS else None


# ------------------------------------------------------------------ sesión de práctica
def contador_bloques(completados: int, totales: int) -> str:
    """«2 de 5 bloques» (RF53.4)."""
    return f"{completados} de {plural(totales, 'bloque', 'bloques')}"


def contar_completados(bloques: list[dict[str, Any]]) -> int:
    return sum(1 for bloque in bloques if bloque.get("completado") == 1)


def segundos_transcurridos(fecha_inicio: str | None, ahora=None) -> int:
    """Segundos entre `fecha_inicio` y ahora (RF52 y RF55); nunca es negativo."""
    inicio = formato.a_datetime(fecha_inicio)
    if inicio is None:
        return 0
    ahora = ahora or formato.ahora_utc()
    return max(0, int((ahora - inicio).total_seconds()))


def milisegundos(fecha_iso: str | None) -> int:
    """Marca de tiempo en milisegundos de una fecha ISO, para que JavaScript calcule el cronómetro."""
    momento = formato.a_datetime(fecha_iso)
    return int(momento.timestamp() * 1000) if momento else 0
