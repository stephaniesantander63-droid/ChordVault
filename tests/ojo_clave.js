/* Prueba del ojito de la contraseña (static/js/script.js) con un documento de mentira.
 *
 * No necesita navegador ni librerías: solo Node. La corre tests/test_diseno.py (y se salta sola si no hay Node).
 *   node tests/ojo_clave.js static/js/script.js
 * Termina con código 0 si todo se cumple; si no, Node muestra la comprobación que falló.
 */
'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

class HTMLFormElement {}

let activo = null;               // el elemento que tiene el foco (document.activeElement)

class Elemento {
  constructor(etiqueta, atributos, valor) {
    this.tagName = etiqueta.toUpperCase();
    this.atributos = Object.assign({}, atributos);
    this.value = valor || '';
    this.textContent = '';
    this.disabled = false;
    this.checked = false;
    this.selectionStart = this.value.length;
    this.selectionEnd = this.value.length;
    this.manejadores = {};
  }
  get id() { return this.atributos.id || ''; }
  get name() { return this.atributos.name || ''; }
  get type() { return this.atributos.type || (this.tagName === 'BUTTON' ? 'submit' : 'text'); }
  set type(valor) { this.atributos.type = valor; }
  get required() { return 'required' in this.atributos; }
  get hidden() { return 'hidden' in this.atributos; }
  set hidden(valor) { if (valor) { this.atributos.hidden = ''; } else { delete this.atributos.hidden; } }
  getAttribute(nombre) { return nombre in this.atributos ? this.atributos[nombre] : null; }
  setAttribute(nombre, valor) { this.atributos[nombre] = String(valor); }
  removeAttribute(nombre) { delete this.atributos[nombre]; }
  hasAttribute(nombre) { return nombre in this.atributos; }
  focus() { activo = this; }
  setSelectionRange(inicio, fin) { this.selectionStart = inicio; this.selectionEnd = fin; }
  addEventListener(tipo, funcion) { (this.manejadores[tipo] = this.manejadores[tipo] || []).push(funcion); }
  disparar(tipo) {
    const evento = { target: this, defaultPrevented: false, preventDefault: function () { this.defaultPrevented = true; } };
    (this.manejadores[tipo] || []).forEach(function (f) { f(evento); });
    return evento;
  }
  click() { this.disparar('click'); }
  /** Un toque o clic con el dedo o el ratón: pointerdown, mousedown (que mueve el foco al botón si nadie lo impide) y click.
   *  Con `ignoraPrevent` se imita un navegador que mueve el foco aunque el script lo haya impedido. */
  tocar(ignoraPrevent) {
    this.disparar('pointerdown');
    const bajar = this.disparar('mousedown');
    if (!bajar.defaultPrevented || ignoraPrevent) { activo = this; }
    this.disparar('click');
  }
  /** Activarlo con el teclado: el foco ya está en el botón y solo llega el click. */
  teclear() { activo = this; this.disparar('click'); }
}

class Formulario extends HTMLFormElement {
  constructor(campos) {
    super();
    this.elements = campos;
    this.atributos = { 'data-validar': '' };
    campos.forEach((campo) => { campo.form = this; });
  }
  hasAttribute(nombre) { return nombre in this.atributos; }
  setAttribute(nombre, valor) { this.atributos[nombre] = String(valor); }
  querySelectorAll() { return []; }
}

/** Arma una pantalla de inicio de sesión: correo, contraseña con su ojito y los mensajes de error. */
function pantalla(archivo, valores) {
  const correo = new Elemento('input', { id: 'correo', name: 'correo', type: 'email', required: '', 'data-regla': 'correo', 'data-msg': 'Escribe tu correo' }, valores.correo);
  const clave = new Elemento('input', { id: 'password', name: 'password', type: 'password', 'data-clave': '', required: '', 'data-msg': 'Escribe tu contraseña' }, valores.clave);
  const ojo = new Elemento('button', { type: 'button', 'data-ver-clave': 'password', 'aria-pressed': 'false', 'aria-label': 'Mostrar contraseña', hidden: '' });
  const formulario = new Formulario([correo, clave]);
  const porId = { correo, password: clave, 'err-correo': new Elemento('p', {}), 'err-password': new Elemento('p', {}) };
  const manejadores = {};
  const ventana = { manejadores: {}, setTimeout: function () { return 0; } };
  ventana.addEventListener = function (tipo, f) { (ventana.manejadores[tipo] = ventana.manejadores[tipo] || []).push(f); };
  activo = null;
  const documento = {
    get activeElement() { return activo; },
    documentElement: { setAttribute: function () {} },
    querySelector: function (selector) { return selector.charAt(0) === '#' ? porId[selector.slice(1)] || null : null; },
    querySelectorAll: function (selector) { return selector === '[data-ver-clave]' ? [ojo] : []; },
    getElementById: function (id) { return porId[id] || null; },
    addEventListener: function (tipo, f) { (manejadores[tipo] = manejadores[tipo] || []).push(f); },
  };
  vm.runInNewContext(fs.readFileSync(archivo, 'utf8'), {
    document: documento, window: ventana, HTMLFormElement: HTMLFormElement, history: { length: 1 },
    URL: URL, URLSearchParams: URLSearchParams, fetch: function () { throw new Error('sin red'); },
  });

  function enviar() {            // el navegador manda «submit»; si algún script lo detiene, defaultPrevented queda en true
    const evento = { target: formulario, defaultPrevented: false, preventDefault: function () { this.defaultPrevented = true; } };
    (manejadores.submit || []).forEach(function (f) { f(evento); });
    return evento;
  }
  return { correo, clave, ojo, enviar, errores: porId, ventana: ventana };
}

const ARCHIVO = process.argv[2] || 'static/js/script.js';
const VALIDO = { correo: 'ana@correo.com', clave: 'Clave1234' };

// 1. Sin JavaScript el botón no aparece (de nada serviría); al cargar el script se muestra.
{
  const ojo = new Elemento('button', { 'data-ver-clave': 'password', hidden: '' });
  assert.strictEqual(ojo.hidden, true);
  const p = pantalla(ARCHIVO, VALIDO);
  assert.strictEqual(p.ojo.hidden, false, 'script.js debe mostrar el ojito');
  assert.strictEqual(p.clave.type, 'password', 'la contraseña empieza oculta');
}

// 2. Un toque muestra el texto, otro lo vuelve a ocultar; el botón avisa su estado a los lectores de pantalla.
{
  const p = pantalla(ARCHIVO, VALIDO);
  p.clave.setSelectionRange(3, 5);
  p.ojo.click();
  assert.strictEqual(p.clave.type, 'text');
  assert.strictEqual(p.ojo.getAttribute('aria-pressed'), 'true');
  assert.strictEqual(p.ojo.getAttribute('aria-label'), 'Ocultar contraseña');
  assert.deepStrictEqual([p.clave.selectionStart, p.clave.selectionEnd], [3, 5], 'no se mueve el cursor');
  assert.strictEqual(p.clave.value, VALIDO.clave, 'mostrar la contraseña no la cambia');
  p.ojo.click();
  assert.strictEqual(p.clave.type, 'password');
  assert.strictEqual(p.ojo.getAttribute('aria-pressed'), 'false');
  assert.strictEqual(p.ojo.getAttribute('aria-label'), 'Mostrar contraseña');
}

// 2b. Con el dedo o el ratón, el cursor se queda en el campo (se sigue escribiendo con el teclado del celular abierto).
{
  const p = pantalla(ARCHIVO, VALIDO);
  p.clave.focus();
  p.ojo.tocar();
  assert.strictEqual(p.clave.type, 'text');
  assert.strictEqual(activo, p.clave, 'tocar el ojito no le quita el cursor al campo');
  p.ojo.tocar();
  assert.strictEqual(p.clave.type, 'password');
  assert.strictEqual(activo, p.clave);
  // Un navegador que mueve el foco al botón aunque se le pida que no: el script lo regresa al campo
  p.ojo.tocar(true);
  assert.strictEqual(p.clave.type, 'text');
  assert.strictEqual(activo, p.clave, 'si el botón se llevó el foco, regresa al campo');
}

// 2c. Si el campo no tenía el cursor, tocar el ojito no se lo da (no hace saltar el teclado del celular).
{
  const p = pantalla(ARCHIVO, VALIDO);
  p.ojo.tocar();
  assert.strictEqual(p.clave.type, 'text');
  assert.notStrictEqual(activo, p.clave);
}

// 2d. Con el teclado el foco se queda en el botón (así el lector de pantalla anuncia el nuevo estado).
{
  const p = pantalla(ARCHIVO, VALIDO);
  p.clave.focus();
  p.ojo.focus();                       // Tab
  p.ojo.teclear();                     // Enter
  assert.strictEqual(p.clave.type, 'text');
  assert.strictEqual(activo, p.ojo, 'el foco sigue en el botón');
  p.ojo.teclear();                     // Espacio
  assert.strictEqual(p.clave.type, 'password');
  assert.strictEqual(activo, p.ojo);
  assert.strictEqual(p.ojo.getAttribute('aria-pressed'), 'false');
}

// 3. Al enviar el formulario (sin errores) la contraseña vuelve a ocultarse, y sus espacios no se recortan.
{
  const p = pantalla(ARCHIVO, { correo: ' ana@correo.com ', clave: ' Clave 1234 ' });
  p.ojo.click();
  const evento = p.enviar();
  assert.strictEqual(evento.defaultPrevented, false);
  assert.strictEqual(p.clave.type, 'password', 'al enviar, la contraseña deja de verse');
  assert.strictEqual(p.ojo.getAttribute('aria-pressed'), 'false');
  assert.strictEqual(p.clave.value, ' Clave 1234 ', 'la contraseña se envía tal cual, aunque se estuviera mostrando');
  assert.strictEqual(p.correo.value, 'ana@correo.com', 'el correo sí se limpia');
}

// 4. Si el envío se detiene por un error, la contraseña sigue a la vista para corregirla.
{
  const p = pantalla(ARCHIVO, { correo: '', clave: 'Clave1234' });
  p.ojo.click();
  const evento = p.enviar();
  assert.strictEqual(evento.defaultPrevented, true);
  assert.strictEqual(p.errores['err-correo'].textContent, 'Escribe tu correo');
  assert.strictEqual(p.clave.type, 'text');
  assert.strictEqual(p.ojo.getAttribute('aria-pressed'), 'true');
}

// 5. Al salir de la pantalla (o volver con «Atrás» a una página guardada) tampoco se queda a la vista.
{
  const p = pantalla(ARCHIVO, VALIDO);
  p.ojo.click();
  assert.strictEqual(p.clave.type, 'text');
  (p.ventana.manejadores.pagehide || []).forEach(function (f) { f({}); });
  assert.strictEqual(p.clave.type, 'password');
  assert.strictEqual(p.ojo.getAttribute('aria-label'), 'Mostrar contraseña');
}

// 6. Una contraseña es una contraseña aunque se vea: la validación da lo mismo oculta que visible
//    (por ejemplo, no la trata como «texto» para recortarle los espacios).
{
  const espacios = { correo: 'ana@correo.com', clave: '   ' };
  const oculta = pantalla(ARCHIVO, espacios);
  assert.strictEqual(oculta.enviar().defaultPrevented, false, 'tres espacios son una contraseña válida (oculta)');
  const visible = pantalla(ARCHIVO, espacios);
  visible.ojo.click();
  assert.strictEqual(visible.enviar().defaultPrevented, false, 'y lo mismo con la contraseña visible');
  assert.strictEqual(visible.clave.value, '   ');
  const vacia = pantalla(ARCHIVO, { correo: 'ana@correo.com', clave: '' });
  vacia.ojo.click();
  assert.strictEqual(vacia.enviar().defaultPrevented, true, 'vacía sigue siendo un error');
  assert.strictEqual(vacia.errores['err-password'].textContent, 'Escribe tu contraseña');
}

console.log('ojito de la contraseña: todo en orden');
