/* ChordVault - JavaScript común a todas las pantallas.
 *
 *  - Tema oscuro (RF11)
 *  - Menú del encabezado
 *  - Ojo para ver u ocultar la contraseña mientras se escribe
 *  - Validación de formularios en el navegador (RNT08.2): el servidor siempre vuelve a validar
 *  - Botón «Volver» (RF01)
 *  - Evita el doble envío de un formulario
 *  - window.CV: funciones que usan los demás scripts (token CSRF, POST en JSON, avisos)
 */
(function () {
  'use strict';

  /* ------------------------------------------------------------------ utilidades */
  function csrf() {
    var meta = document.querySelector('meta[name="csrf"]');
    return meta ? meta.getAttribute('content') : '';
  }

  /** Muestra un aviso arriba de la pantalla (role="status" o role="alert", RNT08.4).
   *  Con `idZona` lo muestra en otra zona de la pantalla (por ejemplo, dentro de un panel) sin mover el scroll. */
  function avisar(texto, tipo, idZona) {
    var zona = document.getElementById(idZona || 'zona-avisos');
    if (!zona) { return; }
    var caja = document.createElement('div');
    caja.className = 'aviso aviso-' + (tipo || 'exito');
    caja.setAttribute('role', tipo === 'error' ? 'alert' : 'status');
    caja.textContent = texto;
    zona.innerHTML = '';
    zona.appendChild(caja);
    if (!idZona) { caja.scrollIntoView({ block: 'nearest' }); }
  }

  /** POST con token CSRF; regresa una promesa con el JSON de la respuesta (más `estado` HTTP). */
  function postJSON(url, datos) {
    var cuerpo = new URLSearchParams();
    Object.keys(datos || {}).forEach(function (clave) { cuerpo.append(clave, datos[clave]); });
    cuerpo.set('csrf', csrf());
    return fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
      body: cuerpo
    }).then(function (respuesta) {
      return respuesta.json().then(function (json) {
        json.estado = respuesta.status;
        return json;
      }, function () {
        return { ok: false, estado: respuesta.status, mensaje: '' };
      });
    });
  }

  /** GET que regresa JSON. */
  function getJSON(url) {
    return fetch(url, {
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' }
    }).then(function (respuesta) {
      return respuesta.json().then(function (json) {
        json.estado = respuesta.status;
        json.redirigida = respuesta.redirected;      // true si la sesión venció y el servidor mandó a /login
        return json;
      }, function () {
        return { ok: false, estado: respuesta.status, redirigida: respuesta.redirected };
      });
    });
  }

  window.CV = { csrf: csrf, avisar: avisar, postJSON: postJSON, getJSON: getJSON };

  /* ------------------------------------------------------------------ tema oscuro (RF11) */
  function iniciarTema() {
    var interruptor = document.querySelector('[data-interruptor-tema]');
    if (!interruptor) { return; }
    interruptor.addEventListener('change', function () {
      var tema = interruptor.checked ? 'oscuro' : 'claro';
      document.documentElement.setAttribute('data-tema', tema);   // cambia al instante
      postJSON('/cambiar_tema', { tema: tema }).then(function (r) {
        if (!r.ok) { avisar('No se pudo guardar tu preferencia de tema', 'error'); }
      }, function () {
        avisar('No se pudo guardar tu preferencia de tema', 'error');
      });
    });
  }

  /* ------------------------------------------------------------------ menú del encabezado */
  function iniciarMenu() {
    var menu = document.getElementById('menu-usuario');
    if (!menu) { return; }
    document.addEventListener('click', function (evento) {
      if (menu.open && !menu.contains(evento.target)) { menu.open = false; }
    });
    document.addEventListener('keydown', function (evento) {
      if (evento.key === 'Escape' && menu.open) {
        menu.open = false;
        var resumen = menu.querySelector('summary');
        if (resumen) { resumen.focus(); }
      }
    });
  }

  /* ------------------------------------------------------------------ ojo de la contraseña */
  /** Muestra u oculta el texto de una contraseña y deja el botón (aria-pressed) y su nombre al día. */
  function verClave(campo, boton, visible) {
    var inicio = null;
    var fin = null;
    try { inicio = campo.selectionStart; fin = campo.selectionEnd; } catch (e) { /* sin selección */ }
    campo.type = visible ? 'text' : 'password';
    boton.setAttribute('aria-pressed', visible ? 'true' : 'false');
    boton.setAttribute('aria-label', visible ? 'Ocultar contraseña' : 'Mostrar contraseña');
    if (inicio !== null) {
      try { campo.setSelectionRange(inicio, fin); } catch (e) { /* el navegador no deja mover el cursor */ }
    }
  }

  function iniciarVerClave() {
    var botones = Array.prototype.slice.call(document.querySelectorAll('[data-ver-clave]'));
    if (!botones.length) { return; }

    function ocultarTodas() {
      botones.forEach(function (boton) {
        var campo = document.getElementById(boton.getAttribute('data-ver-clave'));
        if (campo && campo.type !== 'password') { verClave(campo, boton, false); }
      });
    }

    botones.forEach(function (boton) {
      var campo = document.getElementById(boton.getAttribute('data-ver-clave'));
      if (!campo) { return; }
      boton.hidden = false;                       // sin JavaScript no hay con qué mostrarla: el botón queda oculto
      var teniaFoco = false;
      // Con el dedo o el ratón, el botón no le quita el cursor al campo: se sigue escribiendo con el teclado abierto.
      // Con el teclado (Tab, Enter, Espacio) el foco se queda en el botón, que anuncia su nuevo estado.
      boton.addEventListener('pointerdown', function () { teniaFoco = document.activeElement === campo; });
      boton.addEventListener('mousedown', function (evento) { evento.preventDefault(); });
      boton.addEventListener('click', function () {
        verClave(campo, boton, campo.type === 'password');
        if (teniaFoco && document.activeElement !== campo) { campo.focus({ preventScroll: true }); }
        teniaFoco = false;
      });
    });

    // Al enviar (si todo está bien) y al salir de la pantalla, las contraseñas vuelven a ocultarse
    document.addEventListener('submit', function (evento) { if (!evento.defaultPrevented) { ocultarTodas(); } }, true);
    window.addEventListener('pagehide', ocultarTodas);
  }

  /* ------------------------------------------------------------------ validación (RNT08) */
  var CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  function esCasilla(campo) { return campo.type === 'checkbox' || campo.type === 'radio'; }

  /** Una contraseña sigue siendo contraseña aunque el ojo la esté mostrando (entonces su type es «text»). */
  function esClave(campo) { return campo.type === 'password' || campo.hasAttribute('data-clave'); }

  /** Regresa el mensaje de error del campo, o '' si es válido. */
  function revisarCampo(campo) {
    if (campo.disabled || campo.type === 'hidden' || campo.type === 'file' || campo.type === 'submit') { return ''; }
    var mensaje = campo.getAttribute('data-msg') || 'Revisa este campo';
    var valor = campo.value || '';
    if (!esCasilla(campo) && !esClave(campo)) { valor = valor.trim(); }   // RNT08.6

    if (campo.required) {
      if (esCasilla(campo) ? !campo.checked : valor === '') { return mensaje; }
    }
    if (!esCasilla(campo) && valor === '') { return ''; }   // campo opcional vacío

    var regla = campo.getAttribute('data-regla') || '';
    if (regla === 'correo') {
      if (!CORREO.test(valor) || valor.length > 254) { return mensaje; }
    } else if (regla === 'password') {
      if (valor.length < 8 || valor.length > 64 || !/\p{L}/u.test(valor) || !/[0-9]/.test(valor)) { return mensaje; }
    } else if (regla === 'marcada') {
      if (!campo.checked) { return mensaje; }
    } else if (regla.indexOf('texto:') === 0) {
      var limites = regla.slice(6).split('-');
      if (valor.length < parseInt(limites[0], 10) || valor.length > parseInt(limites[1], 10)) { return mensaje; }
    } else if (regla.indexOf('entero:') === 0) {
      var rango = regla.slice(7).split('-');
      var numero = parseInt(valor, 10);
      if (!/^-?[0-9]+$/.test(valor) || numero < parseInt(rango[0], 10) || numero > parseInt(rango[1], 10)) { return mensaje; }
    } else if (regla.indexOf('igual:') === 0) {
      var otro = document.querySelector(regla.slice(6));
      if (otro && otro.value !== campo.value) { return mensaje; }
    } else if (regla.indexOf('distinta:') === 0) {
      var otro2 = document.querySelector(regla.slice(9));
      if (otro2 && otro2.value === campo.value) { return mensaje; }
    }

    var max = parseInt(campo.getAttribute('maxlength'), 10);
    if (!isNaN(max) && valor.length > max) { return mensaje; }
    return '';
  }

  function mostrarError(campo, mensaje) {
    var salida = document.getElementById('err-' + campo.id);
    if (salida) { salida.textContent = mensaje; }
    if (mensaje) { campo.setAttribute('aria-invalid', 'true'); } else { campo.removeAttribute('aria-invalid'); }
  }

  function iniciarValidacion() {
    document.addEventListener('submit', function (evento) {
      var formulario = evento.target;
      if (!(formulario instanceof HTMLFormElement) || !formulario.hasAttribute('data-validar')) { return; }
      var primero = null;
      Array.prototype.forEach.call(formulario.elements, function (campo) {
        if (!campo.name || campo.type === 'submit' || campo.type === 'button') { return; }
        var mensaje = revisarCampo(campo);
        mostrarError(campo, mensaje);
        if (mensaje && !primero) { primero = campo; }
      });
      if (primero) {
        evento.preventDefault();
        primero.focus();
        return;
      }
      // Sin errores: se quitan los espacios sobrantes de los campos de texto (la contraseña no se toca)
      Array.prototype.forEach.call(formulario.elements, function (campo) {
        if (campo.value && !esClave(campo) &&
            (campo.type === 'text' || campo.type === 'email' || campo.tagName === 'TEXTAREA')) {
          campo.value = campo.value.trim();
        }
      });
    }, true);

    // Al corregir un campo marcado como inválido, el mensaje desaparece en cuanto queda bien
    function recomprobar(evento) {
      var campo = evento.target;
      if (campo && campo.getAttribute && campo.getAttribute('aria-invalid') === 'true' && campo.form &&
          campo.form.hasAttribute('data-validar')) {
        mostrarError(campo, revisarCampo(campo));
      }
    }
    document.addEventListener('input', recomprobar);
    document.addEventListener('change', recomprobar);
  }

  /* ------------------------------------------------------------------ botón «Volver» (RF01) */
  function iniciarVolver() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-volver]'), function (enlace) {
      enlace.addEventListener('click', function (evento) {
        var hayAnterior = false;
        try {
          hayAnterior = history.length > 1 && document.referrer &&
            new URL(document.referrer).origin === window.location.origin;
        } catch (e) { hayAnterior = false; }
        if (hayAnterior) {
          evento.preventDefault();
          history.back();
        }
      });
    });
  }

  /* ------------------------------------------------------------------ evitar doble envío */
  function iniciarDobleEnvio() {
    document.addEventListener('submit', function (evento) {
      var formulario = evento.target;
      if (evento.defaultPrevented || !(formulario instanceof HTMLFormElement) ||
          formulario.hasAttribute('data-sin-bloqueo')) { return; }
      formulario.setAttribute('aria-busy', 'true');
      window.setTimeout(function () {
        Array.prototype.forEach.call(formulario.querySelectorAll('button[type="submit"], input[type="submit"]'),
          function (boton) {
            boton.disabled = true;
            var textoEnvio = boton.getAttribute('data-texto-envio');      // por ejemplo «Subiendo...» (RF12.3)
            if (textoEnvio && boton.tagName === 'BUTTON') {
              boton.setAttribute('data-texto-original', boton.textContent);
              boton.textContent = textoEnvio;
            }
          });
      }, 0);
    });
    // Si el usuario regresa con «Atrás», los botones deben volver a funcionar
    window.addEventListener('pageshow', function (evento) {
      if (!evento.persisted) { return; }
      Array.prototype.forEach.call(document.querySelectorAll('form[aria-busy]'), function (formulario) {
        formulario.removeAttribute('aria-busy');
        Array.prototype.forEach.call(formulario.querySelectorAll('[type="submit"]'), function (boton) {
          boton.disabled = false;
          var original = boton.getAttribute('data-texto-original');
          if (original) { boton.textContent = original; boton.removeAttribute('data-texto-original'); }
        });
      });
    });
  }

  iniciarTema();
  iniciarMenu();
  iniciarValidacion();
  iniciarVerClave();          // después de la validación: así sabe si el envío se detuvo
  iniciarVolver();
  iniciarDobleEnvio();
})();
