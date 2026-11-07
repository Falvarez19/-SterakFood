/* San Martín POS web — Enter global para Mesa rápida.
   Esta capa sólo maneja el FOCO cuando la comanda está cerrada.
   Los Enter de Mesa rápida, Cantidad, Código, comandos y cobros quedan
   en el script.js original: nunca enviamos eventos sintéticos ni duplicamos acciones.
   Se carga únicamente en la página Salón (no en el menú público).
*/
(function () {
  'use strict';
  var root = document.getElementById('salon-pos');
  if (!root || window.__smWebEnterInstalled) return;

  var mesaRapida = document.getElementById('input-mesa-rapida');
  var comanda = document.getElementById('salon-comanda-modal');
  if (!mesaRapida || !comanda) return;

  window.__smWebEnterInstalled = true;
  window.__smWebEnterVersion = '2026-11-07.1';

  function comandaAbierta() {
    return comanda.classList.contains('is-open') && comanda.getAttribute('aria-hidden') !== 'true';
  }

  function ventanaAjenaAbierta() {
    if (window.Swal && typeof window.Swal.isVisible === 'function' && window.Swal.isVisible()) return true;
    var herramientas = document.getElementById('salon-menu-herramientas');
    if (herramientas && herramientas.open) return true;
    var dialogos = document.querySelectorAll('[role="dialog"][aria-modal="true"]');
    for (var i = 0; i < dialogos.length; i++) {
      var dialogo = dialogos[i];
      if (dialogo === comanda || comanda.contains(dialogo)) continue;
      if (dialogo.closest('[hidden], [inert], [aria-hidden="true"]')) continue;
      if (!dialogo.getClientRects().length) continue;
      if (window.getComputedStyle) {
        var estilo = window.getComputedStyle(dialogo);
        if (estilo.display === 'none' || estilo.visibility === 'hidden') continue;
      }
      return true;
    }
    return false;
  }

  function esEditable(objetivo) {
    if (!objetivo || !objetivo.closest) return false;
    // Nunca interceptar los Enter de otros formularios o campos editables.
    return Boolean(objetivo.closest('input, select, textarea, [contenteditable="true"], [role="textbox"]'));
  }

  window.addEventListener('keydown', function (event) {
    var esEnter = event.key === 'Enter' || event.code === 'NumpadEnter' || event.keyCode === 13;
    if (!esEnter || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    var objetivo = event.target && event.target.nodeType === 1
      ? event.target : (document.activeElement || document.body);
    if (comandaAbierta()) {
      // Evitar que Enter mantenido presionado duplique altas o cobros.
      if (event.repeat && esEditable(objetivo)) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
      return;
    }
    if (ventanaAjenaAbierta()) return;

    // SEGUNDO Enter: con el número escrito lo abre el listener de script.js.
    // No cancelar ni reenviar, así se ejecuta una sola vez.
    if (objetivo === mesaRapida) {
      if (event.repeat) { event.preventDefault(); event.stopImmediatePropagation(); }
      return;
    }

    // Respetar los formularios visibles, no los campos de una ventana ya cerrada.
    if (esEditable(objetivo) && !comanda.contains(objetivo) &&
        !objetivo.closest('[hidden], [inert], [aria-hidden="true"]')) return;
    if (event.repeat) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return;
    }

    // Dejar que accesos como Principal, Menú público, Ventas y Para llevar
    // conserven la activación por teclado. Desde la grilla sí se enfoca Mesa rápida.
    var accion = objetivo.closest && objetivo.closest('a[href],button,summary,[role="button"]');
    if (accion && !accion.closest('.salon-pos__mesa') && !comanda.contains(accion)) return;

    // PRIMER Enter: incluso si el foco quedó sobre una mesa o sobre el
    // botón Cerrar de la comanda, llevarlo a Mesa rápida.
    event.preventDefault();
    event.stopImmediatePropagation();
    try { mesaRapida.focus({preventScroll: true}); }
    catch (_error) { mesaRapida.focus(); }
    if (document.activeElement === mesaRapida && typeof mesaRapida.select === 'function') {
      mesaRapida.select();
    }
  }, true);
})();
