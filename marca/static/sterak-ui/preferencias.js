(() => {
  'use strict';
  const panel = document.querySelector('[data-sui-preferencias]');
  if (!panel) return;
  const moduleSelect = panel.querySelector('[data-sui-preview-module]');
  const preview = panel.querySelector('[data-sui-preview]');
  const choices = panel.querySelectorAll('[data-sui-theme-choice]');
  const legacy = document.getElementById('sf-tema-sistema');
  const legacyPublic = document.getElementById('sf-tema-publico');
  const mode = document.getElementById('sf-tema-publico-modo');
  const value = (field) => panel.querySelector('[name="ui_' + field + '"]')?.value;

  function update() {
    const section = moduleSelect.value;
    const carta = section === 'buffet' || section === 'foodtruck';
    const inherited = carta && mode?.value === 'personalizado' ? legacyPublic?.value : legacy?.value;
    const theme = value('tema_' + section) || inherited || 'clasico';
    preview.dataset.sfUiTema = theme;
    panel.querySelectorAll('[data-sui-modulo]').forEach((field) => { field.hidden = field.dataset.suiModulo !== section; });
    preview.dataset.sfUiLayout = value('lista_' + section) || '';
    preview.dataset.sfUiDensidad = value('densidad_' + section) || 'normal';
    preview.querySelector('[data-sui-preview-carta]').hidden = !carta;
    preview.querySelector('[data-sui-preview-operacion]').hidden = carta;
    choices.forEach((choice) => choice.setAttribute('aria-pressed', String(choice.dataset.suiThemeChoice === theme)));
    for (const [field, token] of [['texto','text'],['fondo','bg'],['precios','prices'],['botones','button']]) {
      const color = value('color_' + field);
      if (/^#[\da-f]{6}$/i.test(color)) preview.style.setProperty('--sui-' + token, color);
      else preview.style.removeProperty('--sui-' + token);
    }
  }

  panel.addEventListener('input', update);
  [legacy, legacyPublic, mode].forEach((select) => select?.addEventListener('change', update));
  panel.addEventListener('click', (event) => {
    const choice = event.target.closest('[data-sui-theme-choice]');
    if (choice) panel.querySelector('[name="ui_tema_' + moduleSelect.value + '"]').value = choice.dataset.suiThemeChoice;
    else if (event.target.closest('[data-sui-restore]')) {
      panel.querySelectorAll('select[name^="ui_"],input[name^="ui_color_"]').forEach((input) => { input.value = ''; });
    } else return;
    update();
  });
  update();
})();
