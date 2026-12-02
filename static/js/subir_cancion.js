/* ChordVault - Pantalla «Subir canción» (RF12, RF13 y RF14).
 *
 * Revisa el archivo en el navegador para avisar de inmediato. Es solo una ayuda: el servidor siempre
 * vuelve a validar la extensión, el contenido y el tamaño real.
 */
(function () {
  'use strict';

  var formulario = document.getElementById('formulario-subir');
  var campo = document.getElementById('archivo');
  if (!formulario || !campo) { return; }

  var salida = document.getElementById('err-archivo');
  var MAX_BYTES = parseInt(campo.getAttribute('data-max-bytes'), 10) || 20971520;
  var MENSAJE_TAMANO = 'El archivo supera el límite de 20 MB';
  var MENSAJE_FORMATO = 'El archivo debe ser un MP3 válido (.mp3)';
  var MENSAJE_VACIO = 'El archivo está vacío';
  var MENSAJE_FALTA = 'Selecciona un archivo MP3';

  function mostrar(mensaje) {
    if (salida) { salida.textContent = mensaje; }
    if (mensaje) { campo.setAttribute('aria-invalid', 'true'); } else { campo.removeAttribute('aria-invalid'); }
  }

  /** Regresa el mensaje de error del archivo seleccionado, o '' si todo está bien. */
  function revisar() {
    var archivo = campo.files && campo.files[0];
    if (!archivo) { return MENSAJE_FALTA; }
    if (!/\.mp3$/i.test(archivo.name)) { return MENSAJE_FORMATO; }              // RF13.1
    if (archivo.size === 0) { return MENSAJE_VACIO; }
    if (archivo.size > MAX_BYTES) { return MENSAJE_TAMANO; }                    // RF14.1: archivo.size contra 20 971 520 bytes
    return '';
  }

  campo.addEventListener('change', function () {
    var archivo = campo.files && campo.files[0];
    var aviso = document.getElementById('reseleccionar');
    if (archivo && aviso) { aviso.hidden = true; }
    // Al seleccionar el archivo solo se muestra algo si hay un problema (RF14.1)
    mostrar(archivo ? revisar() : '');
  });

  formulario.addEventListener('submit', function (evento) {
    var mensaje = revisar();
    mostrar(mensaje);
    if (mensaje) {
      evento.preventDefault();          // RF14: el formulario no se envía y no se sube nada
      if (!document.querySelector('[aria-invalid="true"]:not(#archivo)')) { campo.focus(); }
    }
  });
})();
