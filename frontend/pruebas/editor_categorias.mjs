import { readFile, writeFile } from 'node:fs/promises';
import { chromium, webkit, expect } from 'playwright/test';

const [ruta, salida] = process.argv.slice(2);
const config = JSON.parse(await readFile(ruta, 'utf8'));
if (new URL(config.base).hostname !== '127.0.0.1') throw new Error('Usá la base local de ensayo.');
const resultados = [];

for (const motor of [chromium, webkit]) {
  const opciones = motor === chromium && process.platform === 'win32' ? {channel: 'msedge'} : {};
  const navegador = await motor.launch(opciones);
  try {
    const contexto = await navegador.newContext({serviceWorkers: 'block', reducedMotion: 'reduce'});
    await contexto.addCookies([{name:'sessionid',value:config.session,url:config.base}]);
    await contexto.route('**/*', ruta => new URL(ruta.request().url()).origin === config.base ? ruta.continue() : ruta.abort());
    const pagina = await contexto.newPage();
    let editorCompleto;
    for (const [ancho, destino] of [[390,config.routes.dashboard],[1280,config.routes.editores + '?sf_modal=1'],[320,config.routes.dashboard]]) {
      await pagina.setViewportSize({width:ancho,height:900});
      await pagina.goto(config.base + destino);
      if (destino === config.routes.dashboard) await pagina.locator('#btn-tab-menu').click();
      const boton = pagina.locator('button.menu-admin-btn--editar[data-nombre="Limonada"]').first();
      await expect(boton).toBeAttached();
      editorCompleto = await boton.getAttribute('data-url');
      const contenedor = boton.locator('xpath=ancestor::details[1]');
      if (await contenedor.getAttribute('open') === null) await contenedor.locator('summary').first().click();
      await boton.click();
      const modal = pagina.getByRole('dialog', {name:'Editar producto'});
      const campo = modal.locator('.categoria-picker__trigger');
      await expect(campo).toBeVisible();
      await expect(modal.locator('#editor-categoria')).toHaveCSS('opacity','0');
      await campo.click();
      await expect(campo).toHaveAttribute('aria-expanded','true');
      await expect(modal.getByRole('searchbox', {name:'Buscar categoría'})).toBeFocused();
      await pagina.keyboard.press('Escape');
      await expect(campo).toBeFocused();
      await expect(campo).toHaveAttribute('aria-expanded','false');
      await expect(modal).toBeVisible();
      const campoCategorias = modal.locator('.producto-categorias-mostrador');
      const buffet = campoCategorias.locator('details').filter({has:pagina.getByText(/Buffet/)}).first();
      await buffet.locator('summary').click();
      const dos = buffet.getByRole('checkbox');
      await dos.nth(0).check();
      await dos.nth(1).check();
      await expect(buffet.locator('summary')).toContainText('2 seleccionadas');
      const guardado = pagina.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith(editorCompleto));
      await modal.getByRole('button', {name:'Guardar cambios'}).click();
      expect((await (await guardado).json()).status).toBe('ok');
      await expect(modal).toBeHidden();
      await expect(boton).toHaveAttribute('data-categorias-mostrador', /\d+:\d+,\d+:\d+/);
      await boton.click();
      await expect(buffet.locator('input:checked')).toHaveCount(2);
      await modal.getByRole('button',{name:'Cancelar'}).click();
      resultados.push({navegador:motor.name(), ancho, ruta:destino, categorias:2});
    }
    await pagina.goto(config.base + editorCompleto);
    const resumen = pagina.locator('.producto-categorias-mostrador summary').filter({hasText:'Buffet'});
    await expect(resumen).toContainText('2 seleccionadas');

    await pagina.setViewportSize({width:1280,height:900});
    await pagina.goto(config.base + config.routes.salon);
    await pagina.getByRole('link', {name:'Menú y precios', exact:true}).click();
    const ventana = pagina.locator('#sf-admin-flotante');
    await expect(ventana).toBeVisible();
    const catalogo = ventana.frameLocator('iframe');
    const editar = catalogo.locator('button.menu-admin-btn--editar[data-nombre="Limonada"]').first();
    await expect(editar).toBeAttached();
    const lista = editar.locator('xpath=ancestor::details[1]');
    if (await lista.getAttribute('open') === null) await lista.locator('summary').first().click();
    await editar.click();
    const editor = catalogo.getByRole('dialog', {name:'Editar producto'});
    const selector = editor.locator('.categoria-picker__trigger');
    await selector.click();
    await catalogo.getByRole('searchbox', {name:'Buscar categoría'}).press('Escape');
    await expect(editor).toBeVisible();
    await expect(selector).toBeFocused();
    await expect(editor.locator('.producto-categorias-mostrador summary').filter({hasText:'Buffet'}))
      .toContainText('2 seleccionadas');
    await selector.press('Escape');
    await expect(editor).toBeHidden();
    await expect(ventana).toBeVisible();
    resultados.push({navegador:motor.name(), ancho:1280, ruta:config.routes.salon, categorias:2});
    await contexto.close();
  } finally {
    await navegador.close();
  }
}
await writeFile(salida, JSON.stringify(resultados,null,2));
console.log('Edición por mostrador verificada en ambos accesos y en el formulario completo.');
