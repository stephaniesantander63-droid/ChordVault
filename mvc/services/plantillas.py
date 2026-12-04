"""Motor de plantillas de web.py (Templetor) y las funciones que pueden usar las vistas.

`render` arma páginas completas con el diseño `mvc/views/template.html`.
`parcial` arma fragmentos sin diseño (mvc/views/parciales/) para campos de formulario y para
las listas que se actualizan sin recargar la página.
"""
import html
import json
from typing import Any
from urllib.parse import quote

import web

import config
from mvc.services import avisos, catalogos, formato, instrumentos, seguridad, sesion


def contexto() -> web.Storage:
    """Datos que necesita el diseño en cada página; se calculan una sola vez por petición."""
    if "cv_contexto" in web.ctx:
        return web.ctx.cv_contexto
    datos = sesion.datos()
    autenticado = bool(datos.get("uid"))
    aviso = avisos.tomar()
    contexto_pagina = web.Storage(
        autenticado=autenticado,
        tema=datos.get("tema", "claro") if autenticado else "claro",
        aviso=aviso,
        aviso_rol="alert" if aviso and aviso["tipo"] == "error" else "status",
    )
    web.ctx.cv_contexto = contexto_pagina
    return contexto_pagina


def instrumento_de(perfil: Any) -> str:
    """Instrumento de una cuenta tal como se muestra: «Guitarra» o «Piano» (cuentas viejas: «Guitarra»)."""
    valor = perfil.get("instrumento") if hasattr(perfil, "get") else perfil
    return instrumentos.perfil_de(valor).nombre


def csrf_input() -> str:
    """Campo oculto con el token CSRF de la sesión (RNT06). Se imprime con $:csrf_input()."""
    return f'<input type="hidden" name="csrf" value="{html.escape(sesion.token_csrf(), quote=True)}">'


def token_csrf() -> str:
    return sesion.token_csrf()


def a_json(valor: Any) -> str:
    """JSON para un atributo data-*: Templetor escapa las comillas al imprimirlo."""
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def etiqueta_estado(estado: str) -> tuple[str, str]:
    """(texto, clase) de la etiqueta de estado de una canción (RF19)."""
    return catalogos.ETIQUETA_ESTADO.get(estado, ("Error", "error"))


def en_proceso(estado: str) -> bool:
    return estado in ("pendiente", "convirtiendo_midi", "generando_partitura")


def plural(cantidad: int, singular: str, plural_: str) -> str:
    """«1 canción» / «12 canciones»."""
    return f"{cantidad} {singular if cantidad == 1 else plural_}"


# ---------------------------------------------------------------- navegación (RNT09.5)
# (clave, texto, ruta). La clave coincide con `$var seccion:` de cada página.
NAVEGACION: tuple[tuple[str, str, str], ...] = (
    ("inicio", "Inicio", "/index"),
    ("repertorio", "Repertorio", "/repertorio"),
    ("practica", "Práctica", "/rutinas"),
    ("estadisticas", "Estadísticas", "/estadisticas"),
)

# Íconos de 24x24 (trazo, sin relleno). Siempre decorativos: el texto va al lado (aria-hidden).
_ICONOS: dict[str, str] = {
    "inicio": '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/>',
    "repertorio": '<path d="M9 18V6l11-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    "practica": '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 1.5"/><path d="M9.5 2.5h5"/>',
    "estadisticas": '<path d="M4 20V11"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M2.5 20.5h19"/>',
    "menu": '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/>',
    "mas": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "cuenta": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-8 8-8s8 3.6 8 8"/>',
    "buscar": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "editar": '<path d="M4 20h4L19 9l-4-4L4 16v4Z"/><path d="m13.5 6.5 4 4"/>',
    "borrar": '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    "play": '<path d="M7 4.5v15l12-7.5-12-7.5Z"/>',
    "pausa": '<path d="M8 4.5v15"/><path d="M16 4.5v15"/>',
    "adelantar": '<path d="m5 5 7 7-7 7"/><path d="m13 5 7 7-7 7"/>',
    "retroceder": '<path d="m19 5-7 7 7 7"/><path d="m11 5-7 7 7 7"/>',
    "volver": '<path d="M15 5 8 12l7 7"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "derecha": '<path d="m9 5 7 7-7 7"/>',
    "arriba": '<path d="m6 15 6-6 6 6"/>',
    "abajo": '<path d="m6 9 6 6 6-6"/>',
    "subir": '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M5 20h14"/>',
    "nota": '<path d="M5 4h14v16H5z"/><path d="M8.5 9h7"/><path d="M8.5 13h7"/><path d="M8.5 17h4"/>',
    "ojo": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "ojo_tachado": '<path d="M3 3l18 18"/><path d="M10.6 5.1A9.7 9.7 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.2"/>'
                   '<path d="M6.6 6.7C3.9 8.4 2 12 2 12s3.6 7 10 7c1.5 0 2.9-.4 4.1-.9"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
}


def icono(nombre: str, clase: str = "icono") -> str:
    """SVG decorativo en línea. Se imprime con $:icono('inicio')."""
    trazos = _ICONOS.get(nombre, "")
    return (f'<svg class="{clase}" viewBox="0 0 24 24" width="24" height="24" fill="none" '
            f'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true" focusable="false">{trazos}</svg>')


# ---------------------------------------------------------------- tonalidades
# Los tonos se ordenan como en un tratado de armonía: por el círculo de quintas (C, G, D, A, E, B, F♯, C♯, A♭... hasta F),
# primero los mayores y luego los menores. Do mayor y La menor comparten lugar (son relativos), igual que Sol mayor y Mi menor.
_NOTAS_BASE: dict[str, int] = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _analizar_tono(tono: Any) -> tuple[int, bool] | None:
    """(nota 0 a 11, es_menor) de un tono como «F#m», o None si no es un tono del catálogo."""
    if not isinstance(tono, str) or tono not in catalogos.TONOS:
        return None
    base = tono[0]
    nota = _NOTAS_BASE[base] + (1 if "#" in tono else 0)
    return nota % 12, tono.endswith("m")


def posicion_quintas(tono: Any) -> int | None:
    """Lugar del tono en el círculo de quintas: C y Am = 0, G y Em = 1, D y Bm = 2... F y Dm = 11."""
    datos = _analizar_tono(tono)
    if datos is None:
        return None
    nota, menor = datos
    return ((nota + (3 if menor else 0)) * 7) % 12


def es_tono_menor(tono: Any) -> bool:
    datos = _analizar_tono(tono)
    return bool(datos and datos[1])


def texto_tono(tono: Any) -> str:
    """El tono como se escribe en una partitura: «F#m» se ve «F♯m»."""
    return str(tono or "").replace("#", "\u266f")


def nombre_tono(tono: Any) -> str:
    """Nombre para lectores de pantalla: «F#m» se lee «F sostenido menor»."""
    datos = _analizar_tono(tono)
    if datos is None:
        return str(tono or "")
    sostenido = " sostenido" if "#" in str(tono) else ""
    return f"{tono[0]}{sostenido} {'menor' if datos[1] else 'mayor'}"


def nombre_escrito(tono: Any) -> str:
    """Nombre del tono para leerlo en pantalla: «F#m» se ve «F♯ menor» y «C» se ve «C mayor»."""
    datos = _analizar_tono(tono)
    if datos is None:
        return texto_tono(tono)
    alteracion = "\u266f" if "#" in str(tono) else ""
    return f"{tono[0]}{alteracion} {'menor' if datos[1] else 'mayor'}"


def tonalidades(cantidades: dict[str, int]) -> list[dict[str, Any]]:
    """Las tonalidades en que el usuario tiene canciones, en orden de quintas (mayores y luego menores), cada una con
    cuántas canciones tiene y el enlace al repertorio ya filtrado.

    `cantidades` es {tono: número de canciones}; los tonos sin canciones y lo que no sea un tono del catálogo no salen.
    """
    filas = []
    for tono in catalogos.TONOS:
        cantidad = int(cantidades.get(tono, 0))
        if cantidad <= 0:
            continue
        filas.append({
            "tono": tono,
            "texto": texto_tono(tono),
            "nombre": nombre_escrito(tono),
            "menor": es_tono_menor(tono),
            "cantidad": cantidad,
            "ruta": "/repertorio?tono=" + quote(tono, safe=""),
            "posicion": posicion_quintas(tono),
        })
    filas.sort(key=lambda fila: (fila["menor"], fila["posicion"]))
    return filas


# La marca: cinco líneas de pentagrama y una negra. Las líneas toman el color del texto (currentColor) y la nota el del
# naranja, así la marca cambia con el encabezado y con el tema claro y oscuro (clases .logo-pauta y .logo-nota del CSS).
_LOGO_INTERIOR = (
    '<path class="logo-pauta" d="M3 9.5h26M3 14h26M3 18.5h26M3 23h26M3 27.5h26"/>'
    '<g class="logo-nota"><ellipse cx="12.6" cy="20.75" rx="3.8" ry="2.6" transform="rotate(-20 12.6 20.75)"/>'
    '<path d="M16.3 20.3V5"/></g>'
)


def logo(clase: str = "logo") -> str:
    """Marca de ChordVault en línea (decorativa: el nombre va en texto al lado). Se imprime con $:logo('logo')."""
    return (f'<svg class="{clase}" viewBox="0 0 32 32" aria-hidden="true" focusable="false">'
            f'{_LOGO_INTERIOR}</svg>')


def aviso_disponible() -> bool:
    """True si el texto del Aviso de Privacidad (RF01) existe y se puede leer."""
    archivo = config.RAIZ / "mvc" / "views" / "aviso_privacidad.html"
    try:
        return archivo.is_file() and archivo.stat().st_size > 0
    except OSError:
        return False


_versiones_estaticas: dict[str, str] = {}


def estatico(ruta: str) -> str:
    """URL de un archivo de /static con ?v=<fecha de modificación>, para que el celular no use
    un CSS o JS viejo guardado en la caché cuando se actualiza el código."""
    if ruta not in _versiones_estaticas:
        try:
            marca = int((config.RAIZ / "static" / ruta).stat().st_mtime)
        except OSError:
            marca = 0
        _versiones_estaticas[ruta] = f"/static/{ruta}?v={marca}"
    return _versiones_estaticas[ruta]


GLOBALES: dict[str, Any] = {
    # Templetor solo permite unas pocas funciones de Python; estas se agregan porque las vistas las usan
    "str": str,
    "sorted": sorted,
    "sum": sum,
    "zip": zip,
    "icono": icono,
    "logo": logo,
    "texto_tono": texto_tono,
    "nombre_tono": nombre_tono,
    "es_tono_menor": es_tono_menor,
    "estatico": estatico,
    "NAVEGACION": NAVEGACION,
    "contexto": contexto,
    "csrf_input": csrf_input,
    "token_csrf": token_csrf,
    "a_json": a_json,
    "generar_hash": seguridad.generar_hash,
    "fecha": formato.fecha,
    "hora": formato.hora,
    "fecha_hora": formato.fecha_hora,
    "dur_cancion": formato.duracion_cancion,
    "dur_practica": formato.duracion_practica,
    "minutos_texto": formato.minutos_texto,
    "cronometro": formato.cronometro,
    "etiqueta_estado": etiqueta_estado,
    "en_proceso": en_proceso,
    "plural": plural,
    "GENEROS": catalogos.GENEROS,
    "TONOS": catalogos.TONOS,
    "INSTRUMENTOS": catalogos.INSTRUMENTOS,
    "instrumento_de": instrumento_de,
    "TIPOS_SECCION": catalogos.TIPOS_SECCION,
    "DIAS": catalogos.DIAS,
    "DIAS_CORTOS": catalogos.DIAS_CORTOS,
    "MAX_MB": config.MAX_MB,
    "MAX_BYTES": config.MAX_BYTES,
    "MAX_BLOQUES": catalogos.MAX_BLOQUES_POR_RUTINA,
}

_CARPETA_VISTAS = str(config.RAIZ / "mvc" / "views")

# Páginas completas (con el diseño template.html)
render = web.template.render(_CARPETA_VISTAS, base="template", globals=GLOBALES)

# Fragmentos sin diseño: campos de formulario y listas que se refrescan con JavaScript
parcial = web.template.render(_CARPETA_VISTAS + "/parciales", globals=GLOBALES)
GLOBALES["parcial"] = parcial
