(() => {
  'use strict';
  const worker = document.currentScript.dataset.worker;
  const instalar = document.querySelector('[data-pwa-instalar]');
  let propuesta;
  window.addEventListener('beforeinstallprompt', (evento) => {
    if (!instalar) return;
    evento.preventDefault();
    propuesta = evento;
    instalar.hidden = false;
  });
  instalar?.addEventListener('click', async () => {
    if (!propuesta) return;
    const actual = propuesta;
    propuesta = null;
    instalar.hidden = true;
    await actual.prompt();
  });
  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register(worker).then((registro) => {
    const botones = document.querySelectorAll('[data-pwa-actualizar]');
    function informar() {
      for (const boton of botones) boton.hidden = !registro.waiting;
    }
    informar();
    registro.addEventListener('updatefound', () => {
      registro.installing?.addEventListener('statechange', informar);
    });
    for (const boton of botones) {
      boton.addEventListener('click', () => {
        if (!registro.waiting) return;
        const pendiente = registro.waiting;
        pendiente.addEventListener('statechange', () => {
          if (pendiente.state === 'activated') window.location.reload();
        });
        pendiente.postMessage('ACTIVAR_VERSION');
      });
    }
  }).catch(() => {
    // El sistema continúa disponible en el navegador sin instalación.
  });
})();
