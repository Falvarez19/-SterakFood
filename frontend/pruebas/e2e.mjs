import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {chromium, firefox, webkit, devices, expect} from 'playwright/test';

const [ruta, salida, motor='chromium', modo='web'] = process.argv.slice(2);
const perfil = JSON.parse(await readFile(ruta, 'utf8'));
await mkdir(salida, {recursive:true});
const browser = await ({chromium,firefox,webkit})[motor].launch({
  headless:true,...(motor==='chromium'&&process.platform==='win32'?{channel:'msedge'}:{})
});
const resultados = [];
async function caso(nombre, ejecutar) {
  try { await ejecutar(); resultados.push({nombre,ok:true}); }
  catch (error) { resultados.push({nombre,ok:false,error:error.message.split('\n').slice(0,7).join('\n')}); }
}
async function sesion(contexto, nombre) {
  const page=await contexto.newPage();
  await page.goto(perfil.base+perfil.routes[nombre],{waitUntil:'load'});
  return page;
}
async function contexto(options={}) {
  const c=await browser.newContext({acceptDownloads:true,reducedMotion:'reduce',serviceWorkers:'block',...options});
  await c.addCookies([{name:'sessionid',value:perfil.session,url:perfil.base}]);
  await c.route('**/*', route=> {
    const destino = new URL(route.request().url());
    return destino.origin===perfil.base ? route.continue() : route.abort();
  });
  return c;
}
try {
  await caso('ancho 320 a 2560 y navegación de ambas cartas', async () => {
    const c=await contexto();
    for (const nombre of ['menu','foodtruck']) {
      const page=await sesion(c,nombre);
      await expect(page.locator('.categoria-acordeon').first().locator('.tarjeta-producto').first()).toBeVisible();
      for(const width of [320,360,375,390,393,414,430,768,1024,1280,1366,1440,1920,2560]) {
        await page.setViewportSize({width,height:900});
        const ancho = await page.evaluate(()=>document.documentElement.scrollWidth);
        if (ancho > width) throw new Error(nombre + ' sobrepasa ' + width + ' con ' + ancho);
      }
      await page.locator('.sf-qr-categorias button').last().click();
      await expect(page.locator('.categoria-acordeon').last().locator('.tarjeta-producto').first()).toBeVisible();
      await page.getByRole('searchbox',{name:'Buscar productos'}).fill('Limonada');
      await expect(page.locator('.tarjeta-producto:visible')).toContainText('Limonada');
      await expect(page.locator('.sf-qr-pedido-fijo')).toBeHidden();
      await page.close();
    }
    await c.close();
  });

  if (modo==='web') {
    await caso('contingencia en celular, PDF y PNG con revisión de la fecha', async () => {
      const c=await contexto(devices[motor==='webkit' ? 'iPhone 13' : 'Pixel 7']);
      const page=await sesion(c,'contingencia');
      await page.getByRole('heading',{name:'Mesa 17'}).locator('..').getByRole('button',{name:'Ver cuenta'}).click();
      const dialog=page.getByRole('dialog',{name:'Enviar por WhatsApp'});
      await expect(dialog.locator('[data-sui-wa-texto]')).toContainText('Milanesa con papas');
      await expect(dialog.locator('[data-sui-wa-texto]')).toContainText('29.600');
      await dialog.locator('select[name="formato"]').selectOption('pdf');
      await dialog.getByRole('button',{name:'Generar PDF'}).click();
      await expect(dialog.locator('[data-sui-wa-estado]')).toContainText('Confirmá');
      await dialog.locator('[name=confirmar]').check();
      await dialog.getByRole('button',{name:'Generar PDF'}).click();
      await expect(dialog.getByRole('link',{name:'Guardar PDF'})).toBeVisible();
      await page.screenshot({path:join(salida,'comprobante-mesa.png')});
      await dialog.locator('select[name="formato"]').selectOption('png');
      await dialog.getByRole('button',{name:'Generar archivo'}).click();
      await expect(dialog.locator('[download]')).toHaveAttribute('download','comprobante.png');
      await dialog.getByRole('button',{name:'Cerrar'}).click();
      await expect(dialog).toBeHidden();
      await c.close();
    });
  }
  await caso('cuenta corriente, saldo parcial, validación del teléfono y enlace supervisado', async () => {
    const c=await contexto({viewport:{width:1366,height:900}});
    await c.addInitScript(() => {
      Object.defineProperty(navigator, 'canShare', {value: ({files}) => files[0].type === 'application/pdf'});
      Object.defineProperty(navigator, 'share', {value: async ({files}) => {
        window.pdfCompartido = {nombre:files[0].name, firma:await files[0].slice(0, 4).text()};
      }});
    });
    const page=await sesion(c,'cuentas');
    const card=page.locator('#cuenta-'+perfil.account);
    await card.locator('summary').click();
    const movimiento = card.locator('.cuenta-movimiento').filter({has:page.getByRole('button',{name:'Comprobante del pago'})}).first();
    for (const width of [320,390,1366]) {
      await page.setViewportSize({width,height:900});
      await expect(movimiento.getByRole('button',{name:'Comprobante del pago'})).toBeVisible();
      const medidas = await movimiento.evaluate(fila=>{
        const boton = fila.querySelector('[data-sui-whatsapp="pago"]').getBoundingClientRect();
        const historial = fila.closest('.cuenta-historial');
        const borde = fila.getBoundingClientRect();
        return {ancho:document.documentElement.scrollWidth,desborda:historial.scrollWidth>historial.clientWidth,
          fuera:boton.left<borde.left || boton.right>borde.right};
      });
      if (medidas.ancho>width || medidas.desborda || medidas.fuera) throw Error('El historial de Cuentas desborda en '+width+' px.');
    }
    await card.getByRole('button',{name:'Enviar por WhatsApp'}).click();
    const dialog=page.getByRole('dialog');
    await expect(dialog.locator('[data-sui-wa-texto]')).toContainText('9.500');
    await expect(dialog.locator('[download]')).toHaveAttribute('download','estado-de-cuenta.pdf');
    await dialog.getByRole('button',{name:'Compartir PDF'}).click();
    await expect.poll(() => page.evaluate(() => window.pdfCompartido)).toEqual({nombre:'estado-de-cuenta.pdf', firma:'%PDF'});
    await dialog.locator('select[name="detalle"]').selectOption('saldo');
    await expect(dialog.locator('[data-sui-wa-texto]')).not.toContainText('Consumo de ensayo');
    await dialog.locator('select[name="formato"]').selectOption('texto');
    await dialog.locator('input[name=telefono]').fill('111');
    await dialog.getByRole('button',{name:'Preparar WhatsApp'}).click();
    await expect(dialog.locator('[data-sui-wa-estado]')).toContainText(/número/i);
    await dialog.locator('input[name=telefono]').fill('011 15 2345-6789');
    await dialog.getByRole('button',{name:'Preparar WhatsApp'}).click();
    await expect(dialog.getByRole('link',{name:'Abrir WhatsApp'})).toHaveAttribute('href',/^https:\/\/wa\.me\//);
    await page.screenshot({path:join(salida,'whatsapp-cuenta.png')});
    await c.close();
  });
  await caso('Salón POS, Enter, mozo y botón digital junto a Ticket', async () => {
    const c=await contexto({viewport:{width:1440,height:900}});
    await c.addInitScript(() => Object.defineProperty(navigator, 'canShare', {value: () => false}));
    const page=await sesion(c,'salon');
    await page.keyboard.press('Enter');
    await expect(page.locator('#input-mesa-rapida')).toBeFocused();
    await page.keyboard.type('2');
    await page.keyboard.press('Enter');
    const mozo=page.locator('#swal-mozo-select');
    await expect(mozo).toBeVisible();
    const value=await mozo.locator('option').last().getAttribute('value');
    await mozo.selectOption(value);
    await page.locator('.swal2-confirm').click();
    await expect(page.locator('#sui-whatsapp-mesa')).toBeVisible();
    await expect(page.locator('#btn-imprimir-mesa')).toBeVisible();
    await page.screenshot({path:join(salida,'ventana-mesa.png')});
    const productos = page.locator('#buscador');
    await productos.fill('Limonada');
    await productos.press('Enter');
    await page.locator('#sui-whatsapp-mesa').click();
    const dialog = page.getByRole('dialog',{name:'Enviar por WhatsApp'});
    await expect(dialog.locator('[data-sui-wa-texto]')).toContainText('Limonada');
    const guardar = dialog.getByRole('link',{name:'Guardar PDF'});
    await expect(guardar).toHaveAttribute('download','ticket-mesa-2.pdf');
    const descarga = page.waitForEvent('download');
    await guardar.click();
    const pdf = await descarga;
    const destino = join(salida, 'ticket-mesa-2.pdf');
    await pdf.saveAs(destino);
    expect((await readFile(destino)).subarray(0, 4).toString()).toBe('%PDF');
    await dialog.locator('[name=telefono]').fill('011 15 2345-6789');
    await dialog.locator('[name=telefono]').press('Tab');
    await expect(dialog.getByRole('link',{name:'Abrir WhatsApp'})).toHaveAttribute('href','https://wa.me/5491123456789');
    await c.close();
  });
  if (modo === 'web') {
    await caso('Más opciones en el panel móvil, por encima del buscador y con cierre por teclado', async () => {
      const c = await contexto({ viewport: { width: 390, height: 900 } });
      try {
        const page = await sesion(c, 'dashboard');
        await page.locator('#btn-tab-menu').click();
        const buscador = page.locator('#buscador-menu-admin');
        const disparador = page.locator('#sf-panel-nav-toggle');
        const menu = page.locator('#sf-panel-nav-menu');
        const opciones = menu.locator('button, a');
        for (const width of [320, 390, 720]) {
          await page.setViewportSize({ width, height: 900 });
          await expect(buscador).toBeVisible();
          const antes = await buscador.boundingBox();
          await disparador.click();
          await expect(menu).toBeVisible();
          await expect(opciones.first()).toHaveCSS('min-height', '44px');
          const cuadro = await menu.boundingBox();
          expect(cuadro.width).toBeLessThanOrEqual(208);
          expect(cuadro.x).toBeGreaterThanOrEqual(0);
          expect(cuadro.x + cuadro.width).toBeLessThanOrEqual(width);
          expect((await buscador.boundingBox()).y).toBe(antes.y);
          expect(await opciones.evaluateAll(items => items.every(item => {
            const rect = item.getBoundingClientRect();
            return rect.height >= 44 && item.contains(document.elementFromPoint(
              rect.left + rect.width / 2, rect.top + rect.height / 2
            ));
          }))).toBe(true);
          await page.keyboard.press('Escape');
          await expect(menu).toBeHidden();
          await expect(disparador, 'Escape devuelve el foco a Más opciones').toBeFocused();
          await disparador.click();
          await disparador.click();
          await expect(menu).toBeHidden();
          await disparador.click();
          await page.locator('.navbar').click({position:{x:3,y:3}});
          await expect(menu).toBeHidden();
        }
        await disparador.click();
        await menu.getByRole('button', { name: 'Mostradores' }).press('Enter');
        await expect(menu).toBeHidden();
        await expect(disparador, 'La selección con teclado devuelve el foco a Más opciones').toBeFocused();
        await page.locator('#btn-tab-config').click();
        await expect(page.locator('#tab-config')).toBeVisible();
      } finally {
        await c.close();
      }
    });
  }
  if (modo === 'web' && motor === 'chromium') {
    await caso('Historial filtra por fecha y estado fiscal sin escribir ventas', async () => {
      const c = await contexto({viewport:{width:1440,height:900}});
      const ventasEnsayo = [
          {id:1,fecha:'06/12/2026 12:10',fecha_iso:'2026-12-06',mesa:'17',mozo:'Mozo de ensayo',medio:'efectivo',total:'8400',estado_fiscal:'autorizada'},
          {id:2,fecha:'05/12/2026 17:30',fecha_iso:'2026-12-05',mesa:'51',mozo:'Mozo de ensayo',medio:'debito',total:'1700',estado_fiscal:'sin_factura'},
      ];
      await c.route(/\/salon\/api\/historial-ventas-6f12f\//, route => {
        const todas = new URL(route.request().url()).searchParams.get('fecha') === 'todas';
        const ventas = todas ? ventasEnsayo : ventasEnsayo.slice(0,1);
        return route.fulfill({json:{status:'ok',fecha_hoy:'2026-12-06',ventas,
          resumen_periodo:{fecha:todas?'':'2026-12-06',cantidad_cobros:ventas.length,cobrado:todas?'10100':'8400',
            a_cuenta:'0',facturado:'8400',cantidad_facturas:1,anuladas:{cantidad:0,importe:'0'}},
          anulaciones:[],pagina_anuladas:1,hay_mas_anuladas:false}});
      });
      const page = await sesion(c,'salon');
      await page.locator('#sf12f-ver-historial').click();
      await expect(page.locator('[data-sf12f-ticket]')).toHaveCount(1);
      await page.locator('#sui-hist-todas').click();
      await expect(page.locator('[data-sf12f-ticket]')).toHaveCount(2);
      await page.screenshot({path:join(salida,'historial.png')});
      await page.locator('#sui-hist-hoy').click();
      await expect(page.locator('[data-sf12f-ticket]')).toHaveCount(1);
      await page.locator('#sui-hist-fiscal').selectOption('sin_factura');
      await expect(page.locator('#sf12f-r41-tabla')).toContainText('No hay cobros');
      await c.close();
    });
  }
  if (modo==='desktop') {
    await caso('Caja Foodtruck funciona con toda salida a Internet bloqueada', async () => {
      const c=await contexto({viewport:{width:1366,height:900}});
      const page=await sesion(c,'caja-foodtruck');
      await page.getByRole('button',{name:'Nuevo pedido'}).click();
      await page.locator('#pl-cantidad').fill('2');
      await page.locator('#pl-cantidad').press('Enter');
      await expect(page.locator('#pl-buscar')).toBeFocused();
      await page.locator('#pl-buscar').fill('Limonada');
      await page.locator('#pl-buscar').press('Enter');
      await expect(page.locator('#pl-total')).toContainText('7.800');
      await expect(page.locator('#pl-cantidad')).toBeFocused();
      await expect(page.locator('#pl-carrito')).toContainText('Limonada');
      await page.locator('#pl-cliente').fill('Prueba offline');
      await page.locator('#pl-enviar').click();
      await expect(page.locator('#pl-aviso')).toContainText(/(Pedido local|guardado)/i);
      await page.screenshot({path:join(salida,'foodtruck-local.png')});
      await c.close();
    });
  }
} finally {
  await browser.close();
  await writeFile(join(salida,'e2e.json'),JSON.stringify(resultados,null,2));
}
console.log(JSON.stringify(resultados,null,2));
if (resultados.some(result=>!result.ok)) process.exitCode=1;
