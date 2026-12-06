(() => {
  'use strict';
  const dialog = document.getElementById('sui-whatsapp-dialog');
  const online = document.querySelector('[data-sui-connection]');
  if (online) {
    window.addEventListener('offline', () => { online.textContent = 'Sin conexión en este dispositivo'; });
    window.addEventListener('online', () => { online.textContent = 'Red disponible · recargá para verificar el servidor'; });
  }
  if (!dialog) return;
  const form = dialog.querySelector('[data-sui-wa-form]');
  const field = (name) => form.elements.namedItem(name);
  const preview = dialog.querySelector('[data-sui-wa-texto]');
  const status = dialog.querySelector('[data-sui-wa-estado]');
  const aviso = form.querySelector('[data-sui-wa-aviso]');
  const submit = form.querySelector('button[type="submit"]');
  const download = form.querySelector('[data-sui-wa-archivo]');
  const share = form.querySelector('[data-sui-wa-compartir]');
  const whatsapp = form.querySelector('[data-sui-wa-enlace]');
  let source, focusBefore, objectURL, file, fileAudit, deferred, previewToken, generation = 0, ready = false;

  function setStatus(text) { status.textContent = text; }
  function clearLink() {
    whatsapp.hidden = true;
    whatsapp.removeAttribute('href');
    delete whatsapp.dataset.audit;
  }
  function clearFile() {
    clearLink();
    if (objectURL) URL.revokeObjectURL(objectURL);
    file = null; objectURL = null; fileAudit = null;
    download.hidden = true; share.hidden = true;
    download.removeAttribute('href');
  }
  function setFormat() {
    submit.textContent = field('formato').value === 'texto' ? 'Preparar WhatsApp' : 'Generar archivo';
    form.querySelector('[data-sui-wa-destinatario]').hidden = field('formato').value !== 'texto';
  }
  function data() {
    return {...source, detalle: field('detalle').value, desde: field('desde').value, hasta: field('hasta').value,
      telefono: field('telefono').value.trim(), confirmar: field('confirmar').checked, vista:previewToken};
  }
  async function send(accion, extra = {}) {
    const res = await fetch(dialog.dataset.url, {
      method:'POST', credentials:'same-origin', cache:'no-store',
      headers:{'Content-Type':'application/json', 'X-CSRFToken':field('csrfmiddlewaretoken').value},
      body: JSON.stringify({...data(), ...extra, accion}),
    });
    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      const failure = new Error(error.error || (res.status === 403 ? 'El acceso venció. Volvé a ingresar al POS.' : 'No pudimos preparar la cuenta.'));
      failure.status = res.status;
      throw failure;
    }
    return res;
  }
  async function loadPreview({suggestPhone = false} = {}) {
    const current = ++generation;
    ready = false;
    submit.disabled = true;
    clearFile();
    setStatus('Cargando cuenta…');
    try {
      const res = await send('vista');
      const result = await res.json();
      if (current !== generation) return;
      preview.textContent = result.texto;
      previewToken = result.vista;
      aviso.hidden = !result.aviso;
      aviso.querySelector('span').textContent = result.aviso;
      if (suggestPhone && !field('telefono').value) field('telefono').value = result.telefono;
      ready = true;
      setStatus('');
    } catch (error) {
      if (current !== generation) return;
      setStatus(error.message);
      preview.textContent = '';
    } finally {
      if (current === generation) submit.disabled = !ready;
    }
  }
  function loadOptions(select, data) {
    while (select.length > 1) select.remove(1);
    data.forEach(({nombre, numero, telefono}) => {
      select.add(new Option(nombre, numero || telefono));
    });
  }
  async function loadPeople({initial = false} = {}) {
    const current = source;
    try {
      const url = new URL(dialog.dataset.clientes, location.href);
      url.searchParams.set('q', field('buscar').value);
      const response = await fetch(url, {cache:'no-store'});
      if (!response.ok) return;
      const result = await response.json();
      if (source !== current) return;
      if (initial) {
        loadOptions(field('frecuente'), result.frecuentes);
        field('formato').value = result.formato;
        setFormat();
      }
      loadOptions(field('cliente'), result.clientes);
    } catch { /* El ingreso manual sigue disponible. */ }
  }
  function open(trigger, info) {
    if (dialog.open) return;
    form.reset();
    setFormat();
    loadOptions(field('frecuente'), []);
    loadOptions(field('cliente'), []);
    source = info;
    previewToken = null;
    focusBefore = trigger;
    preview.textContent = '';
    aviso.hidden = true;
    form.querySelector('[data-sui-wa-periodo]').hidden = true;
    form.querySelector('[data-sui-wa-cuenta]').hidden = !['cuenta','copia_cuenta'].includes(info.origen);
    dialog.showModal();
    void loadPeople({initial:true});
    void loadPreview({suggestPhone:true});
  }
  window.sterakComprobanteAbrir = open;
  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-sui-whatsapp]');
    if (!button) return;
    open(button, {origen:button.dataset.suiWhatsapp, ref:button.dataset.ref,
      movimiento:button.dataset.movimiento, fuente:button.dataset.fuente,
      contingencia: button.dataset.contingencia === '1'});
  });
  dialog.addEventListener('close', () => {
    generation++;
    source = null;
    clearTimeout(deferred);
    clearFile();
    focusBefore?.focus({preventScroll:true});
  });
  field('telefono').addEventListener('input', clearLink);
  whatsapp.addEventListener('click', () => {
    void send('audit', {audit:whatsapp.dataset.audit, estado:'enlace_abierto'}).catch(() => {});
    setStatus('Revisá el destinatario y confirmá desde WhatsApp.');
  });
  form.addEventListener('change', (event) => {
    const {name, value} = event.target;
    if (name === 'frecuente' || name === 'cliente') { field('telefono').value = value; clearLink(); }
    if (name === 'formato') { clearFile(); setFormat(); }
    if (['detalle','desde','hasta'].includes(name)) {
      field('confirmar').checked = false;
      form.querySelector('[data-sui-wa-periodo]').hidden = field('detalle').value !== 'periodo';
      if (field('detalle').value !== 'periodo' || (field('desde').value && field('hasta').value)) {
        void loadPreview();
      } else {
        ready = false;
        submit.disabled = true;
        clearFile();
        preview.textContent = '';
        setStatus('Elegí la fecha de inicio y fin.');
      }
    }
  });
  field('buscar').addEventListener('input', () => {
    clearTimeout(deferred);
    deferred = setTimeout(loadPeople, 250);
  });
  form.querySelector('[data-sui-wa-copiar]').addEventListener('click', async () => {
    if (!ready) return;
    if (!aviso.hidden && !field('confirmar').checked) {
      setStatus('Confirmá la revisión de la copia antes de copiar el resumen.');
      return;
    }
    try {
      await navigator.clipboard.writeText(preview.textContent);
      setStatus('Resumen copiado.');
    } catch {
      const range = document.createRange();
      range.selectNodeContents(preview);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      setStatus('Seleccionamos el resumen para que puedas copiarlo.');
    }
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!ready || submit.disabled) return;
    if (!aviso.hidden && !field('confirmar').checked) { setStatus('Confirmá la revisión de la copia.'); return; }
    const format = field('formato').value;
    if (format === 'texto' && !field('telefono').value.trim()) { field('telefono').focus(); setStatus('Ingresá o elegí un número.'); return; }

    const current = generation;
    submit.disabled = true;
    setStatus(format === 'texto' ? 'Preparando WhatsApp…' : 'Generando archivo…');
    try {
      const res = await send(format === 'texto' ? 'enlace' : format);
      if (current !== generation) return;
      if (format === 'texto') {
        const result = await res.json();
        const url = new URL(result.url);
        if (url.origin !== 'https://wa.me') throw new Error('El enlace de WhatsApp es inválido.');
        whatsapp.href = url.href;
        whatsapp.dataset.audit = result.audit;
        whatsapp.hidden = false;
        whatsapp.focus();
        setStatus('Número verificado. Abrí WhatsApp para revisar el destinatario.');
      } else {
        clearFile();
        const blob = await res.blob();
        file = new File([blob], 'comprobante.' + format, {type:blob.type});
        fileAudit = res.headers.get('X-Comprobante-Accion');
        objectURL = URL.createObjectURL(file);
        download.href = objectURL;
        download.download = file.name;
        download.hidden = false;
        share.hidden = !navigator.canShare?.({files:[file]});
        setStatus('Comprobante listo.');
      }
    } catch (error) {
      if (error.status === 409) {
        field('confirmar').checked = false;
        await loadPreview();
      }
      setStatus(error.message);
    } finally {
      if (current === generation) submit.disabled = false;
    }
  });
  share.addEventListener('click', async () => {
    if (!file || !navigator.canShare?.({files:[file]})) return;
    try {
      await navigator.share({files:[file], title:'Comprobante'});
      void send('audit', {audit:fileAudit, estado:'selector_completado'}).catch(() => {});
      setStatus('El dispositivo completó la acción de compartir.');
    } catch (error) {
      if (error.name !== 'AbortError') setStatus('Guardá el archivo para adjuntarlo desde WhatsApp.');
    }
  });
})();
