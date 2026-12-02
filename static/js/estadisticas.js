/* ChordVault - Gráfica de minutos por día de «Mis estadísticas» (RF59), dibujada con Chart.js.
 *
 * Los 7 días y los 7 valores los calcula el servidor (pandas) y llegan en los atributos data-etiquetas y
 * data-valores del <canvas>; aquí solo se dibuja. Los colores salen de las variables de style.css (--acento para las
 * barras), y si la persona cambia entre tema claro y oscuro con la pantalla abierta, la gráfica se vuelve a pintar
 * con los colores del tema nuevo sin recargar.
 *
 * Si Chart.js no está disponible o falla al dibujar, se oculta el lienzo y se muestra «No se pudo dibujar la
 * gráfica» junto con los 7 valores en una lista de texto (RF59, flujo alternativo 2).
 */
(function () {
  'use strict';

  var ANCHO_PARA_UNA_LINEA = 520;       // por debajo de este ancho (px) cada etiqueta se parte en dos líneas: «Lun» y «23»

  var lienzo = document.getElementById('grafica-minutos');
  if (!lienzo) { return; }

  var contenedor = document.getElementById('grafica-contenedor');
  var mensajeError = document.getElementById('grafica-error');
  var alternativa = document.getElementById('grafica-alternativa');
  var grafica = null;

  function mostrarAlternativa() {
    if (contenedor) { contenedor.hidden = true; }
    if (mensajeError) { mensajeError.hidden = false; }
    if (alternativa) { alternativa.hidden = false; }
  }

  function leerLista(atributo) {
    var datos = JSON.parse(lienzo.getAttribute(atributo));
    if (!Array.isArray(datos)) { throw new Error('El atributo ' + atributo + ' no es una lista'); }
    return datos;
  }

  function variable(nombre) {
    return window.getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();
  }

  /* Las barras van en azul y la de hoy (la última de los siete días) en naranja, que es el color que marca «dónde estás». */
  function coloresDeBarras(cantidad) {
    var azul = variable('--grafica-barra');
    var naranja = variable('--acento');
    var colores = [];
    for (var i = 0; i < cantidad; i += 1) { colores.push(i === cantidad - 1 ? naranja : azul); }
    return colores;
  }

  /* Texto de cada marca del eje horizontal. En celular «Lun 23» no cabe en una línea sin inclinarse; partido en dos
   * líneas se lee derecho. El globo de la barra sigue mostrando la etiqueta completa. */
  function etiquetaDelEje(valor) {
    var etiqueta = this.getLabelForValue(valor);
    return this.chart.width < ANCHO_PARA_UNA_LINEA ? etiqueta.split(' ') : etiqueta;
  }

  /* Vuelve a pintar la gráfica con las variables del tema que está activo */
  function aplicarColores() {
    if (!grafica) { return; }
    var colorEjes = variable('--grafica-eje');
    grafica.data.datasets[0].backgroundColor = coloresDeBarras(grafica.data.datasets[0].data.length);
    grafica.options.scales.x.ticks.color = colorEjes;
    grafica.options.scales.y.ticks.color = colorEjes;
    grafica.options.scales.y.title.color = colorEjes;
    grafica.options.scales.y.grid.color = variable('--grafica-rejilla');
    grafica.update('none');
  }

  function vigilarElTema() {
    if (!window.MutationObserver) { return; }
    new window.MutationObserver(aplicarColores).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-tema']
    });
  }

  function dibujar() {
    if (!window.Chart) { throw new Error('Chart.js no está disponible'); }
    var etiquetas = leerLista('data-etiquetas');
    var valores = leerLista('data-valores');
    if (etiquetas.length !== valores.length || etiquetas.length === 0) { throw new Error('Datos incompletos'); }

    var colorEjes = variable('--grafica-eje');

    grafica = new window.Chart(lienzo, {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [{ label: 'Minutos', data: valores, backgroundColor: coloresDeBarras(valores.length), borderRadius: 2 }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,                                      // sin animación de entrada: la gráfica aparece al instante
        interaction: { mode: 'index', intersect: false },       // tocar cualquier parte del día muestra su valor
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: { label: function (contexto) { return contexto.parsed.y + ' min'; } }       // «45 min»
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: colorEjes, autoSkip: false, maxRotation: 0, callback: etiquetaDelEje }
          },
          y: {
            beginAtZero: true,
            suggestedMax: 5,
            title: { display: true, text: 'Minutos', color: colorEjes },
            ticks: { color: colorEjes, precision: 0 },
            grid: { color: variable('--grafica-rejilla') }
          }
        }
      }
    });
    vigilarElTema();
  }

  try {
    dibujar();
  } catch (error) {
    mostrarAlternativa();
  }
})();
