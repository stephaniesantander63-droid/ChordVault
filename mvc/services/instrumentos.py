"""Instrumentos que transcribe ChordVault: guitarra y piano.

Cada instrumento tiene un perfil con todo lo que cambia de uno a otro en la conversión:

  * el registro de notas que se anotan (lo demás es ruido o armónicos y se descarta),
  * cuántas notas pueden sonar a la vez,
  * la banda de frecuencias que se conserva al separarlo del resto de la canción,
  * el sonido y el nombre de la pista del archivo MIDI,
  * qué pista pedirle a Demucs (la red que separa instrumentos, opcional),
  * y cómo se escribe la partitura: guitarra en un pentagrama con clave de sol (suena una octava más grave de lo
    que se escribe) y piano en pentagrama doble (clave de sol para la mano derecha, de fa para la izquierda).

La cuenta guarda el instrumento en `usuarios.instrumento` («Guitarra» o «Piano»). Cualquier otro valor (cuentas
de versiones anteriores) se trata como guitarra.
"""
from dataclasses import dataclass

DIVISION_PIANO = 60              # do central: de aquí hacia arriba va en la clave de sol; abajo, en la de fa


@dataclass(frozen=True)
class Perfil:
    nombre: str                  # como se guarda en usuarios.instrumento y se muestra
    clave: str                   # como se guarda en el JSON de la partitura
    pista: str                   # nombre de la pista del MIDI
    programa: int                # General MIDI (0 = piano de cola, 25 = guitarra de cuerdas de acero)
    nota_minima: int             # altura MIDI de la nota más grave que se anota
    nota_maxima: int             # y de la más aguda
    max_voces: int               # notas que pueden sonar al mismo tiempo
    banda_minima_hz: float       # banda que se conserva al separar el instrumento del resto
    banda_maxima_hz: float
    pista_demucs: str            # fuente de htdemucs_6s: «guitar» o «piano»
    frecuencia_minima: float     # límites que se le piden a Basic Pitch
    frecuencia_maxima: float
    pentagrama_doble: bool       # True: clave de sol y de fa a la vez (piano)


GUITARRA = Perfil(
    nombre="Guitarra", clave="guitarra", pista="Guitarra", programa=25,
    nota_minima=40, nota_maxima=88,                 # mi 2 (82 Hz) a mi 6 (1319 Hz)
    max_voces=6,                                    # las seis cuerdas
    banda_minima_hz=70.0, banda_maxima_hz=5000.0, pista_demucs="guitar",
    frecuencia_minima=75.0, frecuencia_maxima=1400.0, pentagrama_doble=False)

PIANO = Perfil(
    nombre="Piano", clave="piano", pista="Piano", programa=0,
    nota_minima=36, nota_maxima=96,                 # do 2 (65 Hz) a do 7 (2093 Hz)
    max_voces=10,                                   # los diez dedos
    banda_minima_hz=55.0, banda_maxima_hz=5000.0, pista_demucs="piano",
    frecuencia_minima=60.0, frecuencia_maxima=2200.0, pentagrama_doble=True)

PERFILES: dict[str, Perfil] = {GUITARRA.nombre: GUITARRA, PIANO.nombre: PIANO}
INSTRUMENTOS: tuple[str, ...] = tuple(PERFILES)               # ("Guitarra", "Piano")
POR_OMISION = GUITARRA.nombre

_POR_CLAVE = {p.clave: p for p in PERFILES.values()}


def perfil_de(nombre: object) -> Perfil:
    """Perfil del instrumento de una cuenta. Un valor desconocido, vacío o de otra versión da la guitarra."""
    texto = str(nombre or "").strip()
    for perfil in PERFILES.values():
        if perfil.nombre.lower() == texto.lower():
            return perfil
    return GUITARRA


def perfil_por_clave(clave: object) -> Perfil | None:
    """Perfil a partir del `instrumento` que trae el JSON de una partitura («guitarra» o «piano»)."""
    return _POR_CLAVE.get(str(clave or ""))
