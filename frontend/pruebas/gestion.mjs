import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { chromium, devices, expect } from 'playwright/test';

const [conexion, salida] = process.argv.slice(2);
const info = JSON.parse(await readFile(conexion, 'utf8'));
await mkdir(salida, { recursive: true });
const browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' ? { channel: 'msedge' } : {}) });
const errores = [];
const resultados = [];
try {
  for (const [nombre, emulacion] of [['iphone', devices['iPhone 13']], ['android', devices['Pixel 7']]]) {
    const context = await browser.newContext({ ...emulacion, defaultBrowserType: 'chromium', reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', (error) => errores.push(error.message));
    await page.goto(info.base + '/gestion/');
    await expect(page).toHaveURL(/\/gestion\/acceso\/$/);
    await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('href', '/gestion/manifest.webmanifest');
    if (nombre === 'iphone') await page.screenshot({ path: join(salida, 'gestion-acceso.png') });
    await context.addCookies([{ name: 'sessionid', value: info.sesiones_gestion[nombre], url: info.base }]);
    await page.goto(info.base + '/gestion/');
    await expect(page.getByRole('heading', { name: 'Estado del negocio' })).toBeVisible();
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
    });
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.scriptURL)).toContain('/gestion/sw.js');
    const accesibilidad = await new AxeBuilder({ page }).analyze();
    const ancho = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    expect(ancho[0]).toBeLessThanOrEqual(ancho[1]);
    if (nombre === 'iphone') await page.screenshot({ path: join(salida, 'gestion-inicio.png'), fullPage: true });

    await page.getByRole('navigation').getByRole('link', { name: 'Mesas' }).click();
    await page.getByText('Mesa 17', { exact: true }).click();
    await expect(page.getByText('2 × Milanesa con papas', { exact: false })).toBeVisible();
    await page.getByRole('button', { name: 'Ver o compartir cuenta' }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.locator('[data-sui-wa-texto]')).toContainText('Milanesa');
    if (nombre === 'iphone') await page.screenshot({ path: join(salida, 'gestion-comprobante.png') });
    await page.getByRole('button', { name: 'Cerrar', exact: true }).click();
    await page.getByRole('navigation').getByRole('link', { name: 'Cuentas' }).click();
    await page.getByRole('link', { name: 'Cliente de ensayo' }).click();
    await expect(page.getByRole('heading', { name: 'Movimientos recientes' })).toBeVisible();

    const cachePrivada = await page.evaluate(async () => {
      const nombres = await caches.keys();
      const grupos = await Promise.all(nombres.map(async (nombre) => (await caches.open(nombre)).keys()));
      return grupos.flat().some((request) => /\/(gestion|dashboard|salon)\//.test(new URL(request.url).pathname));
    });
    expect(cachePrivada).toBe(false);
    await context.setOffline(true);
    await page.goto(info.base + '/gestion/caja/');
    await expect(page.getByRole('heading', { name: 'SM Gestión sin conexión' })).toBeVisible();
    await expect(page.getByText('Cliente de ensayo')).toHaveCount(0);
    await context.setOffline(false);
    await page.getByRole('link', { name: 'Volver a intentar' }).click();
    await expect(page.getByRole('heading', { name: 'Caja de la jornada' })).toBeVisible();
    const mas = page.getByRole('navigation').getByRole('link', { name: 'Más' });
    await mas.click();
    await expect(mas).toHaveAttribute('aria-current', 'page');
    await expect(page.getByRole('heading', { name: 'Operación' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Configuración' })).toBeVisible();
    const opciones = await page.locator('.gestion-opciones a').evaluateAll((enlaces) =>
      enlaces.map((enlace) => enlace.getBoundingClientRect().height));
    expect(opciones).toHaveLength(10);
    expect(opciones.every((alto) => alto >= 44)).toBe(true);
    const accesibilidadMas = await new AxeBuilder({ page }).analyze();
    expect(accesibilidadMas.violations.map((violacion) => violacion.id)).toEqual([]);
    if (nombre === 'iphone') await page.screenshot({ path: join(salida, 'gestion-mas.png') });
    await page.getByRole('link', { name: /^Historial de ventas/ }).click();
    await expect(page.getByRole('heading', { name: 'Historial de ventas' })).toBeVisible();
    await expect(mas).toHaveAttribute('aria-current', 'page');
    await mas.click();
    await page.getByText('Instalar SM Gestión', { exact: true }).click();
    await expect(page.getByText('iPhone o iPad', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await expect(page).toHaveURL(/\/gestion\/acceso\/$/);
    resultados.push({ perfil: nombre, motor: 'Chromium', ancho, accesibilidad: accesibilidad.violations.map((v) => v.id) });
    await context.close();
  }
  expect(errores).toEqual([]);
} finally {
  await writeFile(join(salida, 'gestion.json'), JSON.stringify({ resultados, errores }, null, 2));
  await browser.close();
}
