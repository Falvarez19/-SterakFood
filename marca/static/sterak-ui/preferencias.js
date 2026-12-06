(() => {
  'use strict';
  const panel = document.querySelector('[data-sui-preferencias]');
  if (!panel) return;
  const moduleSelect = panel.querySelector('[data-sui-preview-module]');
  const menu = document.getElementById('sf-r25b-menu');
  const pos = document.getElementById('sf-preview');
  const menuButton = document.getElementById('sf-r25b-show-menu');
  const posButton = document.getElementById('sf-r25b-show-pos');
  const choices = panel.querySelectorAll('[data-sui-theme-choice]');
  const publicModules = new Set(['buffet', 'foodtruck']);
  const value = (field) => panel.querySelector(`[name="ui_${field}"]`)?.value || '';
  let menuModule = 'buffet';
  let posModule = 'salon';

  function applyTheme(preview, section, density) {
    const theme = value('tema_' + section);
    preview.dataset.sfUiTema = theme;
    preview.dataset.sfUiDensidad = value('densidad_' + section) || density;
    for (const [field, token] of [['texto', 'text'], ['fondo', 'bg'], ['precios', 'prices'], ['botones', 'button']]) {
      const color = value('color_' + field);
      preview.style.setProperty('--sui-custom-' + token, /^#[\da-f]{6}$/i.test(color) ? color : 'initial');
    }
  }

  function update() {
    const section = moduleSelect.value;
    if (publicModules.has(section)) menuModule = section;
    else posModule = section;
    applyTheme(menu, menuModule, 'normal');
    applyTheme(pos, posModule, posModule === 'salon' ? 'compacta' : 'normal');
    menu.dataset.sfUiLayout = value('lista_' + menuModule);
    menu.dataset.sfUiDescripciones = value('descripciones');
    menu.dataset.sfUiSuperficie = value('superficie');
    menu.dataset.sfUiFoto = value('foto');
    menu.toggleAttribute('data-sf-ui-tradicional-fotos', value('fotos_tradicional') === 'mostrar');
    panel.querySelectorAll('[data-sui-modulo]').forEach((field) => {
      field.hidden = field.dataset.suiModulo !== section;
    });
    const theme = value('tema_' + section);
    choices.forEach((choice) => choice.setAttribute('aria-pressed', String(choice.dataset.suiThemeChoice === theme)));
  }

  function showSelectedModule() {
    (publicModules.has(moduleSelect.value) ? menuButton : posButton).click();
  }

  panel.addEventListener('input', update);
  panel.addEventListener('change', (event) => {
    update();
    if (event.target === moduleSelect || event.target.name.startsWith('ui_tema_')) showSelectedModule();
  });
  document.getElementById('sf5f-tab-apariencia').addEventListener('click', showSelectedModule);
  panel.addEventListener('click', (event) => {
    const choice = event.target.closest('[data-sui-theme-choice]');
    const themeSelect = panel.querySelector(`[name="ui_tema_${moduleSelect.value}"]`);
    if (choice) themeSelect.value = choice.dataset.suiThemeChoice;
    else if (event.target.closest('[data-sui-restore]')) {
      panel.querySelectorAll('select[name^="ui_"],input[name^="ui_color_"]').forEach((input) => { input.value = ''; });
    } else return;
    themeSelect.dispatchEvent(new Event('change', { bubbles: true }));
  });
  update();
})();
