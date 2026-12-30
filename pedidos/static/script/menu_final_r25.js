/* R25B4/C/D: visual enhancement, no requests, no changes to order state. */
(()=>{'use strict';
function start(){
 const root=document.getElementById('sf-r25-menu-root');if(!root)return;
 const circular=root.dataset.r254Button==='circular';
 // #FOTO_PRODUCTO · Un solo visor, con carga de la imagen grande al abrirlo.
 let visor;
 function abrirFoto(source) {
  if (!visor) {
   visor = document.createElement('dialog');
   visor.className = 'sf-foto-producto';
   visor.setAttribute('aria-labelledby', 'sf-foto-titulo');
   const title = document.createElement('h2');
   title.id = 'sf-foto-titulo';
   const close = document.createElement('button');
   close.type = 'button';
   close.textContent = 'Cerrar ×';
   const img = document.createElement('img');
   img.decoding = 'async';
   img.addEventListener('load', () => {
    if (img.naturalHeight) img.style.setProperty('--sf-foto-ratio', img.naturalWidth / img.naturalHeight);
   });
   visor.append(title, close, img);
   document.body.append(visor);
   close.addEventListener('click', () => visor.close());
   visor.addEventListener('click', event => {
    if (event.target === visor) visor.close();
   });
   visor.addEventListener('close', () => img.removeAttribute('src'));
  }
  const img = visor.querySelector('img');
  visor.querySelector('h2').textContent = source.alt;
  img.alt = source.alt;
  img.style.removeProperty('--sf-foto-ratio');
  img.onerror = () => {
   img.onerror = null;
   img.src = source.currentSrc || source.src;
  };
  img.src = source.dataset.fotoGrande;
  visor.showModal();
 }
 function botonFoto(source) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'sf-ampliar-foto';
  button.setAttribute('aria-label', 'Ampliar foto de ' + source.alt);
  button.setAttribute('aria-haspopup', 'dialog');
  button.addEventListener('click', () => abrirFoto(source));
  return button;
 }
 function enhance(card){
  const source = card.querySelector(':scope > .tarjeta-imagen img[data-foto-grande]');
  if (source && window.HTMLDialogElement) source.after(botonFoto(source));
  const add=card.querySelector('.tarjeta-pie > .btn-agregar');
  if(circular&&add&&!add.disabled){add.dataset.r254Circle='1';const title=card.querySelector('.tarjeta-cuerpo h3')?.textContent.trim()||'producto';add.setAttribute('aria-label','Agregar o elegir opciones de '+title);}
  const dialog=card.querySelector('.sf-r17-product-dialog');if(!dialog||dialog.querySelector('.sf-r25b4-detail'))return;
  const head=dialog.querySelector('.sf-r17-mod-head');if(!head)return;
  // Only build the optional detail when the existing native dialog is opened.
  const build=()=>{
   if(!dialog.open||dialog.querySelector('.sf-r25b4-detail'))return;
   const desc=card.querySelector(':scope > .tarjeta-cuerpo .descripcion');
   const detail=document.createElement('div');detail.className='sf-r25b4-detail';
   if(source&&source.getClientRects().length){const img=document.createElement('img');img.alt='';img.decoding='async';const src=source.currentSrc||source.getAttribute('src');if(src){try{const url=new URL(src,location.href);if(url.origin===location.origin&&['http:','https:'].includes(url.protocol)){img.src=url.href;detail.append(img);if(window.HTMLDialogElement)detail.append(botonFoto(source));}}catch(_){/* Missing image: show description only. */}}}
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
