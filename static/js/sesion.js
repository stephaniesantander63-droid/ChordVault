/* ChordVault - Sesión de práctica: cronómetro, bloques, notas y cierre (RF52 a RF55).
 *
 * Cronómetro (RF52): un setInterval de 1000 ms calcula «ahora - hora de inicio». La hora de inicio la entrega
 * el servidor, y también su hora actual: con esas dos se corrige el reloj del celular, así que el tiempo que
 * se ve es el real aunque el reloj del dispositivo esté adelantado o atrasado, y al volver a abrir la pantalla
 * muestra el tiempo real transcurrido. El servidor es el que calcula la duración final (RF55).
 */
(function () {
  'use strict';

  var raiz = document.getElementById('sesion-app');
  if (!raiz || !window.CV) { return; }

  var INTERVALO_MS = 1000;
  var MAX_NOTA = 1000;
  var MSG_AVANCE = 'No se pudo guardar el avance. Inténtalo de nuevo';
  var MSG_SESION = 'No se pudo guardar la sesión. Inténtalo de nuevo';
  var MSG_NOTA = 'No se pudo guardar la nota. Inténtalo de nuevo';

  function $(id) { return document.getElementById(id); }

  var pantalla = $('cronometro');
  var activa = $('sesion-activa');
  var resumen = $('sesion-resumen');
  var lista = $('lista-bloques-sesion');                       // no existe si la rutina ya no tiene bloques
  var contador = $('contador-bloques');
  var notas = $('notas');
  var contadorNotas = $('contador-notas');
  var botonNota = $('btn-guardar-nota');
  var botonFinalizar = $('btn-finalizar');
  var dialogo = $('dialogo-finalizar');
  var dialogoTexto = $('dialogo-texto');
  var dialogoConfirmar = $('dialogo-confirmar');
  var dialogoCancelar = $('dialogo-cancelar');

  if (!pantalla || !activa || !resumen || !contador || !notas || !botonNota || !botonFinalizar || !dialogo) { return; }

  var URL_COMPLETAR = raiz.getAttribute('data-url-completar');
  var URL_NOTA = raiz.getAttribute('data-url-nota');
  var URL_FINALIZAR = raiz.getAttribute('data-url-finalizar');

  /* ------------------------------------------------------------------ cronómetro (RF52) */
  var inicio = parseInt(raiz.getAttribute('data-inicio'), 10);          // hora de inicio (servidor), en ms
  var ahoraServidor = parseInt(raiz.getAttribute('data-ahora'), 10);    // hora del servidor al abrir la pantalla
  var desfase = ahoraServidor - Date.now();                             // lo que se adelanta o atrasa el reloj del celular
  var temporizador = null;
  var corriendo = false;

  function dos(numero) { return (numero < 10 ? '0' : '') + numero; }

  /** «MM:SS», y «H:MM:SS» a partir de una hora (RNT11). */
  function formatear(total) {
    var horas = Math.floor(total / 3600);
    var minutos = Math.floor((total % 3600) / 60);
    var segundos = total % 60;
    return (horas ? horas + ':' + dos(minutos) : dos(minutos)) + ':' + dos(segundos);
  }

  function segundosTranscurridos() {
    return Math.max(0, Math.floor((Date.now() + desfase - inicio) / 1000));
  }

  function actualizarCronometro() {
    pantalla.textContent = formatear(segundosTranscurridos());
  }

  function iniciarCronometro() {
    if (isNaN(inicio) || isNaN(ahoraServidor)) { return; }              // sin datos del servidor se deja el tiempo escrito en la página
    corriendo = true;
    actualizarCronometro();
    temporizador = window.setInterval(actualizarCronometro, INTERVALO_MS);
    // Un navegador puede frenar el temporizador de una pestaña oculta: al volver se corrige al instante
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden && corriendo) { actualizarCronometro(); }
    });
  }

  function detenerCronometro() {
    corriendo = false;
    window.clearInterval(temporizador);
  }

  /* ------------------------------------------------------------------ utilidades */
  function aviso(zona, texto, tipo) { window.CV.avisar(texto, tipo, zona); }

  function abrirDialogo() {
    if (typeof dialogo.showModal === 'function') { dialogo.showModal(); } else { dialogo.setAttribute('open', ''); }
    dialogoCancelar.focus();
  }

  function cerrarDialogo() {
    if (typeof dialogo.close === 'function') { dialogo.close(); } else { dialogo.removeAttribute('open'); }
  }

  /** La sesión ya no está en curso (por ejemplo, se finalizó en otra pestaña): nada se puede cambiar (RF53 y RF54, alt.). */
  function bloquearEdicion(mensaje) {
    if (lista) {
      Array.prototype.forEach.call(lista.querySelectorAll('input[type="checkbox"]'), function (casilla) {
        casilla.disabled = true;
      });
    }
    notas.disabled = true;
    botonNota.disabled = true;
    aviso('avisos-sesion', mensaje || 'La sesión ya no está en curso', 'error');
  }

  /* ------------------------------------------------------------------ bloques (RF53) */
  function marcarFila(casilla, marcada) {
    var fila = casilla.closest('.bloque-sesion');
    if (fila) {
      fila.classList.toggle('bloque-hecho', marcada);                   // tachado
      var marca = fila.querySelector('.bloque-marca');                  // «✓»
      if (marca) { marca.hidden = !marcada; }
    }
  }

  function textoContador(completados, totales) {
    return completados + ' de ' + totales + (totales === 1 ? ' bloque' : ' bloques');
  }

  function contarDesdePantalla() {
    var casillas = lista ? lista.querySelectorAll('input[type="checkbox"]') : [];
    var marcadas = 0;
    Array.prototype.forEach.call(casillas, function (casilla) { if (casilla.checked) { marcadas += 1; } });
    return textoContador(marcadas, casillas.length);
  }

  function cambiarBloque(casilla) {
    var nueva = casilla.checked;
    marcarFila(casilla, nueva);                                         // se ve al instante...
    contador.textContent = contarDesdePantalla();
    casilla.disabled = true;                                            // ...y mientras se guarda no se puede volver a tocar

    function deshacer() {                                               // RF53, alt. 2: la casilla regresa a su estado anterior
      casilla.checked = !nueva;
      marcarFila(casilla, !nueva);
      contador.textContent = contarDesdePantalla();
      aviso('avisos-sesion', MSG_AVANCE, 'error');
    }
    function liberar() {
      if (!casilla.hasAttribute('data-bloqueada')) { casilla.disabled = false; casilla.focus(); }
    }

    window.CV.postJSON(URL_COMPLETAR, { bloque: casilla.getAttribute('data-token'), completado: nueva ? 1 : 0 })
      .then(function (r) {
        if (r.ok) {
          marcarFila(casilla, r.completado);
          casilla.checked = r.completado;
          contador.textContent = r.contador;
          $('avisos-sesion').innerHTML = '';
        } else if (r.estado === 409) {
          casilla.checked = !nueva;
          marcarFila(casilla, !nueva);
          contador.textContent = contarDesdePantalla();
          casilla.setAttribute('data-bloqueada', '');
          bloquearEdicion(r.mensaje);
        } else {
          deshacer();
        }
        liberar();
      }, function () {
        deshacer();
        liberar();
      });
  }

  function iniciarBloques() {
    if (!lista) { return; }
    lista.addEventListener('change', function (evento) {
      var casilla = evento.target;
      if (casilla && casilla.matches && casilla.matches('input[type="checkbox"][data-token]')) { cambiarBloque(casilla); }
    });
  }

  /* ------------------------------------------------------------------ notas (RF54) */
  function largo(texto) { return Array.from(texto).length; }       // igual que el servidor: letras, no pares de UTF-16

  function actualizarContadorNotas() {
    var cantidad = largo(notas.value);
    contadorNotas.textContent = cantidad + '/' + MAX_NOTA;
    contadorNotas.classList.toggle('contador-excedido', cantidad > MAX_NOTA);
  }

  function errorDeNota(texto) {
    var salida = $('err-notas');
    if (salida) { salida.textContent = texto || ''; }
    if (texto) { notas.setAttribute('aria-invalid', 'true'); } else { notas.removeAttribute('aria-invalid'); }
  }

  function guardarNota() {
    var nota = notas.value.trim();
    var error = '';
    if (nota === '') {
      error = 'Escribe una nota para guardarla';
    } else if (largo(nota) > MAX_NOTA) {
      error = 'La nota no puede tener más de ' + MAX_NOTA + ' caracteres';
    }
    errorDeNota(error);
    if (error) { notas.focus(); return; }                              // RF54, alt. 1 y 2: no se guarda nada

    botonNota.disabled = true;
    window.CV.postJSON(URL_NOTA, { nota: nota }).then(function (r) {
      botonNota.disabled = false;
      if (r.ok) {
        aviso('avisos-nota', r.mensaje || 'Nota guardada', 'exito');
      } else if (r.errores && r.errores.nota) {
        errorDeNota(r.errores.nota);
        notas.focus();
      } else if (r.estado === 409) {
        bloquearEdicion(r.mensaje);
      } else {
        aviso('avisos-nota', r.mensaje || MSG_NOTA, 'error');
      }
    }, function () {
      botonNota.disabled = false;
      aviso('avisos-nota', MSG_NOTA, 'error');
    });
  }

  function iniciarNotas() {
    actualizarContadorNotas();
    notas.addEventListener('input', function () {
      actualizarContadorNotas();
      errorDeNota('');
    });
    botonNota.addEventListener('click', guardarNota);
  }

  /* ------------------------------------------------------------------ finalizar (RF55) */
  function pedirConfirmacion() {
    dialogoTexto.textContent = '¿Finalizar la sesión? Se guardarán ' + formatear(segundosTranscurridos()) + ' de práctica';
    abrirDialogo();
  }

  function mostrarResumen(html) {
    detenerCronometro();                                               // solo cuando el servidor ya confirmó
    cerrarDialogo();
    resumen.innerHTML = html;                                          // HTML ya escapado por el servidor
    activa.hidden = true;
    resumen.hidden = false;
    resumen.focus();
    window.scrollTo(0, 0);
  }

  function finalizar() {
    dialogoConfirmar.disabled = true;
    window.CV.postJSON(URL_FINALIZAR, {}).then(function (r) {
      dialogoConfirmar.disabled = false;
      if (r.ok && r.html) {
        mostrarResumen(r.html);
      } else {
        cerrarDialogo();                                               // el cronómetro sigue corriendo (RF55, alt. 2)
        aviso('avisos-sesion', r.codigo ? r.mensaje : MSG_SESION, 'error');
      }
    }, function () {
      dialogoConfirmar.disabled = false;
      cerrarDialogo();
      aviso('avisos-sesion', MSG_SESION, 'error');
    });
  }

  function iniciarFinalizar() {
    botonFinalizar.addEventListener('click', pedirConfirmacion);
    dialogoConfirmar.addEventListener('click', finalizar);
    dialogoCancelar.addEventListener('click', cerrarDialogo);
  }

  /* ------------------------------------------------------------------ arranque */
  iniciarCronometro();
  iniciarBloques();
  iniciarNotas();
  iniciarFinalizar();
})();
