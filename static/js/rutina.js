/* ChordVault - Detalle de una rutina: bloques, días, meta e inicio de sesión (RF46 a RF49 y RF51).
 *
 * Todo ocurre sin recargar la página: el servidor responde JSON con la lista ya armada (HTML escapado por
 * la plantilla) y este script la pone en su lugar. La validación del servidor es la que decide; aquí se
 * repiten las mismas reglas solo para avisar sin esperar la respuesta (RNT08).
 */
(function () {
  'use strict';

  var raiz = document.getElementById('rutina-app');
  if (!raiz || !window.CV) { return; }

  var MSG_RED = 'Revisa tu conexión e inténtalo de nuevo';
  var MAX_BLOQUES = parseInt(raiz.getAttribute('data-max-bloques'), 10) || 20;
  var MAX_NOMBRE = 60;
  var MAX_META = 150;

  function $(id) { return document.getElementById(id); }

  var listaBloques = $('lista-bloques');
  var duracionTotal = $('duracion-total');
  var botonAgregar = $('btn-agregar-bloque');
  var formBloque = $('form-bloque');
  var botonCancelarBloque = $('btn-cancelar-bloque');
  var listaDias = $('lista-dias-rutina');
  var formDia = $('form-dia');
  var formMeta = $('form-meta');
  var botonIniciar = $('btn-iniciar');
  var dialogo = $('dialogo-borrar-bloque');
  var dialogoTexto = $('dialogo-texto');
  var dialogoConfirmar = $('dialogo-confirmar');
  var dialogoCancelar = $('dialogo-cancelar');

  if (!listaBloques || !duracionTotal || !botonAgregar || !formBloque || !listaDias || !formDia || !formMeta ||
      !botonIniciar || !dialogo) { return; }

  var bloquePorBorrar = null;

  /* ------------------------------------------------------------------ utilidades */
  function aviso(zona, texto, tipo) { window.CV.avisar(texto, tipo, zona); }

  /** Cuenta caracteres como el servidor (Python cuenta letras, no pares de UTF-16). */
  function largo(texto) { return Array.from(texto).length; }

  /** Muestra (o borra) el mensaje bajo un campo. */
  function ponerError(idCampo, mensaje) {
    var campo = $(idCampo);
    var salida = $('err-' + idCampo);
    if (salida) { salida.textContent = mensaje || ''; }
    if (campo) {
      if (mensaje) { campo.setAttribute('aria-invalid', 'true'); } else { campo.removeAttribute('aria-invalid'); }
    }
  }

  /** «1 h 15 min» o «45 min», igual que el servidor (RNT11). */
  function textoMinutos(minutos) {
    var horas = Math.floor(minutos / 60);
    return horas ? horas + ' h ' + (minutos % 60) + ' min' : minutos + ' min';
  }

  function abrirDialogo() {
    if (typeof dialogo.showModal === 'function') { dialogo.showModal(); } else { dialogo.setAttribute('open', ''); }
    dialogoCancelar.focus();                                   // lo más seguro es que el foco empiece en «Cancelar»
  }

  function cerrarDialogo() {
    if (typeof dialogo.close === 'function') { dialogo.close(); } else { dialogo.removeAttribute('open'); }
    bloquePorBorrar = null;
  }

  function mensajeVacio(clase, texto) {
    var parrafo = document.createElement('p');
    parrafo.className = clase;
    parrafo.textContent = texto;
    return parrafo;
  }

  /* ------------------------------------------------------------------ bloques (RF46 y RF47) */
  /** El botón «Iniciar sesión de práctica» solo sirve si la rutina tiene al menos un bloque (RF52, alt. 1). */
  function actualizarInicio(total) {
    var activo = total > 0;
    botonIniciar.disabled = !activo;
    if (activo) { botonIniciar.removeAttribute('aria-disabled'); } else { botonIniciar.setAttribute('aria-disabled', 'true'); }
    botonIniciar.textContent = botonIniciar.getAttribute(activo ? 'data-texto-activo' : 'data-texto-inactivo');
  }

  /** Pone la lista y la duración total al día con lo que respondió el servidor. */
  function aplicarBloques(respuesta) {
    listaBloques.innerHTML = respuesta.html;                   // HTML ya escapado por el servidor
    duracionTotal.textContent = respuesta.duracion_total;
    actualizarInicio(respuesta.total_bloques);
  }

  /** Si el bloque ya no existe en el servidor (RF47, alt. 1) se quita de la pantalla y se recalcula el total. */
  function quitarBloqueDePantalla(fila) {
    if (fila && fila.parentNode) { fila.parentNode.removeChild(fila); }
    var filas = listaBloques.querySelectorAll('.fila-bloque');
    var minutos = 0;
    Array.prototype.forEach.call(filas, function (f) { minutos += parseInt(f.getAttribute('data-minutos'), 10) || 0; });
    duracionTotal.textContent = textoMinutos(minutos);
    actualizarInicio(filas.length);
    if (!filas.length) {
      listaBloques.innerHTML = '';
      var vacio = mensajeVacio('bloques-vacio', 'Esta rutina aún no tiene bloques. Agrega el primero');
      vacio.id = 'bloques-vacio';
      listaBloques.appendChild(vacio);
    }
  }

  function mostrarErroresBloque(errores) {
    ponerError('nombre', errores.nombre);
    ponerError('duracion', errores.duracion);
    if (errores.general) { aviso('avisos-bloques', errores.general, 'error'); } else { $('avisos-bloques').innerHTML = ''; }
    var primero = errores.nombre ? $('nombre') : (errores.duracion ? $('duracion') : null);
    if (primero) { primero.focus(); }
  }

  function validarBloque(nombre, duracion) {
    var errores = {};
    if (nombre === '') {
      errores.nombre = 'El nombre del bloque es obligatorio';
    } else if (largo(nombre) > MAX_NOMBRE) {
      errores.nombre = 'El nombre no puede tener más de ' + MAX_NOMBRE + ' caracteres';
    }
    var numero = /^[0-9]{1,9}$/.test(duracion) ? parseInt(duracion, 10) : null;
    if (numero === null || numero < 1 || numero > 120) {
      errores.duracion = 'La duración debe ser un número entero de 1 a 120 minutos';
    }
    if (listaBloques.querySelectorAll('.fila-bloque').length >= MAX_BLOQUES) {
      errores.general = 'Una rutina puede tener hasta ' + MAX_BLOQUES + ' bloques';
    }
    return errores;
  }

  function abrirFormularioBloque() {
    formBloque.hidden = false;
    botonAgregar.setAttribute('aria-expanded', 'true');
    $('nombre').focus();
  }

  function cerrarFormularioBloque(devolverFoco) {
    formBloque.hidden = true;
    formBloque.reset();
    mostrarErroresBloque({});
    botonAgregar.setAttribute('aria-expanded', 'false');
    if (devolverFoco) { botonAgregar.focus(); }
  }

  function agregarBloque(evento) {
    evento.preventDefault();
    var datos = { nombre: $('nombre').value.trim(), duracion: $('duracion').value.trim() };
    var errores = validarBloque(datos.nombre, datos.duracion);
    mostrarErroresBloque(errores);
    if (Object.keys(errores).length) { return; }              // RF46, alt. 4: el formulario sigue abierto con lo escrito

    var enviar = formBloque.querySelector('button[type="submit"]');
    enviar.disabled = true;
    window.CV.postJSON(raiz.getAttribute('data-url-agregar-bloque'), datos).then(function (r) {
      enviar.disabled = false;
      if (r.ok) {
        aplicarBloques(r);
        formBloque.reset();                                    // el formulario queda abierto para agregar el siguiente
        mostrarErroresBloque({});
        aviso('avisos-bloques', r.mensaje || 'Bloque agregado', 'exito');
      } else if (r.errores) {
        mostrarErroresBloque(r.errores);                       // el servidor vio algo que el navegador no
      } else {
        aviso('avisos-bloques', r.mensaje || MSG_RED, 'error');
      }
    }, function () {
      enviar.disabled = false;
      aviso('avisos-bloques', 'No se pudo agregar el bloque. ' + MSG_RED, 'error');
    });
  }

  /** RF47.2: diálogo de confirmación (RNT10). */
  function pedirConfirmacion(fila) {
    bloquePorBorrar = {
      fila: fila,
      token: fila.getAttribute('data-token'),
      nombre: fila.getAttribute('data-nombre'),
      minutos: fila.getAttribute('data-minutos')
    };
    dialogoTexto.textContent = 'Se eliminará el bloque «' + bloquePorBorrar.nombre + '» (' + bloquePorBorrar.minutos +
      ' min). Esta acción no se puede deshacer';
    abrirDialogo();
  }

  function eliminarBloque() {
    if (!bloquePorBorrar) { return; }
    var pendiente = bloquePorBorrar;
    dialogoConfirmar.disabled = true;
    window.CV.postJSON('/borrar_bloque/' + encodeURIComponent(pendiente.token), {}).then(function (r) {
      dialogoConfirmar.disabled = false;
      cerrarDialogo();
      if (r.ok) {
        aplicarBloques(r);
        aviso('avisos-bloques', r.mensaje || 'Bloque eliminado', 'exito');
      } else if (r.estado === 404) {                           // RF47, alt. 1: ya no existe; se actualiza la lista
        aviso('avisos-bloques', 'No encontrado', 'error');
        quitarBloqueDePantalla(pendiente.fila);
      } else {
        aviso('avisos-bloques', r.mensaje || MSG_RED, 'error');
      }
      botonAgregar.focus();
    }, function () {
      dialogoConfirmar.disabled = false;
      cerrarDialogo();
      aviso('avisos-bloques', 'No se pudo eliminar el bloque. ' + MSG_RED, 'error');
    });
  }

  function iniciarBloques() {
    botonAgregar.addEventListener('click', function () {
      if (formBloque.hidden) { abrirFormularioBloque(); } else { cerrarFormularioBloque(true); }
    });
    botonCancelarBloque.addEventListener('click', function () { cerrarFormularioBloque(true); });
    formBloque.addEventListener('submit', agregarBloque);
    listaBloques.addEventListener('click', function (evento) {
      var boton = evento.target.closest ? evento.target.closest('[data-borrar-bloque]') : null;
      if (boton) { pedirConfirmacion(boton.closest('.fila-bloque')); }
    });
    dialogoConfirmar.addEventListener('click', eliminarBloque);
    dialogoCancelar.addEventListener('click', cerrarDialogo);
    dialogo.addEventListener('close', function () { bloquePorBorrar = null; });
    ['nombre', 'duracion'].forEach(function (id) {
      $(id).addEventListener('input', function () { ponerError(id, ''); });
    });
  }

  /* ------------------------------------------------------------------ días (RF48 y RF49) */
  function aplicarDias(respuesta) {
    listaDias.innerHTML = respuesta.html;                      // HTML ya escapado por el servidor
  }

  function asignarDia(evento) {
    evento.preventDefault();
    var selector = $('dia_semana');
    if (selector.value === '') {                               // RF48, alt. 1
      ponerError('dia_semana', 'Selecciona un día');
      selector.focus();
      return;
    }
    ponerError('dia_semana', '');
    var enviar = formDia.querySelector('button[type="submit"]');
    enviar.disabled = true;
    window.CV.postJSON(raiz.getAttribute('data-url-asignar-dia'), { dia_semana: selector.value }).then(function (r) {
      enviar.disabled = false;
      if (r.ok) {
        aplicarDias(r);
        selector.value = '';
        aviso('avisos-dias', r.mensaje, 'exito');
      } else if (r.errores && r.errores.dia_semana) {
        ponerError('dia_semana', r.errores.dia_semana);        // por ejemplo «Esta rutina ya está asignada a ese día»
        selector.focus();
      } else {
        aviso('avisos-dias', r.mensaje || MSG_RED, 'error');
      }
    }, function () {
      enviar.disabled = false;
      aviso('avisos-dias', 'No se pudo asignar el día. ' + MSG_RED, 'error');
    });
  }

  /** Si la asignación ya no existe en el servidor (RF49, alt. 1) se quita la etiqueta de la pantalla. */
  function quitarDiaDePantalla(etiqueta) {
    if (etiqueta && etiqueta.parentNode) { etiqueta.parentNode.removeChild(etiqueta); }
    if (!listaDias.querySelectorAll('.etiqueta-dia').length) {
      listaDias.innerHTML = '';
      var vacio = mensajeVacio('dias-vacio', 'Esta rutina aún no está asignada a ningún día');
      vacio.id = 'dias-vacio';
      listaDias.appendChild(vacio);
    }
  }

  function quitarDia(etiqueta) {
    var boton = etiqueta.querySelector('[data-quitar-dia]');
    boton.disabled = true;
    window.CV.postJSON('/quitar_dia/' + encodeURIComponent(etiqueta.getAttribute('data-token')), {}).then(function (r) {
      if (r.ok) {
        aplicarDias(r);
        aviso('avisos-dias', r.mensaje || 'Día quitado', 'exito');
      } else if (r.estado === 404) {
        aviso('avisos-dias', 'No encontrado', 'error');
        quitarDiaDePantalla(etiqueta);
      } else {
        boton.disabled = false;
        aviso('avisos-dias', r.mensaje || MSG_RED, 'error');
      }
      $('dia_semana').focus();
    }, function () {
      boton.disabled = false;
      aviso('avisos-dias', 'No se pudo quitar el día. ' + MSG_RED, 'error');
    });
  }

  function iniciarDias() {
    formDia.addEventListener('submit', asignarDia);
    $('dia_semana').addEventListener('change', function () { ponerError('dia_semana', ''); });
    listaDias.addEventListener('click', function (evento) {
      var boton = evento.target.closest ? evento.target.closest('[data-quitar-dia]') : null;
      if (boton) { quitarDia(boton.closest('.etiqueta-dia')); }
    });
  }

  /* ------------------------------------------------------------------ meta de la sesión (RF51) */
  function guardarMeta(evento) {
    evento.preventDefault();
    var campo = $('meta');
    var meta = campo.value.trim();
    var error = '';
    if (meta === '') {
      error = 'Escribe una meta para guardarla';
    } else if (largo(meta) > MAX_META) {
      error = 'La meta no puede tener más de ' + MAX_META + ' caracteres';
    }
    ponerError('meta', error);
    if (error) { campo.focus(); return; }                      // RF51, alt. 3: no se guarda nada

    var enviar = formMeta.querySelector('button[type="submit"]');
    enviar.disabled = true;
    window.CV.postJSON(raiz.getAttribute('data-url-meta'), { meta: meta }).then(function (r) {
      enviar.disabled = false;
      if (r.ok) {
        campo.value = r.meta || meta;
        aviso('avisos-sesion', r.mensaje || 'Meta guardada', 'exito');
      } else if (r.errores && r.errores.meta) {
        ponerError('meta', r.errores.meta);
        campo.focus();
      } else {
        aviso('avisos-sesion', r.mensaje || MSG_RED, 'error');
      }
    }, function () {
      enviar.disabled = false;
      aviso('avisos-sesion', 'No se pudo guardar la meta. ' + MSG_RED, 'error');
    });
  }

  function iniciarMeta() {
    formMeta.addEventListener('submit', guardarMeta);
    $('meta').addEventListener('input', function () { ponerError('meta', ''); });
  }

  /* ------------------------------------------------------------------ arranque */
  iniciarBloques();
  iniciarDias();
  iniciarMeta();
})();
