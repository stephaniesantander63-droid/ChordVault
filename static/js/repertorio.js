/* ChordVault - Repertorio: búsqueda y filtros sin recargar la página (RF20 a RF23).
 *
 * La búsqueda espera 300 ms después de la última tecla. Los tres filtros actúan al elegir una opción.
 * Cada petición lleva los cuatro valores (texto, artista, género y tono), así la lista siempre muestra
 * las canciones que cumplen todas las condiciones activas. Sin JavaScript, el mismo formulario funciona
 * con el botón «Aplicar» y recarga la pantalla.
 */
(function () {
  'use strict';

  var formulario = document.getElementById('filtros-repertorio');
  var lista = document.getElementById('lista-canciones');
  var contador = document.getElementById('contador-canciones');
  var busqueda = document.getElementById('q');
  if (!formulario || !lista || !contador || !busqueda || !window.CV) { return; }

  var RETARDO_MS = 300;                                   // RF20.2
  var URL_BUSQUEDA = busqueda.getAttribute('data-url') || '/buscar_cancion';
  var selectores = ['artista', 'genero', 'tono'].map(function (id) { return document.getElementById(id); })
    .filter(function (campo) { return campo; });
  var temporizador = null;
  var secuencia = 0;

  /** Los cuatro valores activos como parámetros de la URL. */
  function parametros() {
    var datos = new URLSearchParams();
    datos.set('q', busqueda.value.trim());                // RF20, alt. 2: solo espacios cuenta como vacío
    selectores.forEach(function (campo) { datos.set(campo.name, campo.value); });
    return datos;
  }

  /** Deja la dirección de la barra con los filtros activos, para que al recargar no se pierdan. */
  function actualizarDireccion(datos) {
    var limpios = new URLSearchParams();
    datos.forEach(function (valor, clave) { if (valor) { limpios.set(clave, valor); } });
    var consulta = limpios.toString();
    try { history.replaceState(null, '', '/repertorio' + (consulta ? '?' + consulta : '')); } catch (e) { /* no es grave */ }
  }

  function consultar(url) {
    secuencia += 1;
    var mia = secuencia;
    var datos = parametros();
    lista.setAttribute('aria-busy', 'true');
    return window.CV.getJSON(url + '?' + datos.toString()).then(function (r) {
      if (mia !== secuencia) { return; }                  // llegó tarde: ya hay una consulta más reciente
      lista.setAttribute('aria-busy', 'false');
      if (r.redirigida) { window.location.reload(); return; }
      if (!r.ok) {
        window.CV.avisar(r.mensaje || 'No se pudo actualizar la lista', 'error');
        return;
      }
      lista.innerHTML = r.html;                            // HTML ya escapado por el servidor
      contador.textContent = r.contador;
      actualizarDireccion(datos);
    }, function () {
      if (mia !== secuencia) { return; }
      lista.setAttribute('aria-busy', 'false');
      window.CV.avisar('No se pudo actualizar la lista. Revisa tu conexión', 'error');
    });
  }

  busqueda.addEventListener('input', function () {
    window.clearTimeout(temporizador);
    temporizador = window.setTimeout(function () { consultar(URL_BUSQUEDA); }, RETARDO_MS);
  });

  selectores.forEach(function (campo) {
    campo.addEventListener('change', function () {
      window.clearTimeout(temporizador);
      consultar(campo.getAttribute('data-url'));
    });
  });

  formulario.addEventListener('submit', function (evento) {
    evento.preventDefault();                               // con JavaScript no hace falta recargar
    window.clearTimeout(temporizador);
    consultar(URL_BUSQUEDA);
  });

  // Si el navegador restaura la página con «Atrás», vuelve a pedir la lista con lo que muestran los campos
  window.addEventListener('pageshow', function (evento) {
    if (evento.persisted) { consultar(URL_BUSQUEDA); }
  });
})();
