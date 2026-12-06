import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {chromium, firefox, webkit, devices} from 'playwright';
import AxeBuilder from '@axe-core/playwright';

const [perfil, carpeta, motor = 'chromium'] = process.argv.slice(2);
if (!perfil || !carpeta) throw new Error('Uso: node pruebas/visual.mjs conexion.json carpeta [chromium|firefox|webkit]');
const info = JSON.parse(await readFile(perfil, 'utf8'));
await mkdir(carpeta, {recursive: true});
const opciones = motor === 'chromium' && process.platform === 'win32' ? {channel:'msedge'} : {};
const browser = await ({chromium,firefox,webkit})[motor].launch({headless:true,...opciones});
const resultados = [];
try {
  for (const viewport of [{width:1440,height:1000},{width:390,height:844}]) {
    const context = await browser.newContext({viewport, reducedMotion:'reduce'});
    await context.route('**/*', route => new URL(route.request().url()).origin === info.base ? route.continue() : route.abort());
    await context.addInitScript(() => {
      window.metrics = {lcp:null, cls:0};
      try {new PerformanceObserver((list)=>{window.metrics.lcp = list.getEntries().at(-1)?.startTime ?? null;}).observe({type:'largest-contentful-paint',buffered:true});} catch {}
      try {new PerformanceObserver((list)=>list.getEntries().forEach(e=>{if(!e.hadRecentInput)window.metrics.cls += e.value;})).observe({type:'layout-shift',buffered:true});} catch {}
    });
    for (const [nombre, ruta] of Object.entries(info.routes)) {
      const esPublica = ['login','portada','menu','foodtruck'].includes(nombre);
      await context.clearCookies();
      if (!esPublica) await context.addCookies([{name:'sessionid',value:info.session,url:info.base}]);
      const page = await context.newPage();
      const errores = [];
      page.on('pageerror', error => errores.push(error.message));
      try {
        const response = await page.goto(info.base+ruta,{waitUntil:'load',timeout:15000});
        await page.evaluate(() => document.fonts.ready);
        await page.screenshot({path:join(carpeta,nombre+'-'+viewport.width+'.png'),animations:'disabled',timeout:15000});
        const estado = await page.evaluate(() => ({
          ancho:document.documentElement.scrollWidth,
          requests:performance.getEntriesByType('resource').length,
          transferBytes:performance.getEntriesByType('resource').reduce((sum, resource) => sum + resource.transferSize, 0),
          metrics:window.metrics,
        }));
        let axe = [];
        if (['menu','login','salon','contingencia'].includes(nombre)) {
          axe = (await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze()).violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.length,selectores:v.nodes.map(n=>n.target)}));
        }
        resultados.push({nombre,viewport:viewport.width,status:response?.status(),final:new URL(page.url()).pathname,errores,axe,...estado});
      } catch (error) {
        resultados.push({nombre,viewport:viewport.width,error:error.message.split('\n')[0]});
      } finally {
        await page.close();
      }
    }
    await context.close();
  }
} finally {
  await browser.close();
  await writeFile(join(carpeta,'resultados.json'),JSON.stringify(resultados,null,2));
}
console.log(resultados.length + ' capturas solicitadas. Revisar resultados.json.');
