import { readFile } from 'node:fs/promises';
import { chromium, expect } from 'playwright/test';

const config = JSON.parse(await readFile(process.argv[2], 'utf8'));
if (new URL(config.base).hostname !== '127.0.0.1') throw new Error('Usá el servidor local de ensayo.');
const browser = await chromium.launch(process.platform === 'win32' ? { channel: 'msedge' } : {});
try {
  const contexto = await browser.newContext({ viewport: { width: 1440, height: 900 }, serviceWorkers: 'block', reducedMotion: 'reduce' });
  await contexto.addCookies([{ name: 'sessionid', value: config.session, url: config.base }]);
  await contexto.route(url => url.origin !== config.base, ruta => ruta.abort());
  const pagina = await contexto.newPage();
  await pagina.goto(config.base + config.routes.salon);
  const root = pagina.locator('#salon-pos');
  const ruta = await root.getAttribute('data-backup-url');
  if (!ruta) throw new Error('El ensayo debe tener respaldo compartido o SQLite.');
  const respaldo = new URL(ruta, config.base).href;
  const csrf = await pagina.locator('#salon-csrf-form [name=csrfmiddlewaretoken]').inputValue();
  const leer = async () => (await pagina.request.get(respaldo)).json();
  const estadoInicial = await leer();
  const tostado = {producto_id: 2, codigo: '2', nombre: 'Tostado', precio: 1000, origen: ''};
  const datos = {
    1: {items: [{...tostado, cantidad: 3}, {producto_id: 1, codigo: '1', nombre: 'Café', precio: 900, cantidad: 1}], mozo_nombre: 'Ana'},
    2: {items: [{...tostado, cantidad: 4}], mozo_nombre: 'Luis'},
  };
  async function escribir(version, cuentas) {
    return pagina.request.post(respaldo, {
      data: {version, cuentas},
      headers: {'X-CSRFToken': csrf},
    });
  }
  expect((await escribir(estadoInicial.version, datos)).ok()).toBe(true);
  await pagina.reload();

  const numerada = pagina.locator('#grilla-mesas [data-mesa="1"] .salon-pos__mesa-numero');
  await expect(numerada).toContainText('Mesa 1');
  await expect(numerada.locator('.salon-pos__mesa-prefijo')).toBeHidden();
  expect(parseFloat(await numerada.evaluate(el => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(19);
  const libre = pagina.locator('#grilla-mesas [data-mesa="3"]');
  const colores = await libre.evaluate(el => [getComputedStyle(el).backgroundColor, getComputedStyle(el.closest('.salon-pos__mesas-panel')).backgroundColor]);
  expect(colores[0]).not.toBe(colores[1]);

  const dialogo = pagina.getByRole('dialog').filter({has: pagina.locator('#sf-traspaso-destino')});
  async function iniciar(destino) {
    await pagina.locator('#btn-traspasar-mesa').click();
    await expect(dialogo).toBeVisible();
    await dialogo.locator('#sf-traspaso-destino').selectOption(String(destino));
  }
  const confirmar = dialogo.getByRole('button', {name: 'Traspasar', exact: true});
  const cerrar = pagina.locator('#btn-cerrar-comanda');
  const titulo = pagina.locator('#titulo-mesa');
  await pagina.locator('#grilla-mesas [data-mesa="1"]').click();
  await expect(titulo).toHaveText('Mesa 1');
  await iniciar(2);
  await dialogo.locator('#sf-traspaso-modo').selectOption('productos');
  await dialogo.locator('[data-traspaso-item="0"]').fill('4');
  await confirmar.click();
  await expect(dialogo.getByText('Revisá las cantidades a mover.')).toBeVisible();
  expect((await leer()).cuentas['1'].items[0].cantidad).toBe(3);
  await dialogo.locator('[data-traspaso-item="0"]').fill('2');
  await confirmar.click();
  await expect(titulo).toHaveText('Mesa 2');
  const parcial = (await leer()).cuentas;
  expect(parcial['1'].items.map(i => i.cantidad)).toEqual([1, 1]);
  expect(parcial['1'].total).toBe(1900);
  expect(parcial['2'].items.map(i => i.cantidad)).toEqual([6]);
  expect(parcial['2'].total).toBe(6000);
  expect(parcial['2'].mozo_nombre).toBe('Luis');

  await cerrar.click();
  await pagina.locator('#grilla-mesas [data-mesa="1"]').click();
  await iniciar(3);
  await confirmar.click();
  await expect(titulo).toHaveText('Mesa 3');
  const entero = (await leer()).cuentas;
  expect(entero['1']).toBeUndefined();
  expect(entero['3'].items).toHaveLength(2);
  expect(entero['3'].total).toBe(1900);
  expect(entero['3'].mozo_nombre).toBe('Ana');
  await cerrar.click();
  await pagina.reload();
  await expect(pagina.locator('#grilla-mesas [data-mesa="3"]')).toHaveClass(/is-ocupada/);
  await expect(pagina.locator('#grilla-mesas [data-mesa="1"]')).not.toHaveClass(/is-ocupada/);

  await pagina.locator('#grilla-mesas [data-mesa="3"]').click();
  await iniciar(4);
  const otraCaja = await leer();
  otraCaja.cuentas['3'].mozo_nombre = 'Otra caja';
  expect((await escribir(otraCaja.version, otraCaja.cuentas)).ok()).toBe(true);
  // El diálogo de conflicto reemplaza al de traspaso al llegar el rechazo.
  await confirmar.evaluate(boton => boton.click());
  await expect(pagina.getByText('Protección de las mesas', {exact:true})).toBeVisible();
  const conflicto = (await leer()).cuentas;
  expect(conflicto['3'].total).toBe(1900);
  expect(conflicto['3'].mozo_nombre).toBe('Otra caja');
  expect(conflicto['4']).toBeUndefined();
  console.log('Traspaso completo y parcial, conservación de totales, recarga y conflicto CAS verificados.');
} finally {
  await browser.close();
}
