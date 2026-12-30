// #CHAT_DE_SOPORTE
(() => {
  const open = document.querySelector('.sf-support-open');
  if (!open) return;
  const dialog = document.getElementById('sf-support');
  const form = dialog.querySelector('form');
  const input = form.elements.text;
  const submit = form.querySelector('button');
  const status = form.querySelector('[role=status]');
  const list = dialog.querySelector('ol');
  const time = new Intl.DateTimeFormat('es-AR', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'});
  let timer;
  let sending = false;
  let pending;
  let lastHistory;
  let refresh;

  function show(messages) {
    const history = JSON.stringify(messages);
    if (lastHistory === history) return;
    const nearEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
    list.replaceChildren();
    if (!messages.length) {
      const welcome = document.createElement('li');
      welcome.textContent = '¿En qué podemos ayudarte? Escribí tu consulta y volvé a este chat para leer la respuesta.';
      list.append(welcome);
    }
    for (const message of messages) {
      const item = document.createElement('li');
      item.className = message.sender === 'business' ? 'sf-support-mine' : 'sf-support-reply';
      const heading = document.createElement('small');
      heading.textContent = (message.sender === 'business' ? 'Tu negocio' : 'Soporte') + ' · ' + time.format(new Date(message.created));
      const text = document.createElement('p');
      text.textContent = message.text;
      item.append(heading, text);
      list.append(item);
    }
    if (nearEnd || sending || !lastHistory) list.scrollTop = list.scrollHeight;
    lastHistory = history;
  }

  async function request(message) {
    const options = {cache: 'no-store', mode: 'same-origin'};
    if (message) {
      options.method = 'POST';
      options.body = new FormData(form);
      options.body.set('text', message.text);
      options.headers = {'Idempotency-Key': message.id};
    } else {
      refresh = new AbortController();
      options.signal = refresh.signal;
    }
    const response = await fetch(form.action, options);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'No se pudo abrir el chat.');
    show(result.messages);
  }

  async function load() {
    if (sending || refresh || !dialog.open) return;
    try {
      await request();
      if (!pending) status.textContent = '';
    } catch (error) {
      if (error.name !== 'AbortError') status.textContent = 'No se pudo actualizar el chat. Revisá la conexión.';
    } finally {
      refresh = null;
    }
  }

  function showChat() {
    dialog.showModal();
    if (!lastHistory) status.textContent = 'Cargando conversación…';
    load();
    timer = setInterval(load, 15000);
  }
  open.addEventListener('click', showChat);
  document.querySelector('[data-support-open]')?.addEventListener('click', showChat);
  dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    clearInterval(timer);
    refresh?.abort();
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const text = input.value.trim();
    if (sending || !text) return;
    if (pending?.text !== text) pending = {id: crypto.randomUUID(), text};
    sending = true;
    refresh?.abort();
    submit.disabled = input.readOnly = true;
    status.textContent = 'Enviando…';
    try {
      await request(pending);
      pending = undefined;
      input.value = '';
      status.textContent = 'Mensaje enviado.';
    } catch (error) {
      status.textContent = error instanceof TypeError ? 'No se confirmó el envío. Tocá Enviar para reintentar.' : error.message;
    } finally {
      sending = false;
      submit.disabled = input.readOnly = false;
      if (dialog.open) input.focus();
    }
  });
})();
