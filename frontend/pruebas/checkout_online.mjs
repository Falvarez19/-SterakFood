
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const config = JSON.parse(await readFile(process.argv[2], 'utf8'));
const base = new URL(config.base);
assert.equal(base.hostname, '127.0.0.1', 'Este recorrido requiere una instancia local de ensayo.');
const browser = await chromium.launch(process.env.SM_BROWSER_CHANNEL ? { channel: process.env.SM_BROWSER_CHANNEL } : {});
try {
  let wa;
  async function abrirCheckout(ruta) {
    const cliente = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
      timezoneId: 'America/Argentina/Buenos_Aires',
      serviceWorkers: process.env.STERAK_QA_COMPRIMIR === '1' ? 'allow' : 'block',
    });
    await cliente.route('https://wa.me/**', async route => {
      wa = new URL(route.request().url());
      await route.fulfill({ contentType: 'text/plain', body: 'WhatsApp de ensayo' });
    });
    const pagina = await cliente.newPage();
    await pagina.clock.setFixedTime(new Date('2026-12-07T13:00:00-03:00'));
    await pagina.goto(config.base + ruta);
    const contacto = pagina.locator('.sf-carta-contacto');
    await contacto.waitFor();
    const [chat] = await Promise.all([cliente.waitForEvent('page'), contacto.click()]);
    await chat.waitForURL('https://wa.me/**');
    assert.equal(wa.hostname, 'wa.me');
    assert.equal(wa.searchParams.get('text'), 'Hola, tengo una consulta.');
    await chat.close();

    const [agregado] = await Promise.all([
      pagina.waitForResponse(r => r.url().includes('/carrito/agregar/')),
      pagina.evaluate(() => {
        const boton = document.querySelector('[data-producto-id]');
        window.agregarAlCarrito(Number(boton?.dataset.productoId || 1));
      }),
    ]);
    assert.equal((await agregado.json()).status, 'ok');
    const pie = pagina.locator('.sf-qr-pedido-fijo');
    await pie.waitFor();
    const [boton, barra] = await Promise.all([contacto.boundingBox(), pie.boundingBox()]);
    assert.ok(boton.y + boton.height <= barra.y, 'WhatsApp debe quedar encima de Ver pedido.');
    await pagina.evaluate(() => window.abrirCarrito());
    await pagina.locator('#carrito-items .item-carrito').first().waitFor();
    assert.equal(await contacto.isVisible(), false);
    await pagina.getByRole('button', { name: 'Continuar', exact: true }).click();
    return pagina;
  }

  const carta = await abrirCheckout(config.routes.menu);
  const telefono = carta.locator('#telefono_cliente');
  const avanzar = carta.locator('#sf-entrega-next');
  await carta.getByText('Paso 1 de 2', { exact: true }).waitFor();
  await carta.getByText('Retirar en Buffet / Menú', { exact: true }).waitFor();
  await carta.locator('#nombre_cliente').fill('Cliente de ensayo');
  assert.equal(await telefono.isVisible(), true);
  await avanzar.click();
  await carta.getByRole('alert').getByText('Ingresá un teléfono válido con código de área.').waitFor();
  await telefono.fill('1112345678');

  const envio = carta.locator('input[name="tipo_entrega"][value="domicilio"]').locator('..');
  if (await envio.isVisible()) {
    await envio.click();
    assert.equal(await telefono.isVisible(), true);
    await avanzar.click();
    await carta.getByRole('alert').getByText('Ingresá calle y altura.').waitFor();
  }
  await carta.locator('#label-mesa').click();
  assert.equal(await telefono.isVisible(), false);
  assert.equal(await telefono.isDisabled(), true);
  await avanzar.click();
  await carta.getByRole('alert').getByText('Ingresá un número de mesa válido.').waitFor();
  await carta.locator('#numero_mesa').fill('14');
  await avanzar.click();
  await carta.getByText('Paso 2 de 2', { exact: true }).waitFor();
  assert.equal(await avanzar.isVisible(), false);
  await carta.locator('input[name="tipo_pago"][value="efectivo"]').locator('..').click();

  let cuerpoMesa;
  let primero;
  let segundo;
  await carta.route('**/procesar/', async route => {
    cuerpoMesa = route.request().postData();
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
  await carta.locator('#sf-entrega-error').getByText(/No pudimos confirmar el pedido/).waitFor();
  await carta.locator('#sf-entrega-submit').click();
  await carta.waitForURL('**/seguimiento/*/');
  await carta.getByRole('heading', { name: 'Pedido pendiente de confirmación' }).waitFor();
  await carta.locator('#statusIcon img').waitFor();
  assert.equal(primero.pedido_id, segundo.pedido_id);
  assert.match(cuerpoMesa, /name="numero_mesa"/);
  assert.doesNotMatch(cuerpoMesa, /name="telefono_cliente"|1112345678/);
  await carta.waitForFunction(() => Boolean(document.querySelector('#seguimiento-whatsapp a')));
  assert.equal(wa?.hostname, 'wa.me');
  assert.match(wa.searchParams.get('text'), /Mi pedido:\s*\n- 1 .+\n\nTotal: \$[\d.]+/);
  assert.doesNotMatch(wa.searchParams.get('text'), /1112345678|Cliente de ensayo/);
  await carta.reload();
  await carta.getByRole('heading', { name: 'Pedido pendiente de confirmación' }).waitFor();

  const operador = await browser.newContext();
  await operador.addCookies([{ name: 'sessionid', value: config.session, url: config.base }]);
  const tablero = await operador.newPage();
  await tablero.goto(config.base + config.routes.salon);
  await tablero.locator('#salon-pedidos-online-alerta').waitFor({state:'visible'});
  await tablero.getByRole('button', {name:'Ver pedidos', exact:true}).click();
  const pedido = tablero.locator('#salon-pedidos-online-dialog');
  await pedido.locator('[data-pedido="' + primero.pedido_id + '"][data-accion="preparacion"]').click();
  await carta.getByRole('heading', { name: 'Estamos preparando tu pedido' }).waitFor();
  assert.match(await carta.locator('#statusIcon img').getAttribute('src'), /wok-seguimiento\.gif/);
  assert.equal(await carta.locator('#seguimiento-whatsapp').isVisible(), false);

  const foodtruck = await abrirCheckout(config.routes.foodtruck);
  await foodtruck.getByRole('heading', { name: 'Retirar en Foodtruck' }).waitFor();
  assert.equal(await foodtruck.locator('#sf-entrega-progress').isVisible(), false);
  assert.equal(await foodtruck.locator('#sf-entrega-next').isVisible(), false);
  const confirmar = foodtruck.locator('#sf-entrega-submit');
  assert.equal(await confirmar.isVisible(), true);
  await foodtruck.locator('#nombre_cliente').fill('Cliente Foodtruck');
  await foodtruck.locator('#telefono_cliente').fill('1112345678');
  await foodtruck.locator('input[name="tipo_pago"][value="efectivo"]').locator('..').click();
  const guardar = foodtruck.waitForResponse(r => r.url().endsWith('/procesar/'));
  await confirmar.click();
  const respuesta = await guardar;
  assert.equal(respuesta.ok(), true);
  assert.match(respuesta.request().postData(), /name="telefono_cliente"/);
  await foodtruck.getByRole('heading', { name: 'Pedido pendiente de confirmación' }).waitFor();
  await tablero.goto(config.base + config.routes['mi-negocio']);
  await tablero.getByRole('link', { name: /Contacto y comprobantes digitales/ }).click();
  const selectorContacto = tablero.getByLabel('Botón de contacto en la carta');
  async function guardarContacto(modo) {
    await selectorContacto.selectOption(modo);
    await tablero.getByRole('button', { name: 'Guardar', exact: true }).click();
    await tablero.getByText('Configuración guardada.', { exact: true }).waitFor();
    assert.equal(await selectorContacto.inputValue(), modo);
  }

  await guardarContacto('llamada');
  await foodtruck.goto(config.base + config.routes.foodtruck);
  const llamar = foodtruck.getByRole('link', { name: 'Llamar a Foodtruck' });
  await llamar.waitFor();
  assert.match(await llamar.getAttribute('href'), /^tel:\+[0-9]+$/);
  assert.equal(await llamar.getAttribute('target'), null);

  await guardarContacto('desactivado');
  await foodtruck.reload();
  assert.equal(await foodtruck.locator('.sf-carta-contacto').count(), 0);
  console.log('OK: contacto configurable, llamada directa, WhatsApp y flujo de pedido en Buffet y Foodtruck.');
} finally {
  await browser.close();
}
