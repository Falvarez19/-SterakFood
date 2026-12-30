/* #apariencia-interna — preferencia local; no usa ni modifica el estado del POS. */
(() => {
  'use strict';
  const raiz = document.documentElement;
  const inicial = raiz.dataset.sfModoInterno;
  if (!['light', 'dark'].includes(inicial)) return;
  const clave = 'sterakfood.apariencia.interna.v1:' + raiz.dataset.sfModoClave;
  const valido = valor => valor === 'light' || valor === 'dark';
  let modo = inicial;
  try {
    const guardado = localStorage.getItem(clave);
    if (valido(guardado)) modo = guardado;
  } catch (_) { /* La configuración del servidor sigue disponible. */ }

  // #TEMA_INTERNO · conservar la paleta elegida mientras coincida con el modo.
  let temaConfigurado;
  function aplicar(nuevo) {
    modo = nuevo;
    const tema = modo === 'light' ? 'blanco' : 'clasico';
    raiz.dataset.sfModoInterno = modo;
    raiz.dataset.sfR162 = tema;
    raiz.style.colorScheme = modo;
    if (!document.body) return;
    document.body.dataset.theme = modo;
    document.body.dataset.sfTheme = tema;
    temaConfigurado ??= document.body.dataset.sfUiTema || tema;
    document.body.dataset.sfUiTema = modo === inicial ? temaConfigurado : tema;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = getComputedStyle(raiz).getPropertyValue('--sf-in-panel').trim() || meta.content;
    for (const boton of document.querySelectorAll('[data-sf-modo]')) {
      boton.setAttribute('aria-pressed', String(boton.dataset.sfModo === modo));
    }
    for (const logo of document.querySelectorAll('[data-sf-logo-claro][data-sf-logo-oscuro]')) {
      const url = modo === 'light' ? logo.dataset.sfLogoClaro : logo.dataset.sfLogoOscuro;
      if (logo.getAttribute('src') !== url) logo.setAttribute('src', url);
    }
  }

  // Resolver en el head antes de cargar CSS; el body se aplica al analizar el documento.
  aplicar(modo);
  document.addEventListener('DOMContentLoaded', () => aplicar(modo), {once:true});
  let focoPrevio = null;
  document.addEventListener('pointerdown', evento => {
    const boton = evento.target.closest('[data-sf-modo]');
    focoPrevio = boton ? document.activeElement : null;
  }, true);
  document.addEventListener('click', evento => {
    const boton = evento.target.closest('[data-sf-modo]');
    if (!boton || !valido(boton.dataset.sfModo)) return;
    aplicar(boton.dataset.sfModo);
    try { localStorage.setItem(clave, modo); } catch (_) {}
    // El mouse puede cambiar el modo sin abandonar el campo de carga.
    if (evento.detail > 0 && focoPrevio?.matches('input,textarea,select') && focoPrevio.isConnected) {
      focoPrevio.focus({preventScroll:true});
    }
    focoPrevio = null;
  });
  window.addEventListener('storage', evento => {
    if (evento.key === clave) aplicar(valido(evento.newValue) ? evento.newValue : inicial);
  });
  // Las plantillas ejecutan este paso apenas existe el body, antes del contenido.
  window.sfAplicarModoInterno = () => aplicar(modo);
})();
