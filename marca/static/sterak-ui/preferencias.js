(() => {
  'use strict';
  const panel = document.querySelector('[data-sui-preferencias]');
  if (!panel) return;
  const form = panel.closest('form');
  const moduleSelect = panel.querySelector('[data-sui-preview-module]');
  const menu = document.getElementById('sf-r25b-menu');
  const pos = document.getElementById('sf-preview');
  const caption = document.getElementById('sf-preview-modulo');
  const appearanceTab = document.getElementById('sf5f-tab-apariencia');
  const menuButton = document.getElementById('sf-r25b-show-menu');
  const posButton = document.getElementById('sf-r25b-show-pos');
  const publicModules = new Set(['buffet', 'foodtruck']);
  const panelHelp = document.getElementById('sf-sui-panel-ayuda');
  const value = (field) => panel.querySelector(`[name="ui_${field}"]`)?.value || '';
  let menuModule = 'buffet';


  function applyTheme(preview, section, density) {
    const legacy = form.elements.tema_sistema.value;
    const fallback = section !== 'admin' && form.elements.tema_publico_modo.value === 'personalizado'
      ? form.elements.tema_publico.value : legacy;
    const theme = value('tema_' + section) || fallback;
    preview.dataset.sfUiTema = theme;
    preview.dataset.sfUiDensidad = value('densidad_' + section) || density;
    for (const [field, token] of [['texto', 'text'], ['fondo', 'bg'], ['precios', 'prices'], ['botones', 'button']]) {
      const color = value('color_' + field);
      preview.style.setProperty('--sui-custom-' + token, /^#[\da-f]{6}$/i.test(color) ? color : 'initial');
    }
  }

  // #COLORES_INTERFAZ · vacío hereda el tema, incluso cuando se elige negro.
  const controls = panel.querySelectorAll('[data-color-control]');
  const tokens = { texto: '--sui-text', fondo: '--sui-bg', precios: '--sui-text', botones: '--sui-button' };

  function updatePickers(preview) {
    const style = getComputedStyle(preview);
    controls.forEach((control) => {
      const field = control.querySelector('input[type=hidden]');
      const picker = control.querySelector('input[type=color]');
      const color = field.value || style.getPropertyValue(tokens[control.dataset.colorControl]).trim();
      if (/^#[0-9a-f]{6}$/i.test(color)) picker.value = color;
      control.querySelector('button').disabled = !field.value;
    });
  }

  controls.forEach((control) => {
    const field = control.querySelector('input[type=hidden]');
    const picker = control.querySelector('input[type=color]');
    const choose = () => { field.value = picker.value; };
    picker.addEventListener('input', choose);
    picker.addEventListener('change', choose);
    control.querySelector('button').addEventListener('click', () => {
      field.value = '';
      field.dispatchEvent(new Event('change', { bubbles: true }));
    });
  });

  function update() {
    const section = moduleSelect.value;
    const publicSection = publicModules.has(section);
    if (publicSection) menuModule = section;
    panelHelp.hidden = publicSection;
    applyTheme(menu, menuModule, 'normal');
    applyTheme(pos, 'admin', 'normal');
    updatePickers(publicSection ? menu : pos);
    menu.dataset.sfUiLayout = value('lista_' + menuModule);
    menu.dataset.sfUiDescripciones = value('descripciones');
    menu.dataset.sfUiSuperficie = value('superficie');
    menu.dataset.sfUiFoto = value('foto');
    menu.dataset.sfUiBrillo = value('brillo');
    menu.toggleAttribute('data-sf-ui-tradicional-fotos', value('fotos_tradicional') === 'mostrar');
    panel.querySelectorAll('[data-sui-modulo]').forEach((field) => {
      field.hidden = field.dataset.suiModulo !== section;
    });
    form.querySelectorAll('[data-sui-cartas]').forEach((group) => {
      group.hidden = !publicSection;
    });
  }

  function showSelectedModule() {
    (publicModules.has(moduleSelect.value) ? menuButton : posButton).click();
    caption.textContent = moduleSelect.selectedOptions[0].textContent;
  }

  panel.addEventListener('input', update);
  panel.addEventListener('change', () => {
    update();
    showSelectedModule();
  });
  appearanceTab.addEventListener('click', showSelectedModule);
  appearanceTab.addEventListener('focus', showSelectedModule);
  const previewToggle = form.querySelector('.sf-brand__5f-preview-toggle');
  previewToggle.addEventListener('click', () => {
    requestAnimationFrame(() => {
      if (previewToggle.getAttribute('aria-expanded') === 'true') {
        document.getElementById('sf5f-preview').scrollIntoView({ block: 'start' });
      }
    });
  });
  form.addEventListener('invalid', (event) => {
    const details = event.target.closest('details');
    if (details) details.open = true;
  }, true);
  panel.querySelector('[data-sui-restore]').addEventListener('click', () => {
    panel.querySelectorAll('select[name^="ui_"],input[name^="ui_color_"]').forEach((input) => {
      input.value = '';
    });
    const themeSelect = panel.querySelector(`[name="ui_tema_${moduleSelect.value}"]`);
    themeSelect.dispatchEvent(new Event('change', { bubbles: true }));
  });
  update();
})();
