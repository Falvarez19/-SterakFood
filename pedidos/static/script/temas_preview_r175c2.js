/* R17.5C.2 — local preview only */
(()=>{'use strict';
const form=document.getElementById('sf-marca-form'),pos=document.getElementById('sf-preview'),menu=document.getElementById('sf6a-preview');
if(!form||!pos||!menu)return;
const palettes={"clasico":{"bg":"#0c0d0f","panel":"#17191d","fg":"#f5f5f5","muted":"#aeb5bc","border":"#34363b"},"azulado":{"bg":"#151c23","panel":"#222c37","fg":"#f0f5fa","muted":"#b8c0c8","border":"#3c4a59"},"crema":{"bg":"#f2ebdf","panel":"#fff9ef","fg":"#44382c","muted":"#776e61","border":"#d9cbb7"},"blanco":{"bg":"#ffffff","panel":"#f4f5f6","fg":"#222222","muted":"#626973","border":"#dadde1"},"bosque":{"bg":"#101b17","panel":"#1c3027","fg":"#edf6ee","muted":"#acc4b6","border":"#3b5748"},"vino":{"bg":"#21151d","panel":"#33212d","fg":"#faedf2","muted":"#d2b6c4","border":"#604052"},"salvia":{"bg":"#e9efe7","panel":"#f8fbf5","fg":"#293b30","muted":"#52665a","border":"#c4d1c5"}};
const fonts={"editorial":"\"Cambria\", \"Liberation Serif\", Georgia, serif","bistro":"\"Verdana\", \"DejaVu Sans\", Arial, sans-serif","compacta":"\"Arial Narrow\", \"Liberation Sans Narrow\", \"Roboto Condensed\", Arial, sans-serif","caligrafica":"\"Lucida Handwriting\", \"Snell Roundhand\", \"Apple Chancery\", \"URW Chancery L\", \"Brush Script MT\", cursive"};
const field=n=>form.elements.namedItem(n);
function apply(el,key){const p=palettes[key]||palettes.clasico;Object.entries(p).forEach(([k,v])=>el.style.setProperty('--sf-preview-'+k,v));return p;}
function render(){
 const general=field('tema_sistema').value,effective=field('tema_publico_modo').value==='general'?general:field('tema_publico').value;
 apply(pos,general);const p=apply(menu,effective);
 const custom=field('menu_color_fondo')?.value;
 menu.style.backgroundColor=custom&&custom.toLowerCase()!=='#121212'?custom:p.bg;
 const font=fonts[field('menu_fuente')?.value];if(font)menu.style.setProperty('--sf6a-font',font);
 menu.classList.toggle('sf-preview-has-image',!!menu.style.backgroundImage&&menu.style.backgroundImage!=='none');
}
form.addEventListener('input',render);form.addEventListener('change',render);render();
})();