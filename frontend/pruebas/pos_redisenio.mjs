import { readFile, mkdir } from 'node:fs/promises';
import { chromium, expect } from 'playwright/test';
import assert from 'node:assert/strict';

const config = JSON.parse(await readFile(process.argv[2], 'utf8'));
const destino = process.argv[3];
const modalidad = process.argv[4] || 'web';
assert.equal(new URL(config.base).hostname, '127.0.0.1');
await mkdir(destino, { recursive: true });
const browser = await chromium.launch(process.platform === 'win32' ? {channel:'msedge'} : {});
const context = await browser.newContext({ viewport: {width:1920,height:1080}, serviceWorkers:'block', reducedMotion:'reduce' });
await context.addCookies([{name:'sessionid',value:config.session,url:config.base}]);
const errors = [];
const blocked = [];
let impresiones = 0;
let cobros = 0;
let endpoints = {};
try {
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.origin !== config.base) { blocked.push(url.origin); return route.abort(); }
    if (url.pathname === endpoints.print) {
      const body = route.request().postDataJSON();
      assert.equal(String(body.mesa), '50');
      assert.equal(body.items.length,20);
      impresiones++;
      return route.fulfill({json:{status:'ok',ticket_id:12345}});
    }
    if (url.pathname === endpoints.status) return route.fulfill({json:{status:'ok',estados:{12345:'impreso'}}});
    if ([endpoints.charge, endpoints.fiscal, endpoints.anular].includes(url.pathname) && route.request().method() === 'POST') {
      cobros++;
      return route.abort();
    }
    return route.continue();
  });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  const grid = page.locator('#grilla-mesas');
  const modal = page.locator('#salon-comanda-modal');
  const rapid = page.locator('#input-mesa-rapida');
  const quantity = page.locator('#input-cant');
  const search = page.locator('#buscador');
  const rows = page.locator('#lista-comanda .salon-pos__fila-pos');
  const card = grid.locator('[data-mesa="50"]');
  const wait = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const mode = async (value, inModal=false) => {
    await page.locator((inModal ? '#salon-comanda-modal' : '.navbar') + ' [data-sf-modo="' + value + '"]').click();
    await expect(page.locator('html')).toHaveAttribute('data-sf-modo-interno', value);
    await expect(page.locator('body')).toHaveAttribute('data-theme', value);
    await wait();
  };
  async function checkGrid() {
    await expect(grid.locator('button[data-mesa]:visible')).toHaveCount(108);
    await expect(grid.locator('[data-sf-nombre-mesa]:visible')).toHaveCount(8);
    const data = await grid.evaluate(grid => {
      const visible = [...grid.querySelectorAll('button[data-mesa]')].filter(el=>!el.hidden);
      const ids = visible.map(el=>el.dataset.mesa);
      const rect = visible.map(el=>el.getBoundingClientRect());
      const r = grid.getBoundingClientRect();
      return {unique:new Set(ids).size, last:Math.max(...rect.map(el=>el.bottom)), min:Math.min(...rect.map(el=>el.width)),
        bottom:r.bottom, docHeight:document.documentElement.scrollHeight, docWidth:document.documentElement.scrollWidth,
        width:innerWidth,height:innerHeight, columns:getComputedStyle(grid).gridTemplateColumns.split(' ').length};
    });
    assert.equal(data.unique,108);
    assert.ok(data.last<=data.height+1, JSON.stringify(data));
    assert.ok(data.docWidth<=data.width+1,JSON.stringify(data));
    console.log(modalidad,'grilla',data);
  }
  async function checkModal() {
    await expect(rows).toHaveCount(20);
    const geometry = await page.evaluate(()=>{
      const wrap = document.querySelector('.salon-pos__tabla-wrap');
      const m = document.querySelector('#salon-comanda-modal');
      const r = m.getBoundingClientRect();
      const table = wrap.getBoundingClientRect();
      const last = document.querySelector('#lista-comanda .salon-pos__fila-pos:last-child').getBoundingClientRect();
      const header = document.querySelector('.salon-pos__lista-head').getBoundingClientRect();
      const action = document.querySelector('.salon-pos__actionbar--pos').getBoundingClientRect();
      const total = document.querySelector('#total-cuenta').getBoundingClientRect();
      const top = document.elementFromPoint(r.left+10,r.top+10);
      return {ratioW:r.width/innerWidth,ratioH:r.height/innerHeight,tableBottom:table.bottom,lastBottom:last.bottom,
        firstTop:header.top,footerBottom:action.bottom,totalTop:total.top,modalBottom:r.bottom,
        tableOverflow:wrap.scrollHeight-wrap.clientHeight,horizontal:wrap.scrollWidth-wrap.clientWidth,
        rowHeight:last.height,topIsModal:m.contains(top),footerRows:new Set([...document.querySelectorAll('.salon-pos__actionbar--pos button')].filter(el=>!el.hidden).map(el=>Math.round(el.getBoundingClientRect().top))).size};
    });
    assert.ok(geometry.ratioW>=.92 && geometry.ratioW<=.96);
    assert.ok(geometry.ratioH>=.88 && geometry.ratioH<=.94);
    assert.ok(geometry.lastBottom<=geometry.tableBottom+1,JSON.stringify(geometry));
    assert.ok(geometry.footerBottom<=geometry.modalBottom && geometry.totalTop>=0);
    assert.ok(geometry.tableOverflow<=1 && geometry.horizontal<=1, JSON.stringify(geometry));
    assert.ok(geometry.topIsModal && geometry.footerRows===1, JSON.stringify(geometry));
    console.log(modalidad,'comanda',geometry);
  }
  await page.goto(config.base+config.routes.salon);
  await expect(grid).toBeVisible();
  endpoints = await page.locator('#salon-pos').evaluate(el=>({
    print:el.getAttribute('data-print-url'), status:el.getAttribute('data-print-status-url'),
    charge:el.getAttribute('data-charge-url'), fiscal:el.getAttribute('data-fiscal-emit-url'), anular:el.getAttribute('data-anular-url'),
  }));
  for (const viewport of [{width:1920,height:1080},{width:1366,height:768}]) {
    await page.setViewportSize(viewport);
    for(const value of ['light','dark']) {
      await mode(value); await checkGrid();
      await page.screenshot({path:destino+'/'+modalidad+'-salon-'+viewport.width+'-'+value+'.png'});
    }
  }
  await page.locator('[data-sf-filtro-mesa="cuenta"]').click();
  await expect(grid.locator('button[data-mesa]:visible')).toHaveCount(8);
  await page.locator('[data-sf-filtro-mesa="todas"]').click();
  await expect(grid.locator('button[data-mesa]:visible')).toHaveCount(108);
  await rapid.fill('50');await rapid.press('Enter');
  if (await page.locator('#swal-mozo-select').isVisible()) {
    await page.locator('#swal-mozo-select').selectOption({index:1});
    await page.getByRole('button',{name:'Abrir mesa',exact:true}).click();
  }
  await expect(modal).toBeVisible();
  await expect(quantity).toBeFocused();
  await expect(card).toHaveClass(/is-actual/);
  for(let n=1;n<=20;n++){
    await quantity.fill('1'); await quantity.press('Enter');
    await expect(search).toBeFocused();
    await search.fill(String(800+n)); await search.press('Enter');
    await expect(rows).toHaveCount(n);
  }
  await expect(page.locator('#total-cuenta')).toHaveText('$41.000');
  for (const viewport of [{width:1366,height:768},{width:1920,height:1080}]) {
    await page.setViewportSize(viewport);
    for (const value of ['light','dark']) {
      await quantity.fill('3'); await quantity.focus();
      await mode(value,true);
      await expect(quantity).toBeFocused(); await expect(quantity).toHaveValue('3');
      await expect(page.locator('#total-cuenta')).toHaveText('$41.000');
      await checkModal();
      await page.screenshot({path:destino+'/'+modalidad+'-comanda-'+viewport.width+'-'+value+'.png'});
    }
  }
  await quantity.fill('1');
  await rows.first().locator('[data-action=sumar]').click();
  await expect(page.locator('#total-cuenta')).toHaveText('$42.100');
  await rows.first().locator('[data-action=restar]').click();
  await expect(page.locator('#total-cuenta')).toHaveText('$41.000');
  await quantity.focus(); await page.keyboard.press('F2');
  await rows.first().locator('[data-action=seleccionar]').click();
  await expect(rows.first()).toHaveClass(/is-seleccionado/);
  await mode('light',true);
  await expect(rows.first()).toHaveClass(/is-seleccionado/);
  await page.locator('#btn-pago-parcial').click();
  await expect(rows.first()).not.toHaveClass(/is-seleccionado/);
  await quantity.fill('..'); await quantity.press('Enter');
  await expect.poll(()=>impresiones).toBe(1);
  await expect(card).toHaveClass(/ticket-impreso/);
  await expect(modal).toBeVisible();
  await page.locator('#btn-cerrar-comanda').click();
  await expect(card).toHaveCSS('background-color', 'rgb(226, 239, 255)');
  await page.screenshot({path:destino+'/'+modalidad+'-salon-ticket-claro.png'});
  await mode('dark');
  await expect(card).toHaveCSS('background-color', 'rgb(32, 59, 88)');
  await page.screenshot({path:destino+'/'+modalidad+'-salon-ticket-oscuro.png'});
  await mode('light');
  await rapid.fill('50'); await rapid.press('Enter');
  await expect(rows).toHaveCount(20);
  await page.locator('#btn-accion-principal').click();
  await expect(page.locator('.swal2-popup')).toBeVisible();
  await expect(page.locator('#swal2-title')).toContainText('Cobrar');
  await expect(page.locator('.swal2-popup')).toHaveCSS('opacity', '1');
  await page.screenshot({path:destino+'/'+modalidad+'-cobro-claro.png'});
  await page.locator('.swal2-cancel').click();
  await mode('dark',true);
  await page.locator('#btn-accion-principal').click();
  await expect(page.locator('.swal2-popup')).toBeVisible();
  await expect(page.locator('.swal2-popup')).toHaveCSS('opacity', '1');
  await page.screenshot({path:destino+'/'+modalidad+'-cobro-oscuro.png'});
  await page.locator('.swal2-cancel').click();
  // A cuenta más extensa: desplazamiento interno real, sin perder el pie.
  for (let n=21;n<=22;n++){
    await quantity.fill('1'); await quantity.press('Enter'); await search.fill(String(800+n)); await search.press('Enter');
    await expect(rows).toHaveCount(n);
  }
  await page.setViewportSize({width:1366,height:768});
  await expect(rows.last()).toContainText('22');
  await expect(page.locator('#btn-accion-principal')).toBeInViewport();
  await page.locator('#btn-cerrar-comanda-inferior').click();
  await expect(modal).toBeHidden(); await expect(rapid).toBeFocused();
  await expect(card).toHaveClass(/is-ocupada/);
  await expect(card).toHaveCSS('background-color', 'rgb(65, 50, 27)');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-sf-modo-interno','dark');
  await rapid.fill('50'); await rapid.press('Enter');
  await expect(modal).toBeVisible(); await expect(rows).toHaveCount(22);
  await page.locator('#btn-cerrar-comanda').click();
  await page.goto(config.base+config.routes.dashboard+'?tab=caja');
  await expect(page.locator('#tab-caja')).toBeVisible();
  await page.locator('#btn-tab-cuentas').click();
  await expect(page.locator('#tab-cuentas')).toBeVisible();
  await page.locator('#btn-tab-config').click();
  await expect(page.locator('.sf-config-grupos section')).toHaveCount(6);
  await page.goto(config.base+config.routes.impresoras);
  await expect(page.locator('html')).toHaveAttribute('data-sf-modo-interno','dark');
  await page.locator('[data-sf-modo=light]').click();
  await expect(page.locator('html')).toHaveAttribute('data-sf-modo-interno','light');
  await page.goto(config.base+config.routes.menu);
  await expect(page.locator('html')).not.toHaveAttribute('data-sf-modo-interno',/./);
  await page.goto(config.base+config.routes.salon);
  await expect(page.locator('html')).toHaveAttribute('data-sf-modo-interno','light');
  const estado = await context.storageState();
  const reabierto = await browser.newContext({storageState:estado,serviceWorkers:'block'});
  try {
    await reabierto.route('**/*', route => new URL(route.request().url()).origin === config.base ? route.continue() : route.abort());
    const ventana = await reabierto.newPage();
    await ventana.goto(config.base+config.routes.salon);
    await expect(ventana.locator('html')).toHaveAttribute('data-sf-modo-interno','light');
  } finally {
    await reabierto.close();
  }
  assert.deepEqual(errors,[]);
  assert.equal(cobros,0);
  console.log('OK',modalidad,'20 filas, recuperación de 22, modo local, filtros, F2, ticket simulado, cobro sin confirmar, navegación. Bloqueos externos:',blocked.length);
} finally {
  await browser.close();
}
