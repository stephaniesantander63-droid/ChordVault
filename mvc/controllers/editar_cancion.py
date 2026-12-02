"""RF25 - Editar los datos de una canción (ruta /editar_cancion/<id firmado>)."""
from mvc.controllers.comun import (cancion_propia, capturar, formulario, no_encontrado, redirigir, render, texto,
                                   usuario)
from mvc.models.model_lista_canciones import ModelListaCanciones
from mvc.services import validaciones


class EditarCancion:

    @capturar("RF25")
    def GET(self, token):
        cancion = cancion_propia(token)
        valores = {"titulo": cancion["titulo"], "artista": cancion["artista"],
                   "genero": cancion.get("genero") or "", "tono": cancion.get("tono") or ""}
        return render.editar_cancion(cancion, valores, {})

    @capturar("RF25")
    def POST(self, token):
        cancion = cancion_propia(token)
        form = formulario()
        valores = {campo: texto(form, campo) for campo in ("titulo", "artista", "genero", "tono")}
        err = validaciones.validar_cancion(valores["titulo"], valores["artista"], valores["genero"], valores["tono"])
        if err:
            return render.editar_cancion(cancion, valores, err)    # no se modifica la fila y se conserva lo escrito

        # UPDATE lista_canciones SET titulo=?, artista=?, genero=?, tono=? WHERE id_cancion=? AND id_usuario=?;
        actualizada = ModelListaCanciones().actualizarCancion(cancion["id_cancion"], usuario(), valores["titulo"],
                                                              valores["artista"], valores["genero"], valores["tono"])
        if actualizada is None:
            no_encontrado()
        redirigir(f"/ver_cancion/{cancion['token']}", "Canción actualizada correctamente")
