"""Catálogos fijos de la aplicación (RTT03)."""
from mvc.services.instrumentos import INSTRUMENTOS as _INSTRUMENTOS
from mvc.services.instrumentos import POR_OMISION as _INSTRUMENTO_POR_OMISION

GENEROS: list[str] = ["Rock", "Pop", "Balada", "Jazz", "Blues", "Clásica", "Folclor", "Reguetón", "Otro"]

TONOS: list[str] = [
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B",
    "Cm", "C#m", "Dm", "D#m", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "A#m", "Bm",
]

# ChordVault transcribe guitarra y piano. La cuenta elige uno (usuarios.instrumento) y la conversión lo usa.
INSTRUMENTOS: list[str] = list(_INSTRUMENTOS)
INSTRUMENTO_POR_OMISION: str = _INSTRUMENTO_POR_OMISION

TIPOS_SECCION: dict[str, str] = {
    "verso": "Verso",
    "precoro": "Precoro",
    "coro": "Coro",
    "puente": "Puente",
    "solo": "Solo",
    "final": "Final",
}

DIAS: dict[int, str] = {
    1: "Lunes", 2: "Martes", 3: "Miércoles", 4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo",
}
DIAS_CORTOS: dict[int, str] = {1: "Lun", 2: "Mar", 3: "Mié", 4: "Jue", 5: "Vie", 6: "Sáb", 7: "Dom"}

# Estados de conversión (lista_canciones.estado_conversion)
# «sin_audio» es una ficha del repertorio (título, artista, género y tono) que todavía no tiene MP3: se puede
# consultar y editar, y al adjuntarle un MP3 pasa a «pendiente» y sigue el camino normal de conversión.
ESTADOS_CONVERSION: tuple[str, ...] = ("pendiente", "convirtiendo_midi", "generando_partitura", "lista", "error",
                                       "sin_audio")

# RF17: etapa y porcentaje que se muestran para cada estado
AVANCE_CONVERSION: dict[str, tuple[str, int]] = {
    "pendiente": ("En cola...", 10),
    "convirtiendo_midi": ("Separando el instrumento y convirtiendo a notas...", 40),
    "generando_partitura": ("Dibujando la partitura...", 75),
    "lista": ("La partitura está lista", 100),
}

# RF19: etiqueta de estado que se muestra en cada tarjeta
ETIQUETA_ESTADO: dict[str, tuple[str, str]] = {
    "lista": ("Lista", "ok"),
    "pendiente": ("Convirtiendo...", "espera"),
    "convirtiendo_midi": ("Convirtiendo...", "espera"),
    "generando_partitura": ("Convirtiendo...", "espera"),
    "error": ("Error", "error"),
    "sin_audio": ("Sin audio", "info"),
}

MAX_BLOQUES_POR_RUTINA = 20
