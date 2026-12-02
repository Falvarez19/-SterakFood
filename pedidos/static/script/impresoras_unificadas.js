/* SterakFood 6F.9 R2. Misma experiencia Web y Desktop, sin guardar dos veces. */
(function(){
  'use strict';
  const url='http://127.0.0.1:8765/desktop/operaciones/impresoras/detectadas/';
  document.querySelectorAll('[data-sf9-row]').forEach(function(row){
    const modes=[...row.querySelectorAll('[data-sf9-method]')];
    if(!modes.length)return;
    function refresh(){
      const mode=modes.find(el=>el.type!=='radio'||el.checked);
      if(!mode)return;
      row.querySelectorAll('[data-sf9-kind]').forEach(el=>{
        el.hidden=el.dataset.sf9Kind!==mode.value;
        if(row.classList.contains('sf175-addform')){
          el.querySelectorAll('input').forEach(input=>{input.required=!el.hidden;});
        }
      });
      const test=row.querySelector('.sf9-testbutton');
      if(test)test.disabled=mode.value==='off';
    }
    modes.forEach(mode=>mode.addEventListener('change',refresh));refresh();
  });
  document.querySelectorAll('.sf9-testbutton').forEach(button=>{
    button.addEventListener('click',e=>{
      if(button.closest('.sf175-row'))return;
      if(!window.confirm('¿Enviar UNA prueba NO FISCAL a la impresora ya guardada de este sector?'))e.preventDefault();
    });
  });
  document.querySelectorAll('.sf175-row').forEach(form=>{
    form.addEventListener('submit',e=>{
      const accion=e.submitter?.value;
      if(accion!=='probar'&&accion!=='eliminar')return;
      const msg=accion==='probar'?'¿Enviar UNA prueba no fiscal a la configuración guardada?':'¿Quitar este registro de SterakFood?';
      if(!window.confirm(msg)){e.preventDefault();return;}
      let confirm=form.querySelector('input[name="confirmar"]');
      if(!confirm){confirm=document.createElement('input');confirm.type='hidden';confirm.name='confirmar';form.appendChild(confirm);}
      confirm.value='si';
    });
  });
  const dialog=document.getElementById('sf175-add-dialog');
  const open=document.getElementById('sf175-open');
  if(dialog&&open){
    open.addEventListener('click',()=>{if(!dialog.open){dialog.showModal();dialog.querySelector('[name="nombre"]').focus();}});
    dialog.querySelectorAll('[data-sf175-close]').forEach(b=>b.addEventListener('click',()=>dialog.close()));
    // Escape closes only this nested dialog, not the enclosing POS iframe.
    document.addEventListener('keydown',e=>{
      if(dialog.open&&e.key==='Escape'){e.preventDefault();e.stopPropagation();dialog.close();}
    },true);
    dialog.addEventListener('close',()=>open.focus());
  }
  const btn=document.getElementById('sf9-detect');
  if(!btn)return;
  btn.addEventListener('click',async()=>{
    btn.disabled=true;
    const status=document.getElementById('sf9-detect-msg');
    status.textContent='Consultando impresoras instaladas en esta PC...';
    try{
      const local=(location.hostname==='127.0.0.1'||location.hostname==='localhost');
      const resp=await fetch(local?'/desktop/operaciones/impresoras/detectadas/':url,{method:'GET',mode:'cors',credentials:local?'same-origin':'omit',cache:'no-store'});
      const data=await resp.json();
      if(!resp.ok||!data.ok)throw new Error('El agente local no respondió.');
      const list=document.getElementById('sf9-win-printers');
      list.replaceChildren();
      (Array.isArray(data.impresoras)?data.impresoras:[]).forEach(p=>{
        if(!p.nombre)return;
        const opt=document.createElement('option');opt.value=p.nombre;opt.label=p.conexion||'Windows';list.appendChild(opt);
      });
      const count=document.getElementById('sf9-count');
      if(count)count.textContent=list.children.length+' detectadas';
      status.textContent='Elegí o escribí el nombre en cada destino.';
    }catch(err){
      status.textContent='No se pudo acceder a Desktop desde este navegador. Ingresá el nombre Windows o IP manualmente.';
    }finally{btn.disabled=false;}
  });
}());
