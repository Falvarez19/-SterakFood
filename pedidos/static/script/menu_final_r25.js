/* R25B4/C/D: visual enhancement, no requests, no changes to order state. */
(()=>{'use strict';
function start(){
 const root=document.getElementById('sf-r25-menu-root');if(!root)return;
 const circular=root.dataset.r254Button==='circular';
 function enhance(card){
  const add=card.querySelector('.tarjeta-pie > .btn-agregar');
  if(circular&&add&&!add.disabled){add.dataset.r254Circle='1';const title=card.querySelector('.tarjeta-cuerpo h3')?.textContent.trim()||'producto';add.setAttribute('aria-label','Agregar o elegir opciones de '+title);}
  const dialog=card.querySelector('.sf-r17-product-dialog');if(!dialog||dialog.querySelector('.sf-r25b4-detail'))return;
  const head=dialog.querySelector('.sf-r17-mod-head');if(!head)return;
  // Only build the optional detail when the existing native dialog is opened.
  const build=()=>{
   if(!dialog.open||dialog.querySelector('.sf-r25b4-detail'))return;
   const source=card.querySelector(':scope > .tarjeta-imagen img'),desc=card.querySelector(':scope > .tarjeta-cuerpo .descripcion');
   const detail=document.createElement('div');detail.className='sf-r25b4-detail';
   if(source&&source.getClientRects().length){const img=document.createElement('img');img.alt='';img.decoding='async';const src=source.currentSrc||source.getAttribute('src');if(src){try{const url=new URL(src,location.href);if(url.origin===location.origin&&['http:','https:'].includes(url.protocol)){img.src=url.href;detail.append(img);}}catch(_){/* Missing image: show description only. */}}}
   if(desc&&!desc.hidden&&desc.getClientRects().length&&desc.textContent.trim()){const p=document.createElement('p');p.textContent=desc.textContent.trim();detail.append(p);}
   if(detail.children.length)head.after(detail);
  };
  const trigger=card.querySelector('.sf-r17-preview-trigger')||add;
  trigger?.addEventListener('click',build);if(dialog.open)build();
 }
 root.querySelectorAll('.tarjeta-producto').forEach(enhance);
 // Label controls without changing the original handlers or payment validation.
 const close=document.querySelector('#carrito-sidebar .btn-cerrar');if(close)close.setAttribute('aria-label','Cerrar carrito');
 const closeCheckout=document.querySelector('#modal-entrega .btn-cerrar-modal');if(closeCheckout)closeCheckout.setAttribute('aria-label','Cerrar datos del pedido');
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
