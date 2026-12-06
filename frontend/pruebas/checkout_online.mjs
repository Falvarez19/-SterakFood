
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const config = JSON.parse(await readFile(process.argv[2], 'utf8'));
const base = new URL(config.base);
assert.equal(base.hostname, '127.0.0.1', 'Este recorrido requiere una instancia local de ensayo.');
const browser = await chromium.launch(process.env.SM_BROWSER_CHANNEL ? { channel: process.env.SM_BROWSER_CHANNEL } : {});
try {
  const cliente = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  let wa;
  await cliente.route('https://wa.me/**', async route => {
    wa = new URL(route.request().url());
    await route.fulfill({ contentType: 'text/plain', body: 'WhatsApp de ensayo' });
  });
  const carta = await cliente.newPage();
  await carta.clock.setFixedTime(new Date(2026, 11, 7, 13));
  await carta.goto(config.base + config.routes.menu);
  const agregar = carta.waitForResponse(r => r.url().includes('/carrito/agregar/'));
  await carta.evaluate(() => {
    const boton = document.querySelector('[data-producto-id]');
    if (boton?.dataset.productoId) window.agregarAlCarrito(Number(boton.dataset.productoId));
    else window.agregarAlCarrito(1); // Primer plato de la semilla del servidor de ensayo.
  });
  const agregado = await agregar;
  assert.equal((await agregado.json()).status, 'ok');
  await carta.evaluate(() => window.abrirCarrito());
  await carta.locator('#carrito-items .item-carrito').first().waitFor();
  await carta.getByRole('button', { name: 'Continuar', exact: true }).click();
  await carta.locator('#nombre_cliente').fill('Cliente de ensayo');
  await carta.locator('#telefono_cliente').fill('1112345678');
  await carta.locator('#sf-entrega-next').click();
  await carta.locator('#sf-entrega-next').click();
  await carta.locator('input[name="tipo_pago"][value="efectivo"]').locator('..').click();

  let primero;
  let segundo;
  await carta.route('**/procesar/', async route => {
    const respuesta = await route.fetch();
    if (!respuesta.ok()) {
      await route.fulfill({ response: respuesta });
      return;
    }
    const datos = await respuesta.json();
    if (primero === undefined) {
      primero = datos;
      await route.abort('failed');
    } else {
      segundo = datos;
      await route.fulfill({ response: respuesta });
    }
  });
  await carta.locator('#sf-entrega-submit').click();
  await carta.getByText('No pudimos confirmar el pedido').waitFor();
  await carta.locator('.swal2-confirm').click();
  await carta.locator('#sf-entrega-submit').click();
  await carta.waitForURL('**/seguimiento/*/');
  await carta.getByRole('heading', { name: 'Pedido pendiente de confirmación' }).waitFor();
  await carta.locator('#statusIcon img').waitFor();
  assert.equal(primero.pedido_id, segundo.pedido_id);
  await carta.waitForFunction(() => Boolean(document.querySelector('#seguimiento-whatsapp a')));
  assert.equal(wa?.hostname, 'wa.me');
  assert.match(wa.searchParams.get('text'), /Mi pedido:\s*\n- 1 .+\n\nTotal: \$[\d.]+/);
  assert.doesNotMatch(wa.searchParams.get('text'), /1112345678|Cliente de ensayo/);
  await carta.reload();
  await carta.getByRole('heading', { name: 'Pedido pendiente de confirmación' }).waitFor();

  const operador = await browser.newContext();
  await operador.addCookies([{ name: 'sessionid', value: config.session, url: config.base }]);
  const tablero = await operador.newPage();
  await tablero.goto(config.base + config.routes.checkout);
  const pedido = tablero.locator('#pedido-' + primero.pedido_id);
  await pedido.getByRole('link', { name: 'Aceptar pedido' }).click();
  await carta.getByRole('heading', { name: 'Estamos preparando tu pedido' }).waitFor();
  assert.match(await carta.locator('#statusIcon img').getAttribute('src'), /wok-seguimiento\.gif/);
  assert.equal(await carta.locator('#seguimiento-whatsapp').isVisible(), false);
  console.log('OK: WhatsApp interceptado, respuesta perdida, mismo pedido, recarga y aceptación en el GIF.');
} finally {
  await browser.close();
}
