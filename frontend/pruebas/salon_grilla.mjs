import { readFile } from 'node:fs/promises';
import { chromium, expect } from 'playwright/test';

const config = JSON.parse(await readFile(process.argv[2], 'utf8'));
if (new URL(config.base).hostname !== '127.0.0.1') throw new Error('Usá el servidor local de ensayo.');

const browser = await chromium.launch(process.platform === 'win32' ? { channel: 'msedge' } : {});
try {
  const contexto = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  });
  await contexto.addCookies([{ name: 'sessionid', value: config.session, url: config.base }]);
  await contexto.route('**/*', ruta => new URL(ruta.request().url()).origin === config.base ? ruta.continue() : ruta.abort());
  const pagina = await contexto.newPage();

  async function arrastrar(origen, destino) {
    const rect = await origen.boundingBox();
    await pagina.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2);
    await pagina.mouse.down();
    await pagina.mouse.move(destino.x, destino.y, { steps: 12 });
    await pagina.mouse.up();
  }

  await pagina.goto(config.base + config.routes.salon);
  await pagina.getByRole('link', { name: 'Editar mesas', exact: true }).click();
  const rangos = pagina.getByLabel('Mesas visibles');
  const aplicar = pagina.getByRole('button', { name: 'Aplicar selección' });
  const guardar = pagina.getByRole('button', { name: 'Guardar distribución' });
  const estado = pagina.locator('#sf-plano-estado');
  const editor = pagina.locator('#sf-plano-config-mapa');
  const tarjetas = editor.locator('[data-sf-plano-num]');
  const treinta = editor.locator('[data-sf-plano-num="30"]');
  const freddy = editor.locator('[data-sf-plano-num="34"]');
  await expect(rangos).toHaveValue('1-100');
  await rangos.fill('50-30');
  await aplicar.click();
  await expect(estado).toContainText('rangos ascendentes');
  await expect(tarjetas).toHaveCount(100);

  await rangos.fill('30-43, 50-70, 88-99, 110-130, 178-199');
  await aplicar.click();
  await expect(tarjetas).toHaveCount(90);
  await pagina.locator('#sf-plano-mesa').selectOption('34');
  await pagina.getByLabel('Nombre opcional').fill('Freddy');
  await pagina.getByLabel('Número o código para abrir').fill('234');
  await expect(freddy).toHaveText('Freddy');
  await freddy.scrollIntoViewIfNeeded();
  const rect30 = await treinta.boundingBox();
  await arrastrar(freddy, {x: rect30.x + rect30.width / 2, y: rect30.y + rect30.height / 2});
  await expect(tarjetas.first()).toHaveAttribute('data-sf-plano-num', '34');

  await pagina.locator('#sf-plano-mesa').selectOption('43');
  await pagina.getByRole('button', { name: 'Ocultar mesa seleccionada' }).click();
  await expect(tarjetas).toHaveCount(89);
  await expect(rangos).toHaveValue('30-42, 50-70, 88-99, 110-130, 178-199');
  const verOcultas = pagina.getByRole('button', { name: 'Mostrar mesas ocultas', exact: true });
  await verOcultas.click();
  await pagina.getByLabel('Mesa oculta').selectOption('44');
  await pagina.getByRole('button', { name: 'Volver a mostrar', exact: true }).click();
  await expect(rangos).toHaveValue('30-42, 44, 50-70, 88-99, 110-130, 178-199');
  await guardar.click();
  await expect(estado).toContainText('Distribución guardada');

  await pagina.reload();
  await expect(tarjetas.first()).toHaveText('Freddy');
  await expect(tarjetas).toHaveCount(90);
  await pagina.getByRole('link', { name: 'Ir a Salón' }).click();
  const salon = pagina.locator('#sf-salon-grillas');
  const numeradas = salon.locator('#grilla-mesas');
  const mesaFreddy = numeradas.locator('[data-mesa="34"][data-sf-nombre-mesa="1"]');
  await expect(salon.locator('button[data-mesa]:visible')).toHaveCount(90);
  await expect(numeradas.locator('[data-mesa="34"]')).toHaveCount(1);
  await expect(numeradas.locator('button[data-mesa]:visible').first()).toHaveAttribute('data-mesa', '34');
  await expect(mesaFreddy).toContainText('Freddy');
  await expect(mesaFreddy).toContainText('Código 234');
  await expect(mesaFreddy).toHaveAttribute('title', /Código 234/);
  await expect(salon.locator('[data-mesa="43"]')).toBeHidden();
  await expect(salon.locator('[data-mesa="44"]')).toBeVisible();
  await pagina.getByRole('button', { name: 'Ocupadas', exact: true }).click();
  await expect(mesaFreddy).toBeHidden();
  await pagina.getByRole('button', { name: 'Todas', exact: true }).click();
  await expect(mesaFreddy).toBeVisible();
  await expect(salon.locator('[data-mesa="110"]')).toBeVisible();
  await expect(salon.locator('[data-mesa="199"]')).toBeVisible();

  const rapida = pagina.locator('#input-mesa-rapida');
  async function abrirMesa(numero, titulo, consulta = numero) {
    await rapida.fill(String(consulta));
    await rapida.press('Enter');
    await expect(pagina.locator('#swal2-title')).toHaveText('Mesa ' + numero + ' · Mozo');
    const mozo = pagina.locator('#swal-mozo-select');
    await mozo.selectOption({ label: await mozo.locator('option').last().textContent() });
    await pagina.getByRole('button', { name: 'Abrir mesa', exact: true }).click();
    await expect(pagina.locator('#salon-comanda-modal')).toBeVisible();
    await expect(pagina.locator('#titulo-mesa')).toHaveText(titulo);
  }
  await pagina.getByRole('heading', { name: 'Mesas', exact: true }).click();
  await pagina.keyboard.press('Enter');
  await expect(rapida).toBeFocused();
  await abrirMesa(34, 'Freddy');
  await expect(pagina.locator('#titulo-mesa')).toHaveClass(/sf-salon-titulo-nombre/);
  await pagina.locator('#btn-cerrar-comanda').click();
  await abrirMesa(34, 'Freddy', 'fReDdY');
  await pagina.locator('#btn-cerrar-comanda').click();
  await abrirMesa(34, 'Freddy', 234);

  await pagina.goto(config.base + config.routes['config-operativa']);
  await expect(tarjetas.first()).toHaveText('Freddy');
  await pagina.getByLabel('Vista del Salón').selectOption('plano');
  await freddy.scrollIntoViewIfNeeded();
  const anterior = await freddy.evaluate(tarjeta => tarjeta.style.getPropertyValue('--sf-plano-x'));
  const centro = await freddy.boundingBox();
  await arrastrar(freddy, {x: centro.x + centro.width / 2 + 95, y: centro.y + centro.height / 2 + 22});
  const posicion = await freddy.evaluate(tarjeta => tarjeta.style.getPropertyValue('--sf-plano-x'));
  if (posicion === anterior) throw new Error('Freddy mantuvo la posición anterior al arrastre.');
  await guardar.click();
  await expect(estado).toContainText('Distribución guardada');
  await pagina.getByRole('link', { name: 'Ir a Salón' }).click();
  await expect(numeradas).toHaveClass(/sf-salon-plano/);
  await expect(mesaFreddy).toBeVisible();
  await expect(salon.locator('[data-mesa="43"]')).toBeHidden();
  await expect.poll(() => mesaFreddy.evaluate(tarjeta => tarjeta.style.getPropertyValue('--sf-plano-x'))).toBe(posicion);
  await abrirMesa(43, 'Mesa 43');
  const cantidad = pagina.locator('#input-cant');
  await expect(cantidad).toBeFocused();
  await cantidad.press('Enter');
  const buscador = pagina.locator('#buscador');
  await expect(buscador).toBeFocused();
  await buscador.fill('1');
  await pagina.locator('#lista-sugerencias .salon-pos__sugerencia').filter({hasText: 'Café con leche'}).click();
  await expect(pagina.locator('#lista-comanda')).toContainText('Café con leche');
  await pagina.locator('#btn-cerrar-comanda').click();
  const ocupada = salon.locator('[data-mesa="43"]');
  await expect(ocupada).toHaveClass(/is-ocupada/);
  await expect(ocupada).toBeVisible();
  await pagina.locator('#salon-menu-herramientas summary').click();
  await pagina.getByRole('link', { name: /Configurar restaurante/ }).click();
  const ventana = pagina.frameLocator('#sf-admin-flotante iframe');
  await ventana.getByLabel('Vista del Salón').selectOption('cuadros');
  const cuadrosVentana = ventana.locator('#sf-plano-config-mapa [data-sf-plano-num]');
  const origenVentana = ventana.locator('#sf-plano-config-mapa [data-sf-plano-num="31"]');
  const destinoVentana = ventana.locator('#sf-plano-config-mapa [data-sf-plano-num="30"]');
  await origenVentana.scrollIntoViewIfNeeded();
  const destino = await destinoVentana.boundingBox();
  await arrastrar(origenVentana, {x: destino.x + destino.width / 2, y: destino.y + destino.height / 2});
  await expect(cuadrosVentana.nth(1)).toHaveAttribute('data-sf-plano-num', '31');
  await ventana.getByRole('button', { name: 'Guardar distribución' }).click();
  await expect(ventana.locator('#sf-plano-estado')).toContainText('Distribución guardada');
  await pagina.locator('#sf-admin-flotante').getByRole('button', { name: 'Cerrar', exact: true }).click();
  await pagina.reload();
  await expect(numeradas).not.toHaveClass(/sf-salon-plano/);
  await expect(numeradas.locator('button[data-mesa]:visible').first()).toHaveAttribute('data-mesa', '34');
  await expect(numeradas.locator('button[data-mesa]:visible').nth(1)).toHaveAttribute('data-mesa', '31');
  await expect(mesaFreddy).toBeVisible();
  await pagina.getByRole('link', { name: 'Editar mesas', exact: true }).click();
  const reorganizar = pagina.getByRole('button', { name: 'Reorganizar mesas', exact: true });
  await reorganizar.click();
  await expect(tarjetas.first()).toHaveAttribute('data-sf-plano-num', '30');
  await expect(tarjetas.nth(1)).toHaveAttribute('data-sf-plano-num', '31');
  await expect(tarjetas.last()).toHaveText('Freddy');
  await expect(tarjetas).toHaveCount(90);
  await expect(estado).toContainText('Mesas ordenadas por número o código');

  await pagina.locator('#sf-plano-mesa').selectOption('30');
  await pagina.getByLabel('Número o código para abrir').fill('501');
  const vista = pagina.getByLabel('Vista del Salón');
  await vista.selectOption('plano');
  await reorganizar.click();
  await expect(tarjetas.first()).toHaveAttribute('data-sf-plano-num', '31');
  await expect(tarjetas.first()).toHaveCSS('--sf-plano-x', '5%');
  await expect(tarjetas.nth(1)).toHaveCSS('--sf-plano-x', '14%');
  await vista.selectOption('cuadros');
  await guardar.click();
  await expect(estado).toContainText('Distribución guardada');
  await pagina.reload();
  await expect(tarjetas.first()).toHaveAttribute('data-sf-plano-num', '31');
  await expect(treinta).toHaveText('Mesa 501');
  await expect(tarjetas.last()).toHaveText('Freddy');

  await verOcultas.click();
  await pagina.getByRole('button', { name: 'Mostrar todas', exact: true }).click();
  await expect(rangos).toHaveValue('1-200');
  await expect(tarjetas).toHaveCount(200);
  await guardar.click();
  await expect(estado).toContainText('Distribución guardada');
  await pagina.getByRole('link', { name: 'Ir a Salón' }).click();
  await expect(salon.locator('button[data-mesa]:visible')).toHaveCount(200);
  console.log('OK: restaurar ocultas, reorganizar por código, plano, mesas con nombre y guardado.');
} finally {
  await browser.close();
}
