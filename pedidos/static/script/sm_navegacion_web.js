/* Navegación compacta San Martín POS web (compartida con escritorio).
   Interfaz solamente: nunca modifica ventas, pedidos, pagos ni el motor de Enter. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', function () {
    var mas = document.getElementById('sm-panel-mas');
    var tabs = document.querySelector('.panel-tabs--sm-simple');
    if (mas && tabs) {
      tabs.addEventListener('click', function (event) {
        var item = event.target.closest('.sm-panel-mas__lista .panel-tab-btn');
        if (item) mas.open = false;
      });
      document.addEventListener('click', function (event) {
        if (mas.open && !mas.contains(event.target)) mas.open = false;
      });
      document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && mas.open) {
          mas.open = false;
          var summary = mas.querySelector('summary');
          if (summary) summary.focus();
        }
      });
      document.querySelectorAll('[data-sm-panel-tab]').forEach(function (button) {
        button.addEventListener('click', function () {
          var id = button.getAttribute('data-sm-panel-tab');
          var target = document.getElementById('btn-tab-' + id);
          if (target && typeof window.abrirTab === 'function') {
            window.abrirTab(id, target);
            var pane = document.getElementById('tab-' + id);
            if (pane && typeof pane.scrollIntoView === 'function') pane.scrollIntoView({block: 'start'});
          }
        });
      });
    }

    // Navegación de configuración: abre el modal existente, sin reimplementar impresión.
    document.querySelectorAll('[data-sm-config-open]').forEach(function (button) {
      button.addEventListener('click', function () {
        var target = button.getAttribute('data-sm-config-open');
        if (target === 'impresoras') {
          var openPrinter = document.getElementById('sm-impresoras-abrir');
          if (openPrinter) { openPrinter.click(); return; }
        }
        var details = document.getElementById('sm-config-' + target);
        if (details) {
          details.open = true;
          details.scrollIntoView({behavior:'smooth',block:'start'});
          var summary = details.querySelector('summary');
          if (summary) summary.focus({preventScroll:true});
        }
      });
    });
    // El menú real abre en el navegador predeterminado, sin abandonar la ventana POS.
    document.querySelectorAll('[data-sm-public-menu]').forEach(function (link) {
      link.addEventListener('click', function (event) {
        var api = window.pywebview && window.pywebview.api;
        if (api && typeof api.abrir_menu_publico === 'function') {
          event.preventDefault();
          try { api.abrir_menu_publico().catch(function (error) { console.warn('No se abrió el menú público:',error); }); }
          catch (error) { console.warn('No se abrió el menú público:', error); }
        }
        // En un navegador normal se usa target=_blank como respaldo.
      });
    });
    // Si se llegó desde Herramientas del Salón, abrir directamente Impresoras.
    // Esperar a que el inicializador del panel haya registrado el modal.
    if (mas && window.location.hash === '#sm-impresoras-panel') {
      window.setTimeout(function () {
        var botonConfig = document.getElementById('btn-tab-config');
        if (botonConfig && typeof window.abrirTab === 'function') {
          window.abrirTab('config', botonConfig);
        }
        var botonImpresoras = document.getElementById('sm-impresoras-abrir');
        if (botonImpresoras) botonImpresoras.click();
      }, 120);
    }
    var focusButton = document.getElementById('salon-foco-mesa-rapida');
    var inputMesa = document.getElementById('input-mesa-rapida');
    if (focusButton && inputMesa) {
      focusButton.addEventListener('click', function () {
        inputMesa.focus({preventScroll: true});
        if (typeof inputMesa.select === 'function') inputMesa.select();
      });
    }
  });
})();
