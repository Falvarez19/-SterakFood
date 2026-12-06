(function () {
  'use strict';
  document.querySelectorAll('[data-wifi-open]').forEach(function (link) {
    const dialog = document.getElementById('sf-wifi-dialog');
    if (!dialog || typeof dialog.showModal !== 'function') return;
    link.addEventListener('click', function (event) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (!dialog.open) dialog.showModal();
    });
  });
  document.querySelectorAll('[data-wifi-qr]').forEach(function (panel) {
    const imagen = panel.querySelector('img');
    panel.addEventListener('toggle', function () {
      if (!panel.open || imagen.hasAttribute('src')) return;
      imagen.addEventListener('load', function () {
        imagen.hidden = false;
        panel.querySelector('[data-wifi-qr-enlace]').hidden = true;
      }, {once:true});
      imagen.src = imagen.dataset.src;
    });
  });
  document.querySelectorAll('[data-wifi-copy]').forEach(function (button) {
    const campo = button.closest('.sf-wifi-campo').querySelector('input');
    const estado = button.closest('[data-wifi-info]').querySelector('[data-wifi-status]');
    button.hidden = false;
    button.addEventListener('click', async function () {
      try {
        await navigator.clipboard.writeText(campo.value);
        estado.textContent = button.dataset.wifiCopy === 'red'
          ? 'Nombre de la red copiado.'
          : 'Clave copiada. Pegala en los ajustes de Wi-Fi.';
      } catch (_) {
        campo.focus();
        campo.select();
        campo.setSelectionRange(0, campo.value.length);
        estado.textContent = 'Tocá Copiar en el menú de selección de tu dispositivo.';
      }
    });
  });
})();
