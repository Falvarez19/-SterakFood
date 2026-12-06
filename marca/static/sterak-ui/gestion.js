(() => {
  'use strict';
  const aviso = document.querySelector('[data-gestion-offline]');
  const actualizarConexion = () => { if (aviso) aviso.hidden = navigator.onLine; };
  window.addEventListener('online', actualizarConexion);
  window.addEventListener('offline', actualizarConexion);
  actualizarConexion();

  const form = document.querySelector('[data-gestion-push]');
  if (!form) return;
  const estado = form.querySelector('[role="status"]');
  const alta = form.querySelector('button[type="submit"]');
  const baja = form.querySelector('[data-gestion-push-baja]');
  const worker = document.querySelector('script[data-worker]').dataset.worker;
  const admitir = 'Notification' in window && 'serviceWorker' in navigator && 'PushManager' in window;
  if (!admitir) {
    estado.textContent = 'Este navegador no admite Web Push aquí. En iPhone, primero instalá la app.';
    alta.disabled = true;
  }

  async function guardar(datos) {
    const response = await fetch(form.action, {
      method: 'POST',
      credentials: 'same-origin',
      redirect: 'error',
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': form.elements.csrfmiddlewaretoken.value},
      body: JSON.stringify(datos),
    });
    const resultado = await response.json();
    if (!response.ok) throw new Error(resultado.error || 'No se guardaron las preferencias.');
  }

  form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    if (!admitir) return;
    const eventos = new FormData(form).getAll('evento');
    if (!eventos.length) {
      estado.textContent = 'Elegí al menos un aviso o tocá Desactivar.';
      return;
    }
    alta.disabled = baja.disabled = true;
    try {
      if (await Notification.requestPermission() !== 'granted') {
        estado.textContent = 'El navegador no concedió el permiso de notificaciones.';
        return;
      }
      const registro = await navigator.serviceWorker.register(worker);
      if (!registro.active) {
        estado.textContent = 'La aplicación se está preparando. Volvé a intentar en unos segundos.';
        return;
      }
      const clave = form.dataset.gestionPush.replace(/-/g, '+').replace(/_/g, '/');
      const applicationServerKey = Uint8Array.from(atob(clave), (caracter) => caracter.charCodeAt(0));
      const suscripcion = await registro.pushManager.getSubscription() ||
        await registro.pushManager.subscribe({userVisibleOnly: true, applicationServerKey});
      await guardar({...suscripcion.toJSON(), eventos});
      estado.textContent = 'Preferencias guardadas en este dispositivo.';
    } catch {
      estado.textContent = 'No se pudo activar Web Push. Revisá el permiso y la conexión.';
    } finally {
      alta.disabled = baja.disabled = false;
    }
  });

  baja.addEventListener('click', async () => {
    baja.disabled = true;
    try {
      await guardar({accion: 'desactivar'});
      const registro = admitir ? await navigator.serviceWorker.getRegistration(worker) : null;
      if (registro?.active?.scriptURL === new URL(worker, location.href).href) {
        const suscripcion = await registro.pushManager.getSubscription();
        await suscripcion?.unsubscribe();
      }
      estado.textContent = 'Notificaciones desactivadas.';
    } catch {
      estado.textContent = 'No se pudo completar la desactivación. Volvé a intentar.';
    } finally {
      baja.disabled = false;
    }
  });
})();
