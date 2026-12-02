/* ChordVault - Avance de la conversión (RF17) y aviso cuando falla (RF18).
 *
 * Cada 2 segundos pregunta al servidor en qué etapa va la canción. Cuando queda lista o con error,
 * deja de preguntar. Si 3 consultas seguidas no obtienen respuesta, avisa que se perdió la conexión
 * y sigue intentando cada 2 segundos hasta recibir respuesta.
 */
(function () {
  'use strict';

  var raiz = document.getElementById('conversion');
  if (!raiz || !window.CV) { return; }

  var URL_ESTADO = raiz.getAttribute('data-url');
  var INTERVALO_MS = 2000;
  var FALLOS_PARA_AVISAR = 3;
  var fallos = 0;

  var panelAvance = document.getElementById('panel-avance');
  var panelLista = document.getElementById('panel-lista');
  var panelError = document.getElementById('panel-error');
  var panelNoEncontrado = document.getElementById('panel-no-encontrado');
  var avisoConexion = document.getElementById('aviso-conexion');
  var barra = document.getElementById('barra-avance');
  var etapa = document.getElementById('etapa-avance');
  var porcentaje = document.getElementById('porcentaje-avance');
  var motivo = document.getElementById('motivo-error');

  function mostrar(elemento, visible) { if (elemento) { elemento.hidden = !visible; } }

  function pintarAvance(datos) {
    if (barra) { barra.value = datos.porcentaje; barra.textContent = datos.porcentaje + ' %'; }
    if (etapa) { etapa.textContent = datos.etapa; }
    if (porcentaje) { porcentaje.textContent = datos.porcentaje + ' %'; }
  }

  function mostrarResultado(datos) {
    raiz.setAttribute('data-estado', datos.estado);
    if (datos.estado === 'lista') {                          // RF17.4
      pintarAvance(datos);
      mostrar(panelLista, true);
      var abrir = document.getElementById('abrir-partitura');
      if (abrir) { abrir.focus(); }
    } else if (datos.estado === 'error') {                   // RF18.1 a RF18.3
      mostrar(panelAvance, false);
      if (motivo) { motivo.textContent = datos.mensaje_error || ''; }
      mostrar(panelError, true);
    }
  }

  function programar() { window.setTimeout(consultar, INTERVALO_MS); }

  function consultar() {
    window.CV.getJSON(URL_ESTADO).then(function (datos) {
      if (datos.redirigida) { window.location.reload(); return; }   // la sesión venció: vuelve a /login
      if (datos.estado === 404) {                                    // RF17, alt. 2
        mostrar(panelAvance, false);
        mostrar(avisoConexion, false);
        mostrar(panelNoEncontrado, true);
        return;
      }
      if (!datos.ok) { throw new Error('sin respuesta válida'); }
      fallos = 0;
      mostrar(avisoConexion, false);
      pintarAvance(datos);
      if (datos.estado === 'lista' || datos.estado === 'error') {
        mostrarResultado(datos);                                     // se detienen las consultas
      } else {
        raiz.setAttribute('data-estado', datos.estado);
        programar();
      }
    }).catch(function () {
      fallos += 1;                                                   // RF17, alt. 3
      if (fallos >= FALLOS_PARA_AVISAR) { mostrar(avisoConexion, true); }
      programar();
    });
  }

  var inicial = raiz.getAttribute('data-estado');
  if (inicial !== 'lista' && inicial !== 'error') { programar(); }
})();
