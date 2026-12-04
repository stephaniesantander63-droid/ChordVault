/* ChordVault - Visor de partitura, reproductor, transposición y secciones (RF27 a RF40).
 *
 *  - RF27        dibuja la partitura como SVG con VexFlow a partir de /partitura/<id>
 *  - RF28 a RF35 reproductor sobre el elemento <audio> de HTML5: reproducir, pausar, adelantar y retroceder
 *                5 s, barra de progreso, porcentaje y tiempo; una línea sobre la partitura marca el compás actual.
 *                Mientras suena, todo se mueve en cada cuadro de la pantalla (requestAnimationFrame) y solo con
 *                `transform`, para que avance sin saltos ni trabas incluso en un celular modesto.
 *                La línea de la partitura también se puede arrastrar con el mouse o el dedo (y tocar o hacer clic
 *                sobre la partitura la lleva a ese punto): el audio, la barra y el tiempo la siguen
 *  - Guitarra    las alturas del JSON son las que suenan; se escriben una octava arriba, con el «8» bajo la clave
 *  - Piano       pentagrama doble: la mano derecha en clave de sol (`notas`) y la izquierda en clave de fa
 *                (`notas_graves`), unidas por una llave; el compás, la línea de avance y las secciones abarcan los dos
 *  - RF36 a RF38 panel «Secciones»: crear y eliminar sin recargar la página (los tipos se escriben sobre la partitura)
 *  - RF39, RF40  transposición en la memoria del navegador (el JSON del servidor y el audio no cambian)
 *
 * Los colores salen de las variables de style.css (--partitura-*, --acento): aquí no se escribe ningún color.
 */
(function () {
  'use strict';

  var raiz = document.getElementById('visor-app');
  var contenedor = document.getElementById('partitura');
  var lienzo = null;
  if (!raiz || !contenedor || !window.CV) { return; }

  var MSG_AUDIO = 'No se pudo reproducir el audio. Inténtalo de nuevo';        // RF28, alt. 1
  var MSG_RED = 'Revisa tu conexión e inténtalo de nuevo';
  var SALTO_SEGUNDOS = 5;                                                       // RF30 y RF31
  var LIMITE_TRANSPOSICION = 6;                                                 // RF39 y RF40
  var OCTAVA_GUITARRA = 12;                                                     // semitonos entre lo que suena y lo que se escribe
  var BAJADA_CABEZAL = 14;                                                      // la línea de avance arranca debajo del número del compás (unidades del dibujo)
  var NOMBRES_NOTAS = ['c', 'c#', 'd', 'd#', 'e', 'f', 'f#', 'g', 'g#', 'a', 'a#', 'b'];   // solo sostenidos (RF39.3)
  var SVG_NS = 'http://www.w3.org/2000/svg';

  /* Medidas del dibujo (unidades del SVG). Un renglón = un pentagrama con sus compases. */
  var DISENO = {
    margenX: 10,
    margenLlave: 14,             // espacio extra a la izquierda para la llave del piano
    entrePentagramas: 36,        // piano: separación mínima entre la clave de sol y la de fa
    margenSuperior: 6,
    zonaTexto: 36,               // arriba de cada renglón: tipo de sección y número de compás
    separacionRenglones: 12,
    anchoClave: 46,
    anchoIndicacion: 30,         // «4/4»
    anchoMinimoCompas: 84,
    rellenoCompas: 30,
    anchoCompactoMax: 520        // por debajo de este ancho de pantalla se dibuja un poco más chico
  };

  function $(id) { return document.getElementById(id); }

  var audio = $('audio');
  var botonReproducir = $('btn-reproducir');
  var botonRetroceder = $('btn-retroceder');
  var botonAdelantar = $('btn-adelantar');
  var barra = $('barra-progreso');
  var relleno = $('pista-relleno');                         // parte ya reproducida de la barra (se escala con `transform`)
  var textoPorcentaje = $('porcentaje');
  var textoTiempo = $('tiempo');
  var botonMenos = $('btn-transponer-menos');
  var botonMas = $('btn-transponer-mas');
  var textoTransposicion = $('valor-transposicion');
  var textoAyudaTransposicion = $('ayuda-transposicion');
  var textoEstadoPartitura = $('partitura-estado');
  var bloqueError = $('partitura-error');

  var estado = {
    documento: null,            // JSON del servidor, tal cual (nunca se modifica)
    transposicion: 0,           // semitonos, de -6 a +6
    secciones: [],              // [{token, tipo, etiqueta, compas_inicio, compas_fin}]
    geometria: [],              // por compás: dónde quedó dibujado
    escala: 1,
    capaFondo: null,
    capaSecciones: null,
    resaltado: null,            // rectángulo del compás actual (dentro del SVG; solo cambia al pasar de compás)
    cabezal: null,              // línea de avance: un <div> sobre la partitura que se mueve solo con `transform`
    compasActual: -1,
    anchoDibujado: 0,
    // Reproducción. Se guarda lo último que se escribió en la página para no repetir escrituras en cada cuadro
    valorBarra: -1,
    pasoRelleno: -1,
    porcentaje: -1,
    segundo: -1,
    total: -1,
    cuadro: 0,                  // id del requestAnimationFrame del bucle de reproducción (0 = detenido)
    arrastrando: false,         // hay un dedo o el mouse sobre la barra o sobre la línea de la partitura
    arrastrandoLinea: false,    // el arrastre es de la línea de la partitura (no se desplaza sola mientras tanto)
    ultimoPuntero: '',          // «mouse», «touch» o «pen»: con qué se tocó la partitura por última vez
    objetivo: -1,               // segundo al que apunta la barra mientras se arrastra (-1 = ninguno)
    saltoPendiente: 0           // id del cuadro que moverá el audio: como máximo un salto por cuadro
  };

  function leerJSON(texto, valorPorOmision) {
    try { return JSON.parse(texto || ''); } catch (e) { return valorPorOmision; }
  }

  function crearSVG(nombre, atributos) {
    var elemento = document.createElementNS(SVG_NS, nombre);
    Object.keys(atributos || {}).forEach(function (clave) { elemento.setAttribute(clave, atributos[clave]); });
    return elemento;
  }

  function variableCSS(nombre) {
    return window.getComputedStyle(raiz).getPropertyValue(nombre).trim();
  }

  /* ------------------------------------------------------------------ formato (RNT11) */
  /** «M:SS», por ejemplo 83 -> «1:23». */
  function formatoTiempo(segundos) {
    var total = Math.max(0, Math.floor(segundos || 0));
    var seg = total % 60;
    return Math.floor(total / 60) + ':' + (seg < 10 ? '0' : '') + seg;
  }

  /* ================================================================== PARTITURA (RF27) */
  function mostrarErrorPartitura(error) {
    if (error && window.console) { window.console.error('ChordVault: no se pudo mostrar la partitura', error); }
    raiz.hidden = true;                                   // RF27, alt. 2
    if (bloqueError) { bloqueError.hidden = false; }
  }

  /** Estructura mínima que necesita el dibujo; el servidor ya validó lo demás. */
  function documentoUtil(documento) {
    return documento && Array.isArray(documento.compases) && documento.compases.every(function (c) {
      var correcto = c && Array.isArray(c.notas) && typeof c.inicio_s === 'number' && typeof c.fin_s === 'number';
      return correcto && (documento.instrumento !== 'piano' || Array.isArray(c.notas_graves));
    });
  }

  function cargarPartitura() {
    return fetch(raiz.getAttribute('data-url-partitura'), {
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (respuesta) {
      if (!respuesta.ok) { throw new Error('La partitura respondió ' + respuesta.status); }
      return respuesta.json();
    }).then(function (documento) {
      if (!documentoUtil(documento)) { throw new Error('La estructura de la partitura no es válida'); }
      return documento;
    });
  }

  /* ---------------------------------------------------------------- transposición (RF39, RF40) */
  /** «c/4» + 1 -> «c#/4»; «c/4» - 1 -> «b/3». */
  function transponerClave(clave, semitonos) {
    var partes = clave.split('/');
    var indice = NOMBRES_NOTAS.indexOf(partes[0]);
    var octava = parseInt(partes[1], 10);
    if (indice < 0 || isNaN(octava)) { return clave; }
    var midi = (octava + 1) * 12 + indice + semitonos;
    return NOMBRES_NOTAS[((midi % 12) + 12) % 12] + '/' + (Math.floor(midi / 12) - 1);
  }

  function alturaMidi(clave) {
    var partes = clave.split('/');
    return (parseInt(partes[1], 10) + 1) * 12 + NOMBRES_NOTAS.indexOf(partes[0]);
  }

  /* ---------------------------------------------------------------- notas de VexFlow */
  function crearNota(figura, clave, semitonos) {
    var VF = window.Vex.Flow;
    var esSilencio = /r$/.test(figura.duracion);
    var teclas;
    if (esSilencio) {
      teclas = [clave === 'bass' ? 'd/3' : 'b/4'];          // altura del silencio: centrado en el pentagrama
    } else {
      teclas = figura.claves.map(function (k) { return transponerClave(k, semitonos); })
        .sort(function (a, b) { return alturaMidi(a) - alturaMidi(b); });
    }
    return new VF.StaveNote({
      keys: teclas,
      duration: figura.duracion,
      clef: clave,
      auto_stem: true,
      align_center: figura.duracion === 'wr'                // compás vacío: silencio de redonda al centro
    });
  }

  /** Voz de VexFlow con las notas de una mano (o de la guitarra): figuras, alteraciones y vigas. */
  function prepararVoz(figuras, clave, semitonos) {
    var VF = window.Vex.Flow;
    var lista = figuras.length ? figuras : [{ claves: ['b/4'], duracion: 'wr' }];
    var notas = lista.map(function (figura) { return crearNota(figura, clave, semitonos); });
    var voz = new VF.Voice({ num_beats: 4, beat_value: 4 }).setStrict(false);
    voz.addTickables(notas);
    VF.Accidental.applyAccidentals([voz], 'C');             // sostenidos y becuadros según el compás
    var vigas = VF.Beam.generateBeams(notas);

    // Líneas del pentagrama que tocan las notas (0 = línea de abajo, 4 = la de arriba; fuera son líneas adicionales)
    var lineaMinima = 0;
    var lineaMaxima = 4;
    notas.forEach(function (nota) {
      nota.getKeyProps().forEach(function (propiedades) {
        lineaMinima = Math.min(lineaMinima, propiedades.line);
        lineaMaxima = Math.max(lineaMaxima, propiedades.line);
      });
    });
    return { voz: voz, vigas: vigas, lineaMinima: lineaMinima, lineaMaxima: lineaMaxima };
  }

  /** Voces, vigas y ancho mínimo de un compás (todavía sin dibujar). La guitarra tiene una voz; el piano, dos
   *  (derecha en clave de sol e izquierda en clave de fa) que se formatean juntas para que sus notas queden alineadas. */
  function prepararCompas(compas, clave, semitonos, esPiano) {
    var VF = window.Vex.Flow;
    var agudos = prepararVoz(compas.notas, clave, semitonos);
    var graves = esPiano ? prepararVoz(compas.notas_graves || [], 'bass', semitonos) : null;
    var voces = graves ? [agudos.voz, graves.voz] : [agudos.voz];
    var formateador = new VF.Formatter();
    voces.forEach(function (voz) { formateador.joinVoices([voz]); });
    return {
      voz: agudos.voz,
      vigas: agudos.vigas,
      vozGraves: graves ? graves.voz : null,
      vigasGraves: graves ? graves.vigas : [],
      voces: voces,
      formateador: formateador,
      minimo: formateador.preCalculateMinTotalWidth(voces),
      lineaMinima: agudos.lineaMinima,
      lineaMaxima: agudos.lineaMaxima,
      lineaMinimaGraves: graves ? graves.lineaMinima : 0,
      lineaMaximaGraves: graves ? graves.lineaMaxima : 4
    };
  }

  /* ---------------------------------------------------------------- distribución en renglones */
  /** Reparte los compases en renglones: tantos por renglón como quepan en el ancho (RF27.4). */
  function repartir(preparados, anchoUtil) {
    var renglones = [];
    var indice = 0;
    var total = preparados.length;
    function natural(i, primeroDelRenglon) {
      var base = Math.max(DISENO.anchoMinimoCompas, preparados[i].minimo + DISENO.rellenoCompas);
      if (!primeroDelRenglon) { return base; }
      return base + DISENO.anchoClave + (i === 0 ? DISENO.anchoIndicacion : 0);
    }
    while (indice < total) {
      var renglon = { indices: [], anchos: [], suma: 0, factor: 1 };
      while (indice < total) {
        var primero = renglon.indices.length === 0;
        var ancho = natural(indice, primero);
        if (!primero && renglon.suma + ancho > anchoUtil) { break; }
        renglon.indices.push(indice);
        renglon.anchos.push(ancho);
        renglon.suma += ancho;
        indice += 1;
      }
      renglones.push(renglon);
    }
    // Los renglones llenos se estiran hasta el borde; el último solo si ya está bastante lleno
    renglones.forEach(function (renglon, posicion) {
      var ultimo = posicion === renglones.length - 1;
      if (renglon.suma < anchoUtil && (!ultimo || renglon.suma >= 0.6 * anchoUtil)) {
        renglon.factor = anchoUtil / renglon.suma;
      }
    });
    return renglones;
  }

  /* ---------------------------------------------------------------- dibujo */
  function dibujar(irAlCompasActual) {
    var documento = estado.documento;
    if (!documento) { return; }
    var VF = window.Vex && window.Vex.Flow;
    if (!VF) { throw new Error('VexFlow no se cargó'); }

    var vistaSuperior = contenedor.scrollTop;
    var vistaIzquierda = contenedor.scrollLeft;
    var total = documento.compases.length;

    if (!lienzo) {
      lienzo = document.createElement('div');
      lienzo.className = 'partitura-lienzo';
      contenedor.appendChild(lienzo);
    }
    lienzo.innerHTML = '';
    estado.geometria = [];
    estado.compasActual = -1;

    if (total === 0) {                                      // RF32, alt. 2: sin compases solo se mueve la barra
      textoEstadoPartitura.textContent = 'Esta partitura no tiene compases para mostrar';
      textoEstadoPartitura.hidden = false;
      return;
    }

    var anchoPantalla = Math.max(240, Math.floor(contenedor.clientWidth));
    estado.anchoDibujado = anchoPantalla;
    estado.escala = anchoPantalla < DISENO.anchoCompactoMax ? 0.85 : 1;
    var esPiano = documento.instrumento === 'piano';
    var margenIzquierdo = DISENO.margenX + (esPiano ? DISENO.margenLlave : 0);       // la llave del piano sale a la izquierda
    var anchoUtil = anchoPantalla / estado.escala - margenIzquierdo - DISENO.margenX;
    var clave = documento.clave === 'fa' && !esPiano ? 'bass' : 'treble';
    var esGuitarra = documento.instrumento === 'guitarra';
    // La guitarra suena una octava más grave de lo que se escribe: se dibuja 12 semitonos arriba y el «8» bajo la clave
    var desplazamiento = estado.transposicion + (esGuitarra ? OCTAVA_GUITARRA : 0);

    var preparados = documento.compases.map(function (compas) {
      return prepararCompas(compas, clave, desplazamiento, esPiano);
    });
    var renglones = repartir(preparados, anchoUtil);

    // Un compás más ancho que la pantalla hace que el contenedor se desplace de lado (RF27.5)
    var anchoSVG = renglones.reduce(function (mayor, r) {
      return Math.max(mayor, r.suma * r.factor + margenIzquierdo + DISENO.margenX);
    }, anchoUtil + margenIzquierdo + DISENO.margenX);

    // Cada renglón mide lo que necesitan sus notas: las agudas y las graves llevan líneas adicionales.
    // En el piano hay dos pentagramas por renglón y entre ellos cabe lo que piden las líneas adicionales de los dos.
    var arribaDelRenglon = DISENO.margenSuperior;
    renglones.forEach(function (renglon) {
      var minima = 0;
      var maxima = 4;
      var minimaGraves = 0;
      var maximaGraves = 4;
      renglon.indices.forEach(function (i) {
        minima = Math.min(minima, preparados[i].lineaMinima);
        maxima = Math.max(maxima, preparados[i].lineaMaxima);
        minimaGraves = Math.min(minimaGraves, preparados[i].lineaMinimaGraves);
        maximaGraves = Math.max(maximaGraves, preparados[i].lineaMaximaGraves);
      });
      renglon.espacioArriba = Math.max(24, (maxima - 4) * 10 + 14);
      if (esPiano) {
        renglon.entre = Math.max(DISENO.entrePentagramas, (-minima * 10 + 14) + ((maximaGraves - 4) * 10 + 14));
        renglon.espacioAbajo = Math.max(24, -minimaGraves * 10 + 14);
      } else {
        renglon.entre = 0;
        renglon.espacioAbajo = Math.max(24, -minima * 10 + 14);
      }
      renglon.y = arribaDelRenglon;
      var altoPentagramas = esPiano ? 40 + renglon.entre + 40 : 40;
      arribaDelRenglon += DISENO.zonaTexto + renglon.espacioArriba + altoPentagramas + renglon.espacioAbajo + DISENO.separacionRenglones;
    });
    var altoSVG = arribaDelRenglon + DISENO.margenSuperior;

    var renderizador = new VF.Renderer(lienzo, VF.Renderer.Backends.SVG);
    renderizador.resize(Math.ceil(anchoSVG * estado.escala), Math.ceil(altoSVG * estado.escala));
    var contexto = renderizador.getContext();
    contexto.scale(estado.escala, estado.escala);
    var tinta = variableCSS('--partitura-tinta');
    contexto.setFillStyle(tinta);
    contexto.setStrokeStyle(tinta);

    renglones.forEach(function (renglon, numeroRenglon) {
      var yPentagrama = renglon.y + DISENO.zonaTexto + renglon.espacioArriba - 40;   // Stave: la 1.ª línea queda 40 px abajo
      var x = margenIzquierdo;
      renglon.indices.forEach(function (i, posicion) {
        var datos = documento.compases[i];
        var preparado = preparados[i];
        var ancho = renglon.anchos[posicion] * renglon.factor;
        var pentagrama = new VF.Stave(x, yPentagrama, ancho);
        var pentagramaGrave = esPiano ? new VF.Stave(x, yPentagrama + 40 + renglon.entre, ancho) : null;
        if (posicion === 0) {
          if (esGuitarra) { pentagrama.addClef(clave, 'default', '8vb'); } else { pentagrama.addClef(clave); }
          if (pentagramaGrave) { pentagramaGrave.addClef('bass'); }
          if (i === 0) {
            pentagrama.addTimeSignature('4/4');
            if (pentagramaGrave) { pentagramaGrave.addTimeSignature('4/4'); }
          }
        }
        if (i === total - 1) {
          pentagrama.setEndBarType(VF.Barline.type.END);
          if (pentagramaGrave) { pentagramaGrave.setEndBarType(VF.Barline.type.END); }
        }
        if (pentagramaGrave) {                              // las notas de las dos manos empiezan en la misma columna
          var inicioNotas = Math.max(pentagrama.getNoteStartX(), pentagramaGrave.getNoteStartX());
          pentagrama.setNoteStartX(inicioNotas);
          pentagramaGrave.setNoteStartX(inicioNotas);
        }

        var grupo = contexto.openGroup();
        grupo.setAttribute('class', 'compas');
        grupo.setAttribute('data-compas', String(datos.numero));
        pentagrama.setContext(contexto).draw();
        if (pentagramaGrave) {
          pentagramaGrave.setContext(contexto).draw();
          var tipos = VF.StaveConnector.type;
          if (posicion === 0) {                             // llave y línea al inicio del renglón
            new VF.StaveConnector(pentagrama, pentagramaGrave).setType(tipos.BRACE).setContext(contexto).draw();
            new VF.StaveConnector(pentagrama, pentagramaGrave).setType(tipos.SINGLE_LEFT).setContext(contexto).draw();
          }
          new VF.StaveConnector(pentagrama, pentagramaGrave).setType(tipos.SINGLE_RIGHT).setContext(contexto).draw();
        }
        preparado.formateador.format(preparado.voces, Math.max(20, pentagrama.getNoteEndX() - pentagrama.getNoteStartX() - 14));
        preparado.voz.draw(contexto, pentagrama);
        preparado.vigas.forEach(function (viga) { viga.setContext(contexto).draw(); });
        if (pentagramaGrave) {
          preparado.vozGraves.draw(contexto, pentagramaGrave);
          preparado.vigasGraves.forEach(function (viga) { viga.setContext(contexto).draw(); });
        }
        contexto.closeGroup();

        estado.geometria[i] = {
          x: pentagrama.getX(),
          ancho: pentagrama.getWidth(),
          xNotas: pentagrama.getNoteStartX(),
          xFin: pentagrama.getX() + pentagrama.getWidth(),
          yTexto: renglon.y,                                  // tipo de sección y número de compás van en esta franja
          yTope: renglon.y + DISENO.zonaTexto - 18,           // recuadro del compás: de aquí...
          yFondo: (pentagramaGrave || pentagrama).getYForLine(4) + renglon.espacioAbajo,   // ...hasta aquí (en el piano, bajo el pentagrama de fa)
          renglon: numeroRenglon
        };
        x += ancho;
      });
    });

    prepararCapas();
    dibujarNumeros();
    dibujarSecciones();
    textoEstadoPartitura.hidden = true;

    // Comprobación de RF27.6: tantos compases dibujados como elementos tiene `compases`
    var dibujados = lienzo.querySelectorAll('g.compas').length;
    contenedor.setAttribute('data-compases-dibujados', String(dibujados));
    if (dibujados !== total && window.console) {
      window.console.error('ChordVault: se dibujaron ' + dibujados + ' compases y el JSON tiene ' + total);
    }

    if (irAlCompasActual) {
      actualizarSeguimiento(tiempoActual(), true);
    } else {
      contenedor.scrollTop = vistaSuperior;
      contenedor.scrollLeft = vistaIzquierda;
      actualizarSeguimiento(tiempoActual(), false);
    }
  }

  /** Capas propias sobre la partitura: fondos dentro del SVG (debajo de las notas) y la línea de avance encima.
   *  La línea no es parte del SVG: es un <div> aparte para poder moverla en cada cuadro sin volver a pintar la partitura. */
  function prepararCapas() {
    var svg = lienzo.querySelector('svg');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Partitura de ' + estado.documento.compases.length + ' compases');
    estado.capaFondo = crearSVG('g', { 'class': 'capa-fondo' });
    svg.insertBefore(estado.capaFondo, svg.firstChild);
    estado.resaltado = crearSVG('rect', { 'class': 'resaltado-compas', rx: 4, ry: 4, width: 0, height: 0 });
    estado.cabezal = document.createElement('div');
    estado.cabezal.className = 'cabezal';
    estado.cabezal.setAttribute('aria-hidden', 'true');
    var asa = document.createElement('span');                // zona para agarrar la línea con el mouse o el dedo
    asa.className = 'cabezal-asa';
    estado.cabezal.appendChild(asa);
    lienzo.appendChild(estado.cabezal);
    var grupoSecciones = crearSVG('g', { 'class': 'capa-secciones' });
    estado.capaFondo.appendChild(grupoSecciones);
    estado.capaFondo.appendChild(estado.resaltado);
    estado.capaSecciones = grupoSecciones;
  }

  /** Número de cada compás, sobre el pentagrama y al inicio del compás (RF27.4). */
  function dibujarNumeros() {
    var capa = crearSVG('g', { 'class': 'capa-numeros' });
    estado.documento.compases.forEach(function (compas, i) {
      var g = estado.geometria[i];
      var texto = crearSVG('text', { 'class': 'numero-compas', x: g.x + 5, y: g.yTexto + DISENO.zonaTexto - 6 });
      texto.setAttribute('data-compas', String(compas.numero));
      texto.textContent = String(compas.numero);
      capa.appendChild(texto);
    });
    lienzo.querySelector('svg').appendChild(capa);
  }

  /** RF37.3: sombrea los compases de cada sección y escribe su tipo encima del primer compás del rango. */
  function dibujarSecciones() {
    var capa = estado.capaSecciones;
    if (!capa) { return; }
    while (capa.firstChild) { capa.removeChild(capa.firstChild); }
    var total = estado.geometria.length;
    var etiquetasPorCompas = {};

    estado.secciones.forEach(function (seccion) {
      var primero = seccion.compas_inicio - 1;
      var ultimo = Math.min(seccion.compas_fin, total) - 1;
      if (primero < 0 || primero >= total) { return; }
      // Un rectángulo por renglón que cruce la sección
      var tramo = null;
      for (var i = primero; i <= ultimo; i += 1) {
        var g = estado.geometria[i];
        if (tramo && tramo.renglon === g.renglon) {
          tramo.fin = g.x + g.ancho;
        } else {
          if (tramo) { agregarFondoSeccion(capa, tramo); }
          tramo = { renglon: g.renglon, inicio: g.x, fin: g.x + g.ancho, arriba: g.yTope, abajo: g.yFondo };
        }
      }
      if (tramo) { agregarFondoSeccion(capa, tramo); }
      (etiquetasPorCompas[primero] = etiquetasPorCompas[primero] || []).push(seccion.etiqueta);
    });

    Object.keys(etiquetasPorCompas).forEach(function (clave) {
      var g = estado.geometria[parseInt(clave, 10)];
      var texto = crearSVG('text', { 'class': 'etiqueta-seccion', x: g.x + 5, y: g.yTexto + 13 });
      texto.textContent = etiquetasPorCompas[clave].join(' · ');
      capa.appendChild(texto);
    });
  }

  function agregarFondoSeccion(capa, tramo) {
    capa.appendChild(crearSVG('rect', {
      'class': 'fondo-seccion', rx: 4, ry: 4,
      x: tramo.inicio, y: tramo.arriba, width: tramo.fin - tramo.inicio, height: tramo.abajo - tramo.arriba
    }));
  }

  /* ================================================================== SEGUIMIENTO (RF32) */
  /** Índice del compás que suena en el segundo `t`: el último cuyo inicio_s ya pasó. */
  function indiceDeCompas(t) {
    var compases = estado.documento.compases;
    var bajo = 0;
    var alto = compases.length - 1;
    while (bajo < alto) {
      var medio = Math.ceil((bajo + alto) / 2);
      if (compases[medio].inicio_s <= t) { bajo = medio; } else { alto = medio - 1; }
    }
    return bajo;
  }

  /** Mueve la línea de avance al punto exacto del compás donde suena el segundo `t`.
   *  Se ejecuta en cada cuadro mientras suena, así que en el camino normal solo cambia un `transform` (lo resuelve la
   *  tarjeta gráfica sin recalcular el diseño de la página). El resaltado y la altura de la línea cambian únicamente
   *  al pasar de un compás a otro, cada pocos segundos. */
  function actualizarSeguimiento(t, forzarDesplazamiento) {
    if (!estado.documento || !estado.geometria.length || !estado.cabezal) { return; }
    var compases = estado.documento.compases;
    var indice = estado.compasActual;
    // Mismo resultado que indiceDeCompas(t), pero sin buscar mientras la canción sigue en el mismo compás
    if (indice < 0 || compases[indice].inicio_s > t || (indice < compases.length - 1 && compases[indice + 1].inicio_s <= t)) {
      indice = indiceDeCompas(t);
    }
    var g = estado.geometria[indice];
    var compas = compases[indice];
    var duracionCompas = compas.fin_s - compas.inicio_s;
    var fraccion = duracionCompas > 0 ? Math.min(1, Math.max(0, (t - compas.inicio_s) / duracionCompas)) : 0;
    var x = (g.xNotas + fraccion * (g.xFin - g.xNotas)) * estado.escala;
    estado.cabezal.style.transform = 'translate3d(' + x.toFixed(2) + 'px, 0, 0)';

    if (indice !== estado.compasActual || forzarDesplazamiento) {
      estado.compasActual = indice;
      colocarCompas(g);
      contenedor.setAttribute('data-compas-actual', String(compas.numero));
      if (!estado.arrastrandoLinea) { asegurarVisible(g); }      // mientras se arrastra, la partitura no se mueve sola
    }
  }

  /** Resalta el compás `g` y le da su altura a la línea de avance (solo al cambiar de compás). */
  function colocarCompas(g) {
    var e = estado.escala;
    estado.resaltado.setAttribute('x', g.x);
    estado.resaltado.setAttribute('y', g.yTope);
    estado.resaltado.setAttribute('width', g.ancho);
    estado.resaltado.setAttribute('height', g.yFondo - g.yTope);
    estado.cabezal.style.top = ((g.yTope + BAJADA_CABEZAL) * e) + 'px';
    estado.cabezal.style.height = ((g.yFondo - g.yTope - BAJADA_CABEZAL) * e) + 'px';
  }

  /** RF32.4: si el compás actual queda fuera de la parte visible, el contenedor se desplaza para mostrarlo. */
  function asegurarVisible(g) {
    var e = estado.escala;
    var izquierda = g.x * e;
    var derecha = (g.x + g.ancho) * e;
    var arriba = g.yTope * e;
    var abajo = g.yFondo * e;
    var margen = 8;
    var vistaIzq = contenedor.scrollLeft;
    var vistaDer = vistaIzq + contenedor.clientWidth;
    var vistaArr = contenedor.scrollTop;
    var vistaAba = vistaArr + contenedor.clientHeight;
    var destinoX = vistaIzq;
    var destinoY = vistaArr;
    if (izquierda < vistaIzq + margen || derecha > vistaDer - margen) {
      destinoX = Math.max(0, izquierda - Math.max(0, (contenedor.clientWidth - (derecha - izquierda)) / 2));
    }
    if (arriba < vistaArr + margen || abajo > vistaAba - margen) {
      destinoY = Math.max(0, arriba - Math.max(0, (contenedor.clientHeight - (abajo - arriba)) / 2));
    }
    if (destinoX === vistaIzq && destinoY === vistaArr) { return; }
    var suave = !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    if (typeof contenedor.scrollTo === 'function') {
      contenedor.scrollTo({ left: destinoX, top: destinoY, behavior: suave ? 'smooth' : 'auto' });
    } else {
      contenedor.scrollLeft = destinoX;
      contenedor.scrollTop = destinoY;
    }
  }

  /* ================================================================== REPRODUCTOR (RF28 a RF35) */
  function duracion() {
    var d = audio ? audio.duration : NaN;
    return (typeof d === 'number' && isFinite(d) && d > 0) ? d : 0;
  }

  function tiempoActual() {
    return audio && isFinite(audio.currentTime) ? audio.currentTime : 0;
  }

  /** RF30.2, RF31.2 y RF33.1: sin la duración del audio, los controles de posición siguen deshabilitados. */
  function habilitarPosicion() {
    var listo = duracion() > 0;
    botonRetroceder.disabled = !listo;
    botonAdelantar.disabled = !listo;
    barra.disabled = !listo;
  }

  /** Barra, porcentaje, tiempo y línea de la partitura (RF32, RF34 y RF35).
   *  Mientras suena corre en cada cuadro de la pantalla, así que solo escribe en la página lo que de verdad cambió:
   *  el relleno de la barra y la línea de la partitura (que son `transform`) en cada cuadro; el deslizador, el
   *  porcentaje y el tiempo solo cuando cambia su valor visible. */
  function actualizarInterfaz(tiempo) {
    if (estado.arrastrando && tiempo === undefined) { return; }     // al arrastrar manda la posición que eligió la persona
    var total = duracion();
    var t = (tiempo === undefined) ? tiempoActual() : tiempo;
    var fraccion = total > 0 ? Math.min(1, Math.max(0, t / total)) : 0;
    var valor = Math.round(fraccion * 1000);
    if (valor !== estado.valorBarra) {
      estado.valorBarra = valor;
      barra.value = String(valor);
    }
    var pasoRelleno = Math.round(fraccion * 2000);          // pasos de 0,05 %: menos de 0,2 px en cualquier pantalla
    if (relleno && pasoRelleno !== estado.pasoRelleno) {
      estado.pasoRelleno = pasoRelleno;
      relleno.style.transform = 'scaleX(' + (pasoRelleno / 2000) + ')';
    }

    var porcentaje = Math.floor(fraccion * 100);
    var segundo = Math.floor(t);
    var cambioTexto = false;
    if (porcentaje !== estado.porcentaje) {
      estado.porcentaje = porcentaje;
      textoPorcentaje.textContent = porcentaje + ' %';
      cambioTexto = true;
    }
    if (segundo !== estado.segundo || total !== estado.total) {
      estado.segundo = segundo;
      estado.total = total;
      textoTiempo.textContent = formatoTiempo(t) + ' / ' + (total > 0 ? formatoTiempo(total) : '--:--');
      cambioTexto = true;
    }
    if (cambioTexto) { barra.setAttribute('aria-valuetext', porcentaje + ' %, ' + textoTiempo.textContent); }
    actualizarSeguimiento(total > 0 ? t : 0, false);
  }

  /* El evento «timeupdate» llega solo 3 o 4 veces por segundo; con él la barra y la línea de la partitura avanzaban
     a saltos. Mientras suena, un bucle con requestAnimationFrame las mueve en cada cuadro de la pantalla (unas 60
     veces por segundo). Al pausar o terminar el bucle se detiene y no consume nada. */
  function cuadroDeReproduccion() {
    estado.cuadro = 0;
    if (audio.paused || audio.ended) { return; }
    actualizarInterfaz();
    estado.cuadro = window.requestAnimationFrame(cuadroDeReproduccion);
  }

  function arrancarCuadros() {
    if (!estado.cuadro && !audio.paused && window.requestAnimationFrame) {
      estado.cuadro = window.requestAnimationFrame(cuadroDeReproduccion);
    }
  }

  function detenerCuadros() {
    if (estado.cuadro) {
      window.cancelAnimationFrame(estado.cuadro);
      estado.cuadro = 0;
    }
  }

  function mostrarModo(modo) {                              // «reproducir» o «pausar» (RF28.4, RF29.4)
    Array.prototype.forEach.call(botonReproducir.querySelectorAll('[data-modo]'), function (parte) {
      parte.hidden = parte.getAttribute('data-modo') !== modo;
    });
  }

  function avisarAudio(texto) {
    window.CV.avisar(texto, 'error', 'avisos-reproductor');
  }

  function limpiarAvisoAudio() {
    var zona = $('avisos-reproductor');
    if (zona) { zona.innerHTML = ''; }
  }

  function falloReproduccion(error) {
    if (error && error.name === 'AbortError') { return; }   // el usuario pausó antes de que empezara: no es un fallo
    mostrarModo('reproducir');
    avisarAudio(MSG_AUDIO);
  }

  /** RF28.5: al terminar, el botón vuelve a «Reproducir» y la posición regresa a 0:00. */
  function terminar() {
    audio.pause();
    try { audio.currentTime = 0; } catch (e) { /* aún sin metadatos: ya está en 0 */ }
    mostrarModo('reproducir');
    actualizarInterfaz(0);
  }

  function alternarReproduccion() {
    if (audio.paused) {                                      // RF28
      limpiarAvisoAudio();
      var promesa;
      try { promesa = audio.play(); } catch (e) { falloReproduccion(e); return; }
      if (promesa && typeof promesa.catch === 'function') { promesa.catch(falloReproduccion); }
    } else {                                                 // RF29
      audio.pause();
    }
  }

  function saltar(segundos) {                                // RF30 y RF31
    if (duracion() <= 0) { return; }
    var objetivo = tiempoActual() + segundos;
    if (objetivo >= duracion()) { terminar(); return; }      // RF30, alt. 1
    objetivo = Math.max(0, objetivo);                        // RF31, alt. 1
    audio.currentTime = objetivo;
    actualizarInterfaz(objetivo);
  }

  /** Mientras se arrastra la barra el audio salta como máximo una vez por cuadro y nunca antes de que termine el
   *  salto anterior; así la barra y la partitura siguen al dedo sin que el decodificador se llene de peticiones. */
  function programarSalto() {
    if (estado.saltoPendiente) { return; }
    estado.saltoPendiente = window.requestAnimationFrame(function () {
      estado.saltoPendiente = 0;
      if (estado.objetivo < 0) { return; }
      if (audio.seeking) { programarSalto(); return; }
      if (estado.arrastrando && typeof audio.fastSeek === 'function') {
        audio.fastSeek(estado.objetivo);                     // salto aproximado, más rápido (Safari y Firefox)
      } else {
        audio.currentTime = estado.objetivo;
      }
    });
  }

  /** Al soltar la barra: el audio va exactamente al punto elegido y la interfaz vuelve a seguir al audio. */
  function soltarBarra() {
    estado.arrastrando = false;
    estado.arrastrandoLinea = false;
    contenedor.classList.remove('partitura-arrastrando');
    if (estado.saltoPendiente) {
      window.cancelAnimationFrame(estado.saltoPendiente);
      estado.saltoPendiente = 0;
    }
    if (estado.objetivo >= 0) {
      var destino = estado.objetivo;
      estado.objetivo = -1;
      audio.currentTime = destino;
    }
  }

  /* ---------------------------------------------------------------- mover la línea de la partitura */
  /** Segundo de la canción que corresponde a un punto de la pantalla sobre la partitura (-1 si aún no hay partitura).
   *  Busca el renglón más cercano en vertical, el compás de ese renglón que contiene el punto y la posición dentro de él. */
  function tiempoEnPunto(clientX, clientY) {
    var geometria = estado.geometria;
    if (!estado.documento || !geometria.length || !lienzo) { return -1; }
    var caja = lienzo.getBoundingClientRect();
    var x = (clientX - caja.left) / estado.escala;
    var y = (clientY - caja.top) / estado.escala;

    var renglon = geometria[0].renglon;
    var distanciaMenor = Infinity;
    for (var i = 0; i < geometria.length; i += 1) {
      var g = geometria[i];
      var distancia = y < g.yTope ? g.yTope - y : (y > g.yFondo ? y - g.yFondo : 0);
      if (distancia < distanciaMenor) { distanciaMenor = distancia; renglon = g.renglon; }
      if (distancia === 0) { break; }
    }
    var primero = -1;
    var ultimo = -1;
    for (var j = 0; j < geometria.length; j += 1) {
      if (geometria[j].renglon === renglon) {
        if (primero < 0) { primero = j; }
        ultimo = j;
      }
    }
    var indice = ultimo;
    for (var k = primero; k <= ultimo; k += 1) {
      if (x < geometria[k].xFin) { indice = k; break; }
    }
    var destino = geometria[indice];
    var compas = estado.documento.compases[indice];
    var fraccion = (x - destino.xNotas) / Math.max(1, destino.xFin - destino.xNotas);
    fraccion = Math.min(1, Math.max(0, fraccion));
    return compas.inicio_s + fraccion * (compas.fin_s - compas.inicio_s);
  }

  /** Lleva la línea (y el audio, la barra y el tiempo) al punto de la pantalla donde está el mouse o el dedo. */
  function moverLineaA(clientX, clientY) {
    var total = duracion();
    var t = tiempoEnPunto(clientX, clientY);
    if (total <= 0 || t < 0) { return; }
    t = Math.min(Math.max(0, t), Math.max(0, total - 0.05));
    estado.objetivo = t;
    actualizarInterfaz(t);                                   // la línea, la barra y el tiempo siguen al puntero al instante
    programarSalto();                                        // el audio los alcanza como máximo una vez por cuadro
  }

  /** Si el puntero se acerca a un borde de la partitura, se desplaza para poder llegar a los compases que no se ven. */
  function desplazarEnBordes(clientX, clientY) {
    var caja = contenedor.getBoundingClientRect();
    var borde = 28;
    var paso = 18;
    if (clientY < caja.top + borde) { contenedor.scrollTop -= paso; }
    else if (clientY > caja.bottom - borde) { contenedor.scrollTop += paso; }
    if (clientX < caja.left + borde) { contenedor.scrollLeft -= paso; }
    else if (clientX > caja.right - borde) { contenedor.scrollLeft += paso; }
  }

  function empezarArrastreDeLinea(evento) {
    estado.ultimoPuntero = evento.pointerType || '';
    if (duracion() <= 0 || (typeof evento.button === 'number' && evento.button !== 0)) { return; }
    var enAsa = !!(evento.target && evento.target.closest && evento.target.closest('.cabezal-asa'));
    // Con el dedo solo se arrastra desde la perilla: tocar y deslizar en otra parte sigue desplazando la partitura
    if (!enAsa && evento.pointerType !== 'mouse') { return; }
    var caja = contenedor.getBoundingClientRect();
    if (evento.clientX - caja.left >= contenedor.clientWidth || evento.clientY - caja.top >= contenedor.clientHeight) {
      return;                                                // el clic fue en la barra de desplazamiento, no en la partitura
    }
    evento.preventDefault();                                 // sin seleccionar texto mientras se arrastra
    estado.arrastrando = true;
    estado.arrastrandoLinea = true;
    contenedor.classList.add('partitura-arrastrando');
    moverLineaA(evento.clientX, evento.clientY);
  }

  function iniciarArrastreDeLinea() {
    contenedor.addEventListener('pointerdown', empezarArrastreDeLinea);
    window.addEventListener('pointermove', function (evento) {
      if (!estado.arrastrandoLinea) { return; }
      desplazarEnBordes(evento.clientX, evento.clientY);
      moverLineaA(evento.clientX, evento.clientY);
    });
    // Un toque con el dedo sobre la partitura lleva la línea a ese punto (con el mouse ya lo hizo el pointerdown)
    contenedor.addEventListener('click', function (evento) {
      if (estado.ultimoPuntero === 'mouse' || duracion() <= 0) { return; }
      moverLineaA(evento.clientX, evento.clientY);
      soltarBarra();
    });
  }

  function iniciarReproductor() {
    botonReproducir.addEventListener('click', alternarReproduccion);
    botonRetroceder.addEventListener('click', function () { saltar(-SALTO_SEGUNDOS); });
    botonAdelantar.addEventListener('click', function () { saltar(SALTO_SEGUNDOS); });

    barra.addEventListener('pointerdown', function () { estado.arrastrando = true; });
    barra.addEventListener('input', function () {            // RF33
      if (duracion() <= 0) { return; }
      var valor = parseInt(barra.value, 10);
      estado.valorBarra = valor;                             // el deslizador ya está en su sitio: no se reescribe
      estado.objetivo = (valor / 1000) * duracion();
      actualizarInterfaz(estado.objetivo);                   // la barra, el tiempo y la partitura responden al instante
      programarSalto();                                      // el audio los alcanza como máximo una vez por cuadro
    });
    barra.addEventListener('change', soltarBarra);
    window.addEventListener('pointerup', soltarBarra);
    window.addEventListener('pointercancel', soltarBarra);
    window.addEventListener('blur', soltarBarra);

    audio.addEventListener('play', function () { mostrarModo('pausar'); arrancarCuadros(); });
    audio.addEventListener('playing', arrancarCuadros);
    audio.addEventListener('waiting', detenerCuadros);       // sin datos no hay nada que mover hasta que siga el audio
    audio.addEventListener('pause', function () { mostrarModo('reproducir'); detenerCuadros(); actualizarInterfaz(); });
    audio.addEventListener('ended', terminar);
    audio.addEventListener('timeupdate', function () {       // respaldo: mientras corre el bucle de cuadros no hace falta
      if (!audio.seeking && !estado.cuadro) { actualizarInterfaz(); }
    });
    audio.addEventListener('seeked', function () { actualizarInterfaz(); });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) { actualizarInterfaz(); arrancarCuadros(); }
    });
    audio.addEventListener('loadedmetadata', function () { habilitarPosicion(); actualizarInterfaz(); });
    audio.addEventListener('durationchange', function () { habilitarPosicion(); actualizarInterfaz(); });
    audio.addEventListener('error', function () { mostrarModo('reproducir'); avisarAudio(MSG_AUDIO); });

    habilitarPosicion();                                     // los metadatos pudieron llegar antes que el script
    actualizarInterfaz();
  }

  /* ================================================================== TRANSPOSICIÓN (RF39, RF40) */
  function actualizarTransposicion() {
    var valor = estado.transposicion;
    textoTransposicion.textContent = valor > 0 ? '+' + valor : String(valor);       // «+1», «0», «-1»
    var enMaximo = valor >= LIMITE_TRANSPOSICION;
    var enMinimo = valor <= -LIMITE_TRANSPOSICION;
    var teniaFoco = document.activeElement;
    botonMas.disabled = enMaximo;
    botonMenos.disabled = enMinimo;
    textoAyudaTransposicion.textContent = enMaximo ? 'Límite de transposición: +6'
      : (enMinimo ? 'Límite de transposición: -6' : '');
    // Un botón deshabilitado pierde el foco: se pasa al botón contrario para no perder el lugar con el teclado
    if (teniaFoco === botonMas && enMaximo) { botonMenos.focus(); }
    if (teniaFoco === botonMenos && enMinimo) { botonMas.focus(); }
  }

  function transponer(cambio) {
    var nuevo = estado.transposicion + cambio;
    if (nuevo > LIMITE_TRANSPOSICION || nuevo < -LIMITE_TRANSPOSICION) { return; }
    estado.transposicion = nuevo;
    actualizarTransposicion();
    try {
      dibujar(false);                                        // la línea de avance conserva su posición (RF39.5)
    } catch (error) {
      mostrarErrorPartitura(error);
    }
  }

  function iniciarTransposicion() {
    botonMas.addEventListener('click', function () { transponer(1); });
    botonMenos.addEventListener('click', function () { transponer(-1); });
    actualizarTransposicion();
  }

  /* ================================================================== SECCIONES (RF36 a RF38) */
  var formulario = $('form-seccion');
  var botonAgregar = $('btn-agregar-seccion');
  var botonCancelar = $('btn-cancelar-seccion');
  var listaSecciones = $('lista-secciones');
  var dialogo = $('dialogo-borrar-seccion');
  var dialogoTexto = $('dialogo-texto');
  var dialogoConfirmar = $('dialogo-confirmar');
  var dialogoCancelar = $('dialogo-cancelar');
  var seccionPorBorrar = null;
  var CAMPOS_SECCION = ['tipo', 'compas_inicio', 'compas_fin'];

  function avisoSecciones(texto, tipo) { window.CV.avisar(texto, tipo, 'avisos-secciones'); }

  /** Pone el panel y la partitura al día con lo que respondió el servidor (RF37). */
  function aplicarSecciones(respuesta) {
    estado.secciones = respuesta.secciones || [];
    listaSecciones.innerHTML = respuesta.html;               // HTML ya escapado por el servidor
    dibujarSecciones();
  }

  function recargarSecciones() {
    return window.CV.getJSON(raiz.getAttribute('data-url-secciones')).then(function (r) {
      if (r.redirigida) { window.location.reload(); return; }
      if (r.ok) { aplicarSecciones(r); } else { avisoSecciones(r.mensaje || MSG_RED, 'error'); }
    }, function () { avisoSecciones('No se pudo actualizar el panel. ' + MSG_RED, 'error'); });
  }

  function mostrarErroresSeccion(errores) {
    var primero = null;
    CAMPOS_SECCION.forEach(function (nombre) {
      var campo = $(nombre);
      var salida = $('err-' + nombre);
      var mensaje = errores[nombre] || '';
      if (salida) { salida.textContent = mensaje; }
      if (mensaje) {
        campo.setAttribute('aria-invalid', 'true');
        if (!primero) { primero = campo; }
      } else {
        campo.removeAttribute('aria-invalid');
      }
    });
    if (primero) { primero.focus(); }
  }

  function abrirFormulario() {
    formulario.hidden = false;
    botonAgregar.setAttribute('aria-expanded', 'true');
    $('tipo').focus();
  }

  function cerrarFormulario(devolverFoco) {
    formulario.hidden = true;
    formulario.reset();
    mostrarErroresSeccion({});
    botonAgregar.setAttribute('aria-expanded', 'false');
    if (devolverFoco) { botonAgregar.focus(); }
  }

  /** Mismas reglas que el servidor (RF36), para avisar sin esperar la respuesta. El servidor siempre vuelve a validar. */
  function validarSeccion(tipo, inicioTexto, finTexto) {
    var errores = {};
    var entero = /^-?[0-9]{1,9}$/;
    var total = parseInt(raiz.getAttribute('data-total-compases'), 10) || 0;
    var inicio = entero.test(inicioTexto) ? parseInt(inicioTexto, 10) : null;
    var fin = entero.test(finTexto) ? parseInt(finTexto, 10) : null;
    if (!tipo) { errores.tipo = 'Selecciona el tipo de sección'; }
    if (inicio === null || inicio < 1) {
      errores.compas_inicio = 'El compás de inicio debe ser un número entero mayor o igual que 1';
    }
    if (fin === null) {
      errores.compas_fin = 'El compás de fin debe ser un número entero';
    } else if (inicio !== null && inicio >= 1 && fin < inicio) {
      errores.compas_fin = 'El compás de fin debe ser mayor o igual que el compás de inicio';
    }
    if (total > 0) {
      var mensajeTotal = 'La canción solo tiene ' + total + ' compases';
      if (inicio !== null && inicio > total && !errores.compas_inicio) { errores.compas_inicio = mensajeTotal; }
      if (fin !== null && fin > total && !errores.compas_fin) { errores.compas_fin = mensajeTotal; }
    }
    return errores;
  }

  function guardarSeccion(evento) {
    evento.preventDefault();
    var datos = {
      tipo: $('tipo').value.trim(),
      compas_inicio: $('compas_inicio').value.trim(),
      compas_fin: $('compas_fin').value.trim()
    };
    var errores = validarSeccion(datos.tipo, datos.compas_inicio, datos.compas_fin);
    mostrarErroresSeccion(errores);
    if (Object.keys(errores).length) { return; }              // RF36, alt. 6: el formulario sigue abierto con lo escrito

    var enviar = formulario.querySelector('button[type="submit"]');
    enviar.disabled = true;
    window.CV.postJSON(raiz.getAttribute('data-url-crear-seccion'), datos).then(function (r) {
      enviar.disabled = false;
      if (r.ok) {
        aplicarSecciones(r);
        cerrarFormulario(true);
        avisoSecciones(r.mensaje || 'Sección guardada', 'exito');
      } else if (r.errores) {
        mostrarErroresSeccion(r.errores);                     // el servidor encontró algo que el navegador no vio
      } else {
        avisoSecciones(r.mensaje || MSG_RED, 'error');
      }
    }, function () {
      enviar.disabled = false;
      avisoSecciones('No se pudo guardar la sección. ' + MSG_RED, 'error');
    });
  }

  function abrirDialogo() {
    if (typeof dialogo.showModal === 'function') { dialogo.showModal(); } else { dialogo.setAttribute('open', ''); }
    dialogoCancelar.focus();                                  // lo más seguro es que el foco empiece en «Cancelar»
  }

  function cerrarDialogo() {
    if (typeof dialogo.close === 'function') { dialogo.close(); } else { dialogo.removeAttribute('open'); }
    seccionPorBorrar = null;
  }

  /** RF38.2: diálogo de confirmación (RNT10). */
  function pedirConfirmacion(fila) {
    seccionPorBorrar = {
      token: fila.getAttribute('data-token'),
      etiqueta: fila.getAttribute('data-etiqueta'),
      inicio: fila.getAttribute('data-inicio'),
      fin: fila.getAttribute('data-fin')
    };
    dialogoTexto.textContent = 'Se eliminará la sección «' + seccionPorBorrar.etiqueta + '» (compases ' +
      seccionPorBorrar.inicio + ' a ' + seccionPorBorrar.fin + '). Esta acción no se puede deshacer';
    abrirDialogo();
  }

  function eliminarSeccion() {
    if (!seccionPorBorrar) { return; }
    var token = seccionPorBorrar.token;
    dialogoConfirmar.disabled = true;
    window.CV.postJSON('/borrar_seccion/' + encodeURIComponent(token), {}).then(function (r) {
      dialogoConfirmar.disabled = false;
      cerrarDialogo();
      if (r.ok) {
        aplicarSecciones(r);
        avisoSecciones(r.mensaje || 'Sección eliminada', 'exito');
      } else if (r.estado === 404) {                          // RF38, alt. 1: ya no existe; se actualiza el panel
        avisoSecciones('No encontrado', 'error');
        recargarSecciones();
      } else {
        avisoSecciones(r.mensaje || MSG_RED, 'error');
      }
      botonAgregar.focus();
    }, function () {
      dialogoConfirmar.disabled = false;
      cerrarDialogo();
      avisoSecciones('No se pudo eliminar la sección. ' + MSG_RED, 'error');
    });
  }

  function iniciarSecciones() {
    estado.secciones = leerJSON(raiz.getAttribute('data-secciones'), []);
    botonAgregar.addEventListener('click', function () {
      if (formulario.hidden) { abrirFormulario(); } else { cerrarFormulario(true); }
    });
    botonCancelar.addEventListener('click', function () { cerrarFormulario(true); });
    formulario.addEventListener('submit', guardarSeccion);
    listaSecciones.addEventListener('click', function (evento) {
      var boton = evento.target.closest ? evento.target.closest('[data-borrar-seccion]') : null;
      if (boton) { pedirConfirmacion(boton.closest('.fila-seccion')); }
    });
    dialogoConfirmar.addEventListener('click', eliminarSeccion);
    dialogoCancelar.addEventListener('click', cerrarDialogo);
    dialogo.addEventListener('close', function () { seccionPorBorrar = null; });
  }

  /* ================================================================== ARRANQUE */
  function redibujarAlCambiarElAncho() {
    var temporizador = null;
    window.addEventListener('resize', function () {
      window.clearTimeout(temporizador);
      temporizador = window.setTimeout(function () {
        if (!estado.documento || Math.abs(contenedor.clientWidth - estado.anchoDibujado) < 2) { return; }
        try { dibujar(true); } catch (error) { mostrarErrorPartitura(error); }
      }, 200);
    });
  }

  iniciarReproductor();
  iniciarArrastreDeLinea();
  iniciarTransposicion();
  iniciarSecciones();
  redibujarAlCambiarElAncho();

  cargarPartitura().then(function (documento) {
    estado.documento = documento;
    dibujar(true);
  }).catch(mostrarErrorPartitura);
})();
