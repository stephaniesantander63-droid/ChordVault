"""Formato de fechas, horas y duraciones (RNT11).

La base de datos guarda fechas en UTC con formato ISO 8601; la pantalla las muestra
en la zona horaria America/Mexico_City como «DD/MM/AAAA» y «HH:MM» (24 horas).
"""
from datetime import date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

import config


def _zona() -> tzinfo:
    try:
        return ZoneInfo(config.ZONA_HORARIA)
    except Exception:  # noqa: BLE001 - sin base tzdata (Windows sin el paquete tzdata)
        return timezone(timedelta(hours=-6))  # México Central, sin horario de verano desde 2022


ZONA: tzinfo = _zona()


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def ahora_iso() -> str:
    """Fecha y hora actuales en UTC, ISO 8601 (así se guardan en la base)."""
    return ahora_utc().isoformat(timespec="seconds")


def ahora_iso_preciso() -> str:
    """Igual que ahora_iso() pero con milisegundos: el cronómetro de la práctica parte de esta hora (RF52)."""
    return ahora_utc().isoformat(timespec="milliseconds")


def hoy_local() -> date:
    """Fecha de hoy en la zona horaria de RNT11 (no la del servidor): la gráfica de RF59 termina en este día."""
    return ahora_utc().astimezone(ZONA).date()


def dia_de_hoy() -> int:
    """Día de la semana de hoy en la zona horaria de RNT11: 1 = lunes ... 7 = domingo (RF50)."""
    return hoy_local().isoweekday()


def a_datetime(iso: str | None) -> datetime | None:
    """Convierte un texto ISO 8601 en datetime con zona (UTC si el texto no trae zona)."""
    if not iso:
        return None
    try:
        texto = str(iso).strip().replace("Z", "+00:00")
        momento = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def a_local(iso: str | None) -> datetime | None:
    momento = a_datetime(iso)
    return momento.astimezone(ZONA) if momento else None


def fecha(iso: str | None) -> str:
    """«DD/MM/AAAA»"""
    local = a_local(iso)
    return local.strftime("%d/%m/%Y") if local else "—"


def hora(iso: str | None) -> str:
    """«HH:MM» (24 horas)"""
    local = a_local(iso)
    return local.strftime("%H:%M") if local else "—"


def fecha_hora(iso: str | None) -> str:
    """«DD/MM/AAAA HH:MM»"""
    local = a_local(iso)
    return local.strftime("%d/%m/%Y %H:%M") if local else "—"


def duracion_cancion(segundos: float | int | None) -> str:
    """«M:SS», por ejemplo «3:45»."""
    if segundos is None:
        return "—"
    total = max(0, int(round(float(segundos))))
    return f"{total // 60}:{total % 60:02d}"


def minutos_texto(minutos: int) -> str:
    """«H h M min»; menos de una hora, solo «M min»."""
    minutos = max(0, int(minutos))
    horas, resto = divmod(minutos, 60)
    return f"{horas} h {resto} min" if horas else f"{resto} min"


def duracion_practica(segundos: float | int | None, menos_de_un_minuto: bool = False) -> str:
    """Duración de una práctica: «1 h 25 min» o «25 min» (se redondea hacia abajo al minuto).

    Con menos_de_un_minuto=True, una duración menor de 60 s se muestra «menos de 1 min» (historial).
    """
    if segundos is None:
        return "—"
    total = max(0, int(segundos))
    if menos_de_un_minuto and total < 60:
        return "menos de 1 min"
    return minutos_texto(total // 60)


def cronometro(segundos: float | int | None) -> str:
    """«MM:SS», y «H:MM:SS» a partir de una hora."""
    total = max(0, int(segundos or 0))
    horas, resto = divmod(total, 3600)
    minutos, seg = divmod(resto, 60)
    return f"{horas}:{minutos:02d}:{seg:02d}" if horas else f"{minutos:02d}:{seg:02d}"


def minutos_redondeados(segundos: float) -> int:
    """Minuto más cercano (0.5 sube), para el promedio de RF58."""
    return int(float(segundos) / 60 + 0.5)
