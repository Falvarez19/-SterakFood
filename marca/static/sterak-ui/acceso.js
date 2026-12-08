(() => {
  'use strict';
  const form = document.querySelector('[data-sui-login]');
  if (!form) return;
  const pin = form.querySelector('input[type="password"]');
  const toggle = form.querySelector('[data-sui-toggle-pin]');
  const submit = form.querySelector('button[type="submit"]');
  const text = submit.textContent;
  let pending;
  toggle.hidden = false;
  toggle.addEventListener('click', () => {
    const visible = pin.type === 'password';
    pin.type = visible ? 'text' : 'password';
    toggle.setAttribute('aria-pressed', String(visible));
    toggle.querySelector('[data-sui-mostrar]').hidden = visible;
    toggle.querySelector('[data-sui-ocultar]').hidden = !visible;
  });
  const reset = () => {
    clearTimeout(pending);
    submit.disabled = false;
    submit.textContent = text;
  };
  form.addEventListener('submit', (event) => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    submit.disabled = true;
    submit.textContent = 'Ingresando…';
    pending = setTimeout(reset, 10000);
  });
  window.addEventListener('pageshow', reset);
})();
