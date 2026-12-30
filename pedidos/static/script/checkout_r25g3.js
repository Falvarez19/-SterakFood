/* R25G3: wizard and staff-only directory. No new checkout submission path. */
(()=>{
'use strict';
const $=id=>document.getElementById(id);
const form=$('form-checkout'), modal=$('modal-entrega');
const csrf=()=>document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
async function post(url, fields, signal){const r=await fetch(url,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'X-CSRFToken':csrf()},body:new URLSearchParams(fields),signal});if(!r.ok)throw Error('Consulta no disponible');return r.json();}
const chosen=(root,name)=>root.querySelector(`input[name="${name}"]:checked`)?.value;
if(form&&modal&&$('sf-entrega-next')){
  let index=0,focusBefore=null,active=false,addressRequest=null,timer=null;
  const sections=[...form.querySelectorAll('[data-checkout-step]')];
  const soloRetiro=form.dataset.soloRetiro==='true' || Boolean(form.dataset.qrMesa);
  const pasos = soloRetiro ? ['pago'] : ['entrega', 'pago'];
  const progreso = $('sf-entrega-progress');
  const error=(message='')=>{$('sf-entrega-error').textContent=message;$('sf-entrega-error').hidden=!message;};

  function show() {
    const paso = pasos[index];
    sections.forEach(seccion => { seccion.hidden = seccion.dataset.checkoutStep !== paso; });
    if (!soloRetiro) {
      const etiqueta = document.createElement('span');
      etiqueta.textContent = 'Paso ' + (index + 1) + ' de ' + pasos.length;
      const barras = document.createElement('div');
      barras.className = 'sf-entrega-bars';
      pasos.forEach((_, i) => {
        const barra = document.createElement('span');
        barra.classList.toggle('is-done', i <= index);
        barras.append(barra);
      });
      progreso.replaceChildren(etiqueta, barras);
    }
    $('sf-entrega-back').hidden = index === 0;
    $('sf-entrega-next').hidden = paso === 'pago';
    $('sf-entrega-submit').hidden = paso !== 'pago';
    error();
    const titulo = sections.find(seccion => !seccion.hidden)?.querySelector('h3');
    titulo?.setAttribute('tabindex', '-1');
    titulo?.focus();
  }

  function invalid(paso) {
    if (paso === 'entrega' || soloRetiro) {
      const modalidad = chosen(form, 'tipo_entrega');
      if (!modalidad) return 'Elegí cómo querés recibir el pedido.';
      if (!$('nombre_cliente').value.trim()) return 'Ingresá tu nombre.';
      if (modalidad === 'mesa') {
        const mesa = $('numero_mesa').value.trim();
        if (!/^\d{1,3}$/.test(mesa) || +mesa < 1 || +mesa > 200) return 'Ingresá un número de mesa válido.';
      } else if (!/^\+?[0-9 ().-]{8,20}$/.test($('telefono_cliente').value.trim())) {
        return 'Ingresá un teléfono válido con código de área.';
      }
      if (modalidad === 'domicilio' && !$('sf-direccion').value.trim()) return 'Ingresá calle y altura.';
    }
    if (paso === 'pago' && !chosen(form, 'tipo_pago')) return 'Elegí un medio de pago.';
    return '';
  }
  function next() {
    const aviso = invalid(pasos[index]);
    if (aviso) {
      error(aviso);
      return;
    }
    index++;
    show();
  }
  $('sf-entrega-next').addEventListener('click', next);
  $('sf-entrega-back').addEventListener('click', () => {
    index--;
    show();
  });
  form.addEventListener('submit', e => {
    if (index < pasos.length - 1) {
      e.preventDefault();
      e.stopImmediatePropagation();
      next();
      return;
    }
    for (const [i, paso] of pasos.entries()) {
      const aviso = invalid(paso);
      if (aviso) {
        e.preventDefault();
        e.stopImmediatePropagation();
        index = i;
        show();
        error(aviso);
        return;
      }
    }
  }, true);
  form.addEventListener('change', e => {
    if (e.target.name !== 'tipo_entrega') return;
    if (e.target.value !== 'domicilio') {
      clearTimeout(timer);
      addressRequest?.abort();
      $('sf-sugerencias')?.replaceChildren();
    }
    error();
  });
  const previousOpen=window.abrirModalEntrega;window.abrirModalEntrega=function(...args){focusBefore=document.activeElement;previousOpen.apply(this,args);if(modal.classList.contains('activo')){active=true;index=0;show();}};
  const previousClose=window.cerrarModalEntrega;window.cerrarModalEntrega=function(...args){previousClose.apply(this,args);active=false;clearTimeout(timer);addressRequest?.abort();if(focusBefore?.isConnected)focusBefore.focus();};
  modal.addEventListener('keydown',e=>{if(!active)return;if(e.key==='Escape'){e.preventDefault();window.cerrarModalEntrega();}if(e.key==='Tab'){const items=[...modal.querySelectorAll('button,input,select,textarea,[tabindex="0"]')].filter(x=>!x.disabled&&x.getClientRects().length);if(!items.length)return;const first=items[0],last=items.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}});
  async function suggest(){const q=$('sf-direccion').value.trim();const holder=$('sf-sugerencias');holder.replaceChildren();addressRequest?.abort();if(q.length<5||!/[0-9]/.test(q))return;const controller=new AbortController();addressRequest=controller;holder.textContent='Buscando…';try{const data=await post(form.dataset.direcciones,{direccion:q},controller.signal);if(controller.signal.aborted||$('sf-direccion').value.trim()!==q)return;holder.replaceChildren();for(const value of data.sugerencias||[]){const btn=document.createElement('button');btn.type='button';btn.textContent=value;btn.addEventListener('click',()=>{$('sf-direccion').value=value;holder.replaceChildren();});holder.append(btn);}if(!holder.children.length)holder.textContent='Sin coincidencias. Podés ingresar la dirección completa.';}catch(e){if(!controller.signal.aborted)holder.textContent='Búsqueda no disponible. Escribí la dirección completa.';}}
  $('sf-direccion')?.addEventListener('input',()=>{clearTimeout(timer);addressRequest?.abort();$('sf-sugerencias').replaceChildren();timer=setTimeout(suggest,650);});$('sf-buscar-direccion')?.addEventListener('click',()=>{clearTimeout(timer);suggest();});
  form.querySelectorAll('.sf-pay-logo img').forEach(img=>{const ready=()=>{if(img.naturalWidth){img.hidden=false;if(img.nextElementSibling)img.nextElementSibling.hidden=true;}};img.addEventListener('load',ready);if(img.complete)ready();});
}
const phone=$('pl-telefono'), name=$('pl-cliente'), addr=$('pl-direccion'), apt=$('pl-piso'), lookup=$('pl-buscar-cliente');
if(phone&&name&&addr&&apt&&lookup){let timer=null,request=null,seq=0,filled=null;const root=lookup.closest('fieldset');const status=$('pl-cliente-aviso');const mode=()=>chosen(root,'pl-modalidad');const update=()=>{$('pl-domicilio').hidden=mode()!=='domicilio';};root.addEventListener('change',update);update();
  async function search(){const q=phone.value.trim(),id=++seq;request?.abort();if(q.replace(/\D/g,'').length<10){status.textContent='';return;}const controller=new AbortController();request=controller;const initial=[name.value,addr.value,apt.value];status.textContent='Buscando cliente…';try{const data=await post(lookup.dataset.url,{telefono:q},controller.signal);if(id!==seq||phone.value.trim()!==q)return;if(!data.cliente){status.textContent='Cliente nuevo. Completá sus datos.';return;}const c=data.cliente;[name,addr,apt].forEach((input,i)=>{if(input.value===initial[i]&&!input.value.trim())input.value=[c.nombre,c.direccion,c.piso_depto][i]||'';});filled=[c.nombre,c.direccion,c.piso_depto];status.replaceChildren(document.createTextNode('Cliente encontrado. '));const btn=document.createElement('button');btn.type='button';btn.textContent='Usar datos guardados';btn.addEventListener('click',()=>{name.value=c.nombre;addr.value=c.direccion;apt.value=c.piso_depto;filled=[c.nombre,c.direccion,c.piso_depto];status.textContent='Datos recuperados. Confirmá la dirección.';});status.append(btn);}catch(e){if(!controller.signal.aborted)status.textContent='No se pudo consultar. Completá los datos manualmente.';}}
  phone.addEventListener('input',()=>{if(filled){[name,addr,apt].forEach((input,i)=>{if(input.value===filled[i])input.value='';});filled=null;}clearTimeout(timer);request?.abort();seq++;status.textContent='';timer=setTimeout(search,500);});lookup.addEventListener('click',()=>{clearTimeout(timer);search();});phone.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();clearTimeout(timer);search();}});
  window.sfR25ResetPosDelivery=()=>{clearTimeout(timer);request?.abort();seq++;addr.value='';apt.value='';status.textContent='';root.querySelectorAll('input[name="pl-modalidad"]').forEach(x=>x.checked=false);filled=null;$('pl-recordar').checked=true;update();};
}
})();
