(function () {
  'use strict';
  const esIOS = /iPad|iPhone|iPod/i.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const esAndroid = /Android/i.test(navigator.userAgentData?.platform || navigator.userAgent);

  document.querySelectorAll('[data-wifi-info]').forEach(function (datos) {
    const panelQR = datos.querySelector('[data-wifi-qr-panel]');
    if (esIOS) {
      panelQR.hidden = true;
    } else if (esAndroid) {
      datos.prepend(panelQR);
      datos.querySelector('[data-wifi-acceso]').open = false;
      panelQR.querySelector('[data-wifi-save]').hidden = false;
    }
  });

  document.querySelectorAll('[data-wifi-open]').forEach(function (link) {
    const dialog = document.getElementById('sf-wifi-dialog');
    if (!dialog || typeof dialog.showModal !== 'function') return;
    link.addEventListener('click', function (event) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const qr = dialog.querySelector('[data-wifi-qr-panel]:not([hidden]) [data-wifi-src]');
      if (qr && !qr.getAttribute('src')) qr.src = qr.dataset.wifiSrc;
      if (!dialog.open) dialog.showModal();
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
