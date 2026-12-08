import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {chromium, expect} from 'playwright/test';

const [conector, destino] = process.argv.slice(2);
const info=JSON.parse(await readFile(conector,'utf8'));
await mkdir(destino,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.platform==='win32'?{channel:'msedge'}:{})});
const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block',reducedMotion:'reduce'});
await context.addCookies([{name:'sessionid',value:info.session,url:info.base}]);
await context.route('**/*', r=>new URL(r.request().url()).origin===info.base?r.continue():r.abort());
const page=await context.newPage();
const ajustes=info.base+info.routes['mi-negocio'];
await page.goto(ajustes);
const token=await page.locator('#sf-marca-form [name=csrfmiddlewaretoken]').inputValue();
const temas=await page.locator('select[name=ui_tema_buffet] option').evaluateAll(nodes=>nodes.map(node=>node.value).filter(Boolean));
const diseños=await page.locator('select[name=ui_lista_buffet] option').evaluateAll(nodes=>nodes.map(node=>node.value).filter(Boolean));
const base={csrfmiddlewaretoken:token,ui_ajustes:'1',nombre:'Buffet Club San Martín',nombre_corto:'Buffet',
  color_principal:'#167b48',color_secundario:'#30536b',color_acento:'#c89248'};
const resultados=[];
try {
  for (const [i, tema] of temas.entries()) {
    for (const [j, distribucion] of diseños.entries()) {
      const resp=await page.request.post(ajustes,{form:{...base,ui_tema_buffet:tema,ui_lista_buffet:distribucion},headers:{Referer:ajustes}});
      if (!resp.ok()) throw Error('No se pudo guardar la apariencia de ensayo.');
      await page.goto(info.base+info.routes.menu,{waitUntil:'domcontentloaded'});
      await expect(page.locator('body')).toHaveAttribute('data-sf-ui-tema',tema);
      await expect(page.locator('body')).toHaveAttribute('data-sf-ui-layout',distribucion);
      await expect(page.locator('.categoria-acordeon .tarjeta-producto').first()).toBeVisible();
      const ancho=await page.evaluate(()=>document.documentElement.scrollWidth);
      if(ancho>390) throw Error(tema+' '+distribucion+' desborda en '+ancho);
      if (j===1 || tema==='premium-glow') {
        await page.screenshot({path:join(destino,tema+'-'+distribucion+'.png'),animations:'disabled'});
      }
      resultados.push({tema,distribucion,ancho});
    }
  }
  await page.request.post(ajustes,{form:base,headers:{Referer:ajustes}});
  await page.goto(ajustes);
  await page.getByRole('tab',{name:'Apariencia'}).click();
  await expect(page.getByRole('tab')).toHaveText(['Información', 'Logos', 'Apariencia', 'Multimedia']);
  const forma = page.getByText('Forma de las tarjetas y botones', {exact: true});
  await forma.click();
  await expect(page.getByRole('group', {name: 'Forma de las fotos'})).toBeVisible();
  await forma.click();
  const previewToggle = page.getByRole('button', {name:'Vista previa',exact:true});
  await previewToggle.click();
  const menu = page.locator('#sf-r25b-menu');
  const cards = menu.locator('.sf-r25b-menu__item');
  const buffet = page.locator('[name="ui_tema_buffet"]');
  const moduleSelect = page.locator('[data-sui-preview-module]');
  await expect(moduleSelect.locator('option')).toHaveText(['Carta Buffet', 'Carta Foodtruck', 'Panel completo']);
  await expect(menu).toBeVisible();
  const baseColor = await cards.first().evaluate(el => getComputedStyle(el).backgroundColor);
  await buffet.selectOption('minimalist');
  await expect(menu).toHaveAttribute('data-sf-ui-tema', 'minimalist');
  await expect(cards.first()).toHaveCSS('background-color', 'rgb(255, 253, 248)');
  await buffet.selectOption('premium-glow');
  await expect(menu).toHaveAttribute('data-sf-ui-tema', 'premium-glow');
  await expect(cards.first()).toHaveCSS('background-color', 'rgb(29, 43, 37)');
  await moduleSelect.selectOption('foodtruck');
  await page.locator('[name="ui_tema_foodtruck"]').selectOption('editorial');
  await expect(cards.first()).toHaveCSS('background-color', 'rgb(255, 251, 243)');
  await moduleSelect.selectOption('admin');
  const pos = page.locator('#sf-preview');
  await expect(pos).toBeVisible();
  await expect(page.getByText('Detalles de las cartas', {exact: true})).toBeHidden();
  await expect(page.locator('#sf-r25b-view-tabs')).toBeHidden();
  await page.locator('[name="ui_tema_admin"]').selectOption('dark-luxury');
  await expect(pos).toHaveCSS('background-color', 'rgb(23, 22, 24)');
  await expect(pos).toContainText('Panel de control');
  await expect(page.locator('#sf-preview-modulo')).toHaveText('Panel completo');
  await moduleSelect.selectOption('buffet');
  await expect(page.getByText('Detalles de las cartas', {exact: true})).toBeVisible();
  await expect(cards.first()).toHaveCSS('background-color', 'rgb(29, 43, 37)');
  await page.screenshot({path:join(destino,'mi-negocio-selector.png'),animations:'disabled'});
  await buffet.selectOption('');
  await expect(cards.first()).toHaveCSS('background-color', baseColor);
  await page.goto(ajustes);
  await previewToggle.click();
  await expect(cards.first()).toHaveCSS('background-color', baseColor);
  await page.getByRole('tab',{name:'Apariencia'}).click();
  await buffet.selectOption('minimalist');
  await moduleSelect.selectOption('foodtruck');
  await page.locator('[name="ui_tema_foodtruck"]').selectOption('editorial');
  await moduleSelect.selectOption('admin');
  await page.locator('[name="ui_tema_admin"]').selectOption('dark-luxury');
  await page.getByRole('button',{name:'Guardar cambios'}).click();
  await expect(page.getByRole('status').getByText(/Personalización guardada/)).toBeVisible();
  for (const [route, theme] of [
    ['menu','minimalist'], ['foodtruck','editorial'], ['dashboard','dark-luxury'],
    ['checkout','dark-luxury'], ['salon','dark-luxury'], ['caja-foodtruck','dark-luxury'],
  ]) {
    await page.goto(info.base + info.routes[route]);
    await expect(page.locator('body')).toHaveAttribute('data-sf-ui-tema', theme);
  }
  await page.goto(info.base + info.routes.salon);
  const tools = page.locator('#salon-menu-herramientas');
  await tools.locator('summary').click();
  const items = tools.locator('.salon-pos__herramienta-boton');
  await expect(items).toHaveCount(6);
  await expect(items.locator('svg')).toHaveCount(6);
  for (const item of await items.all()) {
    await expect(item).toHaveCSS('text-decoration-line', 'none');
  }
} finally {
  await writeFile(join(destino,'combinaciones.json'),JSON.stringify(resultados,null,2));
  await browser.close();
}
console.log(resultados.length+' combinaciones persistidas y verificadas.');
