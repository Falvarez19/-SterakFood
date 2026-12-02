(function () {
  'use strict';
  document.querySelectorAll('[data-wifi-open]').forEach(function (link) {
    const dialog = document.getElementById('sf-wifi-dialog');
    if (!dialog || typeof dialog.showModal !== 'function') return;
    link.addEventListener('click', function (event) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const qr = dialog.querySelector('[data-wifi-src]');
      if (qr && !qr.getAttribute('src')) qr.src = qr.dataset.wifiSrc;
      if (!dialog.open) dialog.showModal();
    });
  });
  document.querySelectorAll('[data-wifi-copy]').forEach(function (button) {
    button.addEventListener('click', async function () {
      const datos = button.closest('.sf-wifi-datos');
      const campo = datos.querySelector('[data-wifi-clave]');
      const estado = datos.querySelector('[data-wifi-status]');
      try {
        if (!navigator.clipboard) throw new Error('clipboard');
        await navigator.clipboard.writeText(campo.value);
        estado.textContent = 'Contraseña copiada. Abrí los ajustes de Wi-Fi.';
      } catch (_) {
        campo.focus(); campo.select();
        estado.textContent = 'Seleccioná Copiar en tu celular o copiá la contraseña manualmente.';
      }
    });
  });
})();
