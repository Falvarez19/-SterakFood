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
const temas=await page.locator('[data-sui-theme-choice]').evaluateAll(nodes=>nodes.map(node=>node.dataset.suiThemeChoice));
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
  await page.getByRole('button',{name:'Premium Glow'}).click();
  await expect(page.locator('[data-sui-preview]')).toHaveAttribute('data-sf-ui-tema','premium-glow');
  await page.screenshot({path:join(destino,'mi-negocio-selector.png'),animations:'disabled'});
} finally {
  await writeFile(join(destino,'combinaciones.json'),JSON.stringify(resultados,null,2));
  await browser.close();
}
console.log(resultados.length+' combinaciones persistidas y verificadas.');
