"""RF53 - Marcar un bloque como completado (ruta /completar_bloque/<id firmado de la sesión>).

Solo POST: lo envía sesion.js al marcar o desmarcar una casilla. Campos: `bloque` (id firmado del bloque) y
`completado` («1» o «0»). El avance se guarda en `bloques_rutina.completado` con su fecha y hora.
"""
from mvc.controllers.comun import (capturar, formulario, id_firmado, json_error, json_ok, no_encontrado_json,
                                   sesion_propia, texto, usuario)
from mvc.models.model_bloques_rutina import ModelBloquesRutina
from mvc.services import formato, practica


class CompletarBloque:

    @capturar("RF53", como_json=True)
    def POST(self, token):
        sesion = sesion_propia(token, como_json=True)
        if sesion["estado"] != "en_curso":
            # RF53, alt. 3: el servidor rechaza el cambio y las casillas quedan deshabilitadas
            return json_error(practica.MSG_SESION_TERMINADA, "409 Conflict")

        form = formulario()
        id_bloque = id_firmado(texto(form, "bloque"), como_json=True)
        modelo = ModelBloquesRutina()
        bloque = modelo.buscarBloque(id_bloque, usuario())            # JOIN con rutinas: el bloque debe ser del usuario
        if bloque is None or bloque["id_rutina"] != sesion.get("id_rutina"):
            return no_encontrado_json()                                # tampoco se marcan bloques de otra rutina

        # Desmarcar (completado = 0) borra la fecha; marcar guarda la hora actual (RF53, alt. 1)
        marcar = texto(form, "completado") == "1"
        # UPDATE bloques_rutina SET completado = ?, fecha_completado = ? WHERE id_bloque = ?;
        modelo.marcarCompletado(id_bloque, marcar, formato.ahora_iso() if marcar else None)

        bloques = modelo.obtenerBloques(sesion["id_rutina"])
        completados = practica.contar_completados(bloques)
        return json_ok(
            completado=marcar,
            completados=completados,
            totales=len(bloques),
            contador=practica.contador_bloques(completados, len(bloques)),
        )
