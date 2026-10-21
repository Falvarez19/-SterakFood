(function(){
 const box=document.getElementById('smqr-items'); if(!box)return;
 const t=(tag,cls,value)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(value!==undefined)e.textContent=String(value);return e;};
 const fmt=(x)=>{try{return new Date(x).toLocaleString('es-AR');}catch(e){return x||'—';}};
 const money=(v)=>{const n=Number(v);return Number.isFinite(n)?n.toLocaleString('es-AR',{style:'currency',currency:'ARS'}):String(v);};
 async function load(){
  try{
   const response=await fetch(box.dataset.url,{cache:'no-store',credentials:'same-origin'});
   if(!response.ok)throw new Error('No se pudo consultar el POS local (HTTP '+response.status+')');
   const data=await response.json();
   document.getElementById('smqr-total').textContent=data.total_guardados;
   const home=document.getElementById('smqr-home-sync');
   if(home)home.textContent=`Pedidos QR guardados: ${data.total_guardados} · ${data.ultima_conexion?'Última conexión '+fmt(data.ultima_conexion):'Sin sincronizar'}`;
   document.getElementById('smqr-last').textContent=data.ultima_conexion?fmt(data.ultima_conexion):'Nunca';
   const badge=document.getElementById('smqr-badge');
   const stale=!data.ultima_conexion || Date.now()-new Date(data.ultima_conexion).getTime()>120000;
   badge.textContent=data.ultimo_error?'Sin conexión: muestra datos guardados':stale?'Sin actualización reciente':'Conectado a Render';
   badge.classList.toggle('smqr-error',!!data.ultimo_error||stale);
   box.replaceChildren();
   if(!data.pedidos.length){box.appendChild(t('p','','Todavía no hay pedidos QR copiados. Configurá la sincronización en el lanzador.'));return;}
   for(const p of data.pedidos){
     const c=t('article','smqr-order'),head=t('div','smqr-order-head');
     head.appendChild(t('strong','',`Pedido web #${p.id} · ${money(p.total)}`));
     head.appendChild(t('span','',p.estado||'Sin estado'));
     c.appendChild(head);
     c.appendChild(t('div','smqr-order-meta',`${fmt(p.fecha)} · ${p.mostrador||'Mostrador general'} · ${p.entrega||'Retiro'}${p.mesa?' · Mesa '+p.mesa:''}`));
     c.appendChild(t('div','smqr-order-meta',`${p.cliente||'Sin nombre'}${p.telefono?' · '+p.telefono:''} · Pago: ${p.tipo_pago||'Sin especificar'}`));
     if(['mercadopago','nave'].includes((p.tipo_pago||'').toLowerCase()) && p.estado==='pendiente')
       c.appendChild(t('div','smqr-order-meta','Pago digital pendiente: no asumir acreditación.'));
     const ul=t('ul','smqr-items-list');
     for(const i of p.productos||[]){const li=t('li','',`${i.cantidad} × ${i.nombre} — ${money(i.precio)}`);if((i.opciones||[]).length)li.appendChild(t('small','',' · '+i.opciones.join(' · ')));ul.appendChild(li);}
     c.appendChild(ul);box.appendChild(c);
   }
  }catch(e){document.getElementById('smqr-badge').textContent='Error al consultar estado local';document.getElementById('smqr-badge').classList.add('smqr-error');}
 }
 document.addEventListener('DOMContentLoaded',load);setInterval(load,20000);
})();
