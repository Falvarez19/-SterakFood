/* R25B1 — progressive enhancement; no API calls or form submission interception. */
(()=>{'use strict';
const form=document.getElementById('sf-marca-form'),root=form?.closest('.sf-brand--5f'),select=document.getElementById('sf-r25-diseno'),menu=document.getElementById('sf-r25b-menu'),pos=document.getElementById('sf-preview');
if(!root||!select||!menu||!pos)return;
const get=id=>document.getElementById(id),field=n=>form.elements.namedItem(n),q=(s,p=root)=>p.querySelector(s);
const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e;};
const labels={original:['Original','Menú tradicional'],sterak_20:['Cuadrícula','Moderna'],sterak_25:['Creativo','Fotos destacadas'],sterak_30:['Vidrio y luz','Translúcido'],sterak_40:['Carta elegante','Editorial']};
const palettes={original:['#151c23','#222c37','#f0f5fa','#b8c0c8','#ff9b53','#17202a','#3c4a59','#222c37'],sterak_20:['#f4f4f0','#fff','#142c45','#586575','#153754','#fff','#dce1e4','#102b45'],sterak_25:['#fbf0e4','#fffaf3','#19223c','#665b51','#ffbc36','#182137','#eadaca','#16243f'],sterak_30:['#101b2b','#202e40e8','#f3f5f9','#c0cbd8','#e7b66a','#1d2028','#516178','#18273b'],sterak_40:['#faf8f1','#faf8f1','#142a3d','#60594e','#a78650','#142a3d','#ded5c3','#102538']};
const existing={clasico:['#0c0d0f','#17191d','#f5f5f5','#aeb5bc','#ff9b53','#111','#34363b','#17191d'],azulado:palettes.original,crema:['#f2ebdf','#fff9ef','#44382c','#665c50','#a65b20','#fff','#d9cbb7','#44382c'],blanco:['#fff','#f4f5f6','#222','#626973','#a34e19','#fff','#dadde1','#272c33'],bosque:['#101b17','#1c3027','#edf6ee','#acc4b6','#ff9b53','#111','#3b5748','#1c3027'],vino:['#21151d','#33212d','#faedf2','#d2b6c4','#ff9b53','#111','#604052','#33212d'],salvia:['#e9efe7','#f8fbf5','#293b30','#52665a','#365d42','#fff','#c4d1c5','#293b30']};
const group=select.closest('.sf6a-group'),choices=make('div','sf-r25b-options');choices.setAttribute('role','group');choices.setAttribute('aria-label','Elegí un diseño de menú');
for (const [id, label] of Object.entries(labels)) {
  const button = make('button', 'sf-r25b-option');
  button.type = 'button';
  button.dataset.design = id;
  const thumb = make('span', 'sf-r25b-thumb');
  thumb.dataset.d = id;
  thumb.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < 3; i++) thumb.append(make('i'));
  button.append(thumb, make('strong', '', label[0]), make('small', '', label[1]));
  button.addEventListener('click', () => {
    select.value = id;
    select.dispatchEvent(new Event('change', { bubbles: true }));
  });
  choices.append(button);
}
if(group){group.after(choices);group.hidden=true;}
// The native select remains in the form; visible buttons update it. Without JS the original select remains available.
const oldNote=q('.sf-r25-design>small');if(oldNote)oldNote.textContent='Elegí un diseño y revisá la vista previa. Al guardar, se aplica a las cartas que usan el diseño compartido.';
const helps=[['sf-logo-archivo','Se usa sobre fondos oscuros. PNG, JPG o WebP · hasta 2 MB.'],['sf-logo-claro','Para fondos claros. Si no cargás otro, usamos el principal. Hasta 2 MB.'],['sf6a-bg','Imagen detrás del menú. PNG, JPG o WebP · hasta 5 MB.'],['sf6a-hero','Imagen adicional debajo de la cabecera. Hasta 3 MB y 80 cuadros.']];
for(const [id,help] of helps){const input=get(id);if(!input)continue;const h=make('small','sf-r25b-help',help);h.id=id+'-r25b-help';input.before(h);input.setAttribute('aria-describedby',[input.getAttribute('aria-describedby'),h.id].filter(Boolean).join(' '));const status=make('span','sf-r25b-help');status.setAttribute('role','status');input.after(status);input.addEventListener('change',()=>{status.textContent=input.files?.[0]?'Archivo elegido: '+input.files[0].name+' · falta guardar.':'';});}
const media=get('sf5f-panel-multimedia');if(media){
 const bgZone=get('sf6a-bg')?.closest('.sf6a-file-zone'),coverZone=get('sf6a-hero')?.closest('.sf6a-file-zone');
 const overlay=get('sf6a-overlay')?.closest('.sf6a-group'),color=get('sf6a-bgcolor')?.closest('.sf6a-group'),show=field('menu_mostrar_portada')?.closest('label');
 if(bgZone&&overlay&&color)bgZone.append(overlay,color);if(coverZone&&show)coverZone.append(show);
}
const logoMain=q('.sf-brand__logo-frame--dark img'),logoLight=q('.sf-brand__logo-frame--light img');
const urls={logo:logoMain?.getAttribute('src')||menu.dataset.logo,light:logoLight?.getAttribute('src')||menu.dataset.light,bg:menu.dataset.background||'',cover:menu.dataset.coverUrl};
const limits={logo:2*1024*1024,logo_claro:2*1024*1024,archivo_fondo_menu:5*1024*1024,archivo_portada_menu:3*1024*1024};
const mediaSelect=get('sf-media-puesto');
const mediaGroups=form.querySelectorAll('[data-media-puesto]');
const screen=form.querySelector('[data-sui-preview-module]');
// #DISENO_CARTA · La distribución de cada mostrador tiene prioridad sobre el diseño común.
select.addEventListener('change', () => {
  const distribution = field('ui_lista_' + screen?.value);
  if (distribution?.value) {
    distribution.value = '';
    distribution.dispatchEvent(new Event('change', { bubbles: true }));
  }
  view('menu');
});
for (const group of mediaGroups) {
  for (const input of group.querySelectorAll('input[type=file]')) {
    limits[input.name] = input.name.endsWith('_cabecera') ? 5*1024*1024 : 3*1024*1024;
  }
}
const temp=new Map();
function local(name){const input=field(name),f=input?.files?.[0],old=temp.get(name);if(old&&old.file===f)return old.url;if(old){URL.revokeObjectURL(old.url);temp.delete(name);}if(!f||f.size>limits[name]||!['image/jpeg','image/png','image/webp',...(name==='archivo_portada_menu'||name.endsWith('_carga')||name.endsWith('_cocina')?['image/gif']:[])].includes(f.type))return '';const url=URL.createObjectURL(f);temp.set(name,{file:f,url});return url;}
const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
const lightThemes=new Set(['crema','blanco','salvia','minimalist','delivery','editorial']);
// R25B2 — palette precedence and direct access to the existing background uploader.
const paletteBox=field('menu_paleta_diseno'),paletteNote=make('p','sf-r25b-help');paletteNote.setAttribute('role','status');paletteBox.closest('label').after(paletteNote);
const backgroundShortcut=make('button','sf-r25b-bg-shortcut','Cambiar fondo de la carta');backgroundShortcut.type='button';backgroundShortcut.addEventListener('click',()=>{get('sf5f-tab-multimedia')?.click();const input=get('sf6a-bg');if(input){input.focus();input.scrollIntoView({block:'center',behavior:'instant'});}});paletteNote.after(backgroundShortcut);
const colorNames=['color_principal','color_secundario','color_acento'],defaultColors=['#FF6600','#FF6600','#FF8533'];
function customPalette(){const v=colorNames.map(n=>field(n)?.value?.toUpperCase());return v.every(x=>/^#[0-9A-F]{6}$/.test(x||''))&&v.some((x,i)=>x!==defaultColors[i])?v:null;}
function ink(hex){const rgb=hex.slice(1).match(/../g).map(x=>parseInt(x,16)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4);return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]>.179?'#000':'#fff';}
const useCustom=new Set([...colorNames,'tema_sistema','tema_publico','tema_publico_modo']);
function changePalette(e){if(useCustom.has(e.target.name)&&select.value!=='original')paletteBox.checked=false;}
form.addEventListener('input',changePalette,true);form.addEventListener('change',changePalette,true);
const colorsBlock=q('.sf-brand__colors');if(colorsBlock){const note=make('p','sf-r25b-help','Principal: botones. Secundario: barra del pedido. Acento: bordes y detalles.');colorsBlock.before(note);}
// R25B3: match the server allowlist; never interpolate a free-form font.
const fontsR25B3={original:null,editorial:'"Cambria", "Liberation Serif", Georgia, serif',bistro:'"Verdana", "DejaVu Sans", Arial, sans-serif',compacta:'"Arial Narrow", "Liberation Sans Narrow", "Roboto Condensed", Arial, sans-serif',moderna:'"Trebuchet MS", "Segoe UI", Arial, sans-serif',clasica:'Georgia, "Times New Roman", serif',elegante:'"Palatino Linotype", "Book Antiqua", Georgia, serif',cursiva:'"Segoe Script", "Brush Script MT", cursive',caligrafica:'"Lucida Handwriting", "Snell Roundhand", "Apple Chancery", "URW Chancery L", "Brush Script MT", cursive',suave:'"Segoe UI", "Century Gothic", sans-serif'};
function typographyR25B3(){
 const choice=field('menu_fuente')?.value||'original',font=Object.hasOwn(fontsR25B3,choice)?fontsR25B3[choice]:null;
 menu.dataset.customFont=font?'1':'0';
 if(font)menu.style.setProperty('--sf-r25-font',font);else menu.style.removeProperty('--sf-r25-font');
 for(const [name,variable,low,high,fallback] of [['menu_titulo_px','--sf-r25-title',20,62,32],['menu_producto_px','--sf-r25-product',12,30,17],['menu_descripcion_px','--sf-r25-desc',11,24,14],['menu_precio_px','--sf-r25-price',12,36,18]]){
  const value=Number(field(name)?.value||fallback);menu.style.setProperty(variable,Math.max(low,Math.min(high,Number.isFinite(value)?value:fallback))+'px');
 }
}
// R25B4: mirror the server geometry rules; never submit a form or change a price.
function geometryR25B4(){
 const layout=menu.dataset.sfUiLayout?'original':select.value,auto=field('menu_formas_auto')?.checked!==false,manual=!auto||layout==='original';
 const photo=field('menu_forma_foto')?.value||'auto',style=field('menu_boton_estilo')?.value||'normal';
 menu.dataset.geometry=manual?'manual':'auto';menu.dataset.photoShape=['auto','square','rounded','circle'].includes(photo)?photo:'auto';
 menu.dataset.buttonShape=manual?style:'auto';
 menu.dataset.motion=field('menu_animaciones')?.checked&&!reduced.matches?'1':'0';
 const radius=Math.max(0,Math.min(30,Number(field('menu_borde_px')?.value||0)));
 menu.style.setProperty('--r254-radius',radius+'px');
 menu.style.setProperty('--r254-button-radius',style==='redondo'?'999px':style==='recto'?'3px':style==='circular'?'50%':radius+'px');
 menu.style.setProperty('--r254-shadow',field('menu_sombra_tarjetas')?.checked?'0 5px 16px #0003':'none');
 const color=field('menu_color_boton')?.value;
 if(!auto&&/^#[0-9a-f]{6}$/i.test(color||'')){menu.style.setProperty('--r254-button',color);menu.style.setProperty('--r254-ink',ink(color));}
 else {menu.style.removeProperty('--r254-button');menu.style.removeProperty('--r254-ink');}
 const note=get('sf-r25b4-mode-note');if(note)note.textContent=layout==='sterak_40'?'Elegance conserva sus líneas finas sin cajas ni sombras.':manual?'Tus ajustes de bordes, sombras y botones se aplican al menú.':'El diseño conserva sus formas. Si cambiás un ajuste manual, se activa la personalización.';
 const shape=get('sf-r25b4-photo');if(shape)q('#sf-r25b4-photo-options')?.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.shape===shape.value)));
}
const shapeSelect=get('sf-r25b4-photo');
if(shapeSelect){const group=make('div','sf-r25b4-photo-options');group.id='sf-r25b4-photo-options';group.setAttribute('role','group');group.setAttribute('aria-label','Forma de las fotos');for(const [value,label] of [['auto','Automática'],['square','Cuadrada'],['rounded','Redondeada'],['circle','Circular']]){const b=make('button','sf-r25b4-photo-option');b.type='button';b.dataset.shape=value;const sample=make('span','sf-r25b4-photo-sample');sample.setAttribute('aria-hidden','true');b.append(sample,make('strong','',label));b.addEventListener('click',()=>{shapeSelect.value=value;shapeSelect.dispatchEvent(new Event('change',{bubbles:true}));});group.append(b);}shapeSelect.after(group);shapeSelect.hidden=true;shapeSelect.previousElementSibling?.classList.add('sf-r25b4-native-label');}
const settings4=get('sf5f-panel-tarjetas');if(settings4){const note=make('p','sf-r25b-help');note.id='sf-r25b4-mode-note';note.setAttribute('role','status');settings4.append(note);}
const manualFields4=new Set(['menu_borde_px','menu_boton_estilo','menu_sombra_tarjetas','menu_color_boton']);
for(const event of ['input','change'])form.addEventListener(event,e=>{if(manualFields4.has(e.target.name)){const auto=field('menu_formas_auto');if(auto)auto.checked=false;}},true);
function render(){typographyR25B3();geometryR25B4();const d=menu.dataset.sfUiLayout?'original':(Object.hasOwn(labels,select.value)?select.value:'original'),moduleTheme=field('ui_tema_'+(screen?.value==='foodtruck'?'foodtruck':'buffet'))?.value,own=field('menu_paleta_diseno')?.checked&&d!=='original',general=field('tema_sistema')?.value,theme=moduleTheme||(field('tema_publico_modo')?.value==='personalizado'?field('tema_publico')?.value:general);
const p=!own&&menu.dataset.sfUiTema?['var(--sui-bg)','var(--sui-surface)','var(--sui-text)','var(--sui-muted)','var(--sui-button)','var(--sui-button-text)','var(--sui-line)','var(--sui-surface)']:[...(own?palettes[d]:(existing[theme]||existing.azulado))];
const custom=customPalette();
if(!own&&custom){
  p[4]=custom[0];p[5]=ink(custom[0]);p[6]=custom[2];p[7]=custom[1];
}
const buttonColor=field('ui_color_botones')?.value;
if(buttonColor)pos.style.setProperty('--preview-button-ink',ink(buttonColor));
else pos.style.removeProperty('--preview-button-ink');
if(/^#[0-9a-f]{6}$/i.test(buttonColor||'')){
  p[4]=buttonColor;p[5]=ink(buttonColor);
}
menu.style.setProperty('--preview-button-ink',p[5]);
menu.style.setProperty("--pcart-ink",own||!custom?"#fff":ink(custom[1]));menu.dataset.layout=d;menu.dataset.palette=own?"preset":"existing";const distribution = field('ui_lista_' + screen?.value);
if (menu.dataset.sfUiLayout) {
  paletteNote.textContent = 'Distribución activa: ' + distribution?.selectedOptions[0]?.textContent +
    '. Elegí un diseño para reemplazarla en esta carta.';
} else {
  paletteNote.textContent = own ? 'Usando los colores del diseño.' : 'Usando los colores de Apariencia.';
}
backgroundShortcut.hidden = d !== 'sterak_30';
choices.querySelectorAll('button').forEach(button => {
  button.setAttribute('aria-pressed', String(!menu.dataset.sfUiLayout && button.dataset.design === d));
});
['--pbg','--pc','--pt','--pm','--pa','--pon','--pline','--pcart'].forEach((k,i)=>menu.style.setProperty(k,p[i]));
const bg=local('archivo_fondo_menu')||(!field('borrar_archivo_fondo_menu')?.checked?urls.bg:'');const opacity=Math.min(.85,Math.max(0,Number(field('menu_oscurecer')?.value||0)/100));menu.style.backgroundImage=bg?`linear-gradient(rgba(0,0,0,${opacity}),rgba(0,0,0,${opacity})), url("${bg}")`:'';menu.dataset.hasBackground=bg?"1":"0";const bgColor=field('menu_color_fondo')?.value;
menu.style.setProperty('--pbg',`var(--sui-custom-bg, ${!bg&&!moduleTheme&&bgColor?.toLowerCase()!=='#121212'&&/^#[0-9a-f]{6}$/i.test(bgColor)?bgColor:p[0]})`);
const main=local('logo')||(!field('borrar_logo')?.checked?urls.logo:menu.dataset.defaultLogo);const isLight=own?d!=='sterak_30':lightThemes.has(menu.dataset.sfUiTema||theme);const alt=local('logo_claro')||(!field('borrar_logo_claro')?.checked&&menu.dataset.hasLight==='1'?urls.light:main);get('sf-r25b-logo').src=isLight?alt:main;if(logoMain)logoMain.src=main;if(logoLight)logoLight.src=alt;get('sf-r25b-name').textContent=field('nombre')?.value.trim()||'Mi restaurante';
 const coverImg=get('sf-r25b-cover');
 const cover=local('archivo_portada_menu');
 const coverSrc=cover||(!field('borrar_archivo_portada_menu')?.checked?urls.cover:'');
 const gif=cover?field('archivo_portada_menu')?.files?.[0]?.type==='image/gif':menu.dataset.coverMime==='image/gif';
 coverImg.hidden=!coverSrc||!field('menu_mostrar_portada')?.checked||(gif&&reduced.matches);
 if(!coverImg.hidden && coverImg.getAttribute('src')!==coverSrc)coverImg.src=coverSrc;
 menu.dataset.photos=field('menu_mostrar_fotos')?.checked?'1':'0';
 menu.querySelectorAll('.sf-r25b-menu__price i').forEach(button => {
   button.textContent=menu.dataset.buttonShape==='circular'?'+':'+ Elegir';
 });
 const editingAppearance = get('sf5f-tab-apariencia').getAttribute('aria-selected') === 'true';
 const slug = screen?.value === 'buffet' ? 'menu' : screen?.value;
 const previewGroup = editingAppearance && [...mediaGroups].find(group => group.dataset.slug === slug);
 for(const group of mediaGroups) {
   group.hidden=group.dataset.mediaPuesto!==mediaSelect.value;
   if (previewGroup ? group !== previewGroup : group.hidden) continue;
   const prefix='mostrador_'+group.dataset.mediaPuesto+'_';
   const title=field(prefix+'titulo');
   get('sf-preview-titulo').textContent=title.value.trim()||title.placeholder;
   const hero=local(prefix+'cabecera')||(field('borrar_'+prefix+'cabecera')?.checked?group.dataset.original:group.dataset.hero);
   const shade=Math.max(.45,Number(field('menu_oscurecer')?.value||0)/100);
   q('.sf-r25b-menu__hero',menu).style.backgroundImage='url("'+hero+'")';
   menu.style.setProperty('--sf-preview-shade',shade);
   get('sf-preview-escudo').src=get('sf-r25b-logo').src;
   for(const img of group.querySelectorAll('.sf-media-gif')){
     const name=img.parentElement.querySelector('input[type=file]').name;
     img.dataset.saved ||= img.getAttribute('src');
     const url=local(name)||(field('borrar_'+name)?.checked?img.dataset.original:img.dataset.saved);
     if(img.getAttribute('src')!==url)img.src=url;
   }
 }
}
const menuBtn=get('sf-r25b-show-menu'),posBtn=get('sf-r25b-show-pos');function view(kind){const publicMenu=kind==='menu';menu.hidden=!publicMenu;pos.hidden=publicMenu;menuBtn.setAttribute('aria-pressed',String(publicMenu));posBtn.setAttribute('aria-pressed',String(!publicMenu));}
menuBtn.addEventListener('click',()=>view('menu'));posBtn.addEventListener('click',()=>view('pos'));
for (const id of ['sf5f-panel-tipografia', 'sf5f-panel-tarjetas']) {
  const group = get(id);
  group?.addEventListener('toggle', () => { if (group.open) view('menu'); });
}
get('sf5f-tab-multimedia')?.addEventListener('click',()=>view('menu'));
form.addEventListener('input',render);form.addEventListener('change',render);
get('sf5f-tab-apariencia').addEventListener('click',render);reduced.addEventListener?.('change',render);form.addEventListener('click',e=>{if(e.target.closest('[data-sf-palette]')){if(select.value!=='original')paletteBox.checked=false;queueMicrotask(render);}});window.addEventListener('pagehide',e=>{if(!e.persisted)for(const v of temp.values())URL.revokeObjectURL(v.url);});
// #MI_NEGOCIO_SIMPLE — conservar la sección al guardar y volver al campo editado.
const sectionInput = field('seccion_negocio');
const previewToggle = q('.sf-brand__5f-preview-toggle');
const preview = get('sf5f-preview');
const tabs = q('.sf-brand__5f-tabs');
if (sectionInput && tabs && previewToggle && preview) {
  const selected = () => q('[role="tab"][aria-selected="true"]');
  let previousFocus;
  const syncSection = () => {
    const target = selected()?.dataset.sf5fTarget;
    previousFocus = null;
    if (target && target !== 'accesos') sectionInput.value = target;
    if (target === 'accesos' && sectionInput.value === 'entregas') sectionInput.value = 'datos';
    preview.classList.remove('sf-brand__5f-preview-open');
    previewToggle.setAttribute('aria-expanded', 'false');
    previewToggle.textContent = 'Vista previa';
    render();
  };
  tabs.addEventListener('click', syncSection);
  tabs.addEventListener('keydown', event => {
    if (event.defaultPrevented) syncSection();
  });
  form.addEventListener('invalid', syncSection, true);
  form.addEventListener('focusin', event => {
    if (event.target.closest('.sf-brand__settings')) previousFocus = event.target;
  });
  previewToggle.addEventListener('click', () => {
    const opened = previewToggle.getAttribute('aria-expanded') === 'true';
    previewToggle.textContent = opened ? 'Volver a editar' : 'Vista previa';
    if (!opened) (previousFocus || selected())?.focus();
  });
  const initial = get('sf5f-tab-' + sectionInput.value);
  if (initial && initial !== selected()) initial.click();
}
root.classList.add('sf-r25b-ready');get('sf-r25b-view-tabs').hidden=false;view('menu');render();
})();
