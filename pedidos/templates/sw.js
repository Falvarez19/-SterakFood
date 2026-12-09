'use strict';

const scope = new URL(self.registration.scope);
const privada = scope.pathname === '/gestion/';
const prefijo = privada ? 'sm-gestion-' : 'sm-carta-';
const cacheEstatica = prefijo + 'estaticos-v1';
const estaticos = /^\/static\/(?:css\/[\w.-]+\.css|script\/[\w.-]+\.js|sterak-ui\/[\w./-]+\.(?:css|js|woff2))$/;

// La versión en espera se activa por acción del usuario o al cerrar la app.
self.addEventListener('message', (event) => {
  if (event.data === 'ACTIVAR_VERSION') self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys
    .filter((name) => name.startsWith(prefijo) && name !== cacheEstatica)
    .map((name) => caches.delete(name)))).then(() => clients.claim()));
});

function offline(url) {
  const gestion = url.pathname.startsWith('/gestion/');
  const titulo = gestion ? '{{ gestion_nombre|escape|escapejs }} sin conexión' : 'Carta sin conexión';
  const detalle = gestion
    ? 'Conectate a Internet para consultar los datos sincronizados del negocio.'
    : 'Conectate a Internet para ver el menú actualizado.';
  return new Response(`<!doctype html><html lang="es"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>${titulo}</title>
    <main><h1>${titulo}</h1><p>${detalle}</p><a href="">Volver a intentar</a></main></html>`, {
    status: 503,
    headers: {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'},
  });
}

async function servirEstatico(url) {
  const cache = await caches.open(cacheEstatica);
  const existente = await cache.match(url);
  if (existente) return existente;
  const respuesta = await fetch(url, {credentials: 'omit', redirect: 'error'});
  if (respuesta.ok && !respuesta.headers.get('Cache-Control')?.includes('no-store')) {
    const llaves = await cache.keys();
    if (llaves.length >= 60) await cache.delete(llaves[0]);
    await cache.put(url, respuesta.clone());
  }
  return respuesta;
}

self.addEventListener('fetch', (event) => {
  const solicitud = event.request;
  const url = new URL(solicitud.url);
  if (solicitud.method !== 'GET' || url.origin !== scope.origin) return;
  if (solicitud.mode === 'navigate') {
    event.respondWith(fetch(solicitud).catch(() => offline(url)));
  } else if (estaticos.test(url.pathname) && /^\?v=[a-f0-9]{12}$/.test(url.search)) {
    event.respondWith(servirEstatico(url));
  }
});

const avisos = new Map([
  ['pedido', ['Hay un pedido nuevo.', 'pedidos/']],
  ['cierre', ['Hay un cierre de turno registrado.', 'caja/']],
]);

self.addEventListener('push', (event) => {
  if (!privada) return;
  let datos;
  try { datos = event.data?.json(); } catch { return; }
  const aviso = avisos.get(datos?.tipo);
  if (!aviso) return;
  event.waitUntil(self.registration.showNotification('{{ gestion_nombre|escapejs }}', {
    body: aviso[0],
    icon: '/mi-negocio/iconos/192/any.png',
    tag: 'sm-' + datos.tipo + '-' + String(datos.id).slice(0, 24),
    data: aviso[1],
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const destinos = ['pedidos/', 'caja/'];
  const ruta = destinos.includes(event.notification.data) ? event.notification.data : '';
  if (privada) event.waitUntil(clients.openWindow(new URL(ruta, scope).href));
});
