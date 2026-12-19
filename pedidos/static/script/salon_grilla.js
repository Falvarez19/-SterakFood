/* STERAK_MAPA_PERSONALIZABLE_20261201 - UI no financiera */
(function () {
  'use strict';
  function iniciar() {
    const root = document.getElementById('salon-pos');
    const grilla = document.getElementById('grilla-mesas');
    if (!root || !grilla) return;
    const botones = Array.from(grilla.querySelectorAll('button.salon-pos__mesa[data-mesa]'));
    const nombradas = document.getElementById('sf-salon-grilla-nombradas');
    const controles = Array.from(root.querySelectorAll('[data-sf-vista]'));
    let posiciones = {};
    const configuradas = botones.filter(boton => boton.dataset.sfFueraConfiguracion !== '1');
    const indices = new Map(configuradas.map((boton, indice) => [Number(boton.dataset.mesa), indice]));
    function defaultPos(n) {
      const indice = indices.get(n) ?? (n - 1);
      const filas = Math.max(2, Math.ceil(configuradas.length / 10));
      return {
        x: Math.round(5 + (indice % 10) * 9.4),
        y: Math.min(90, Math.round(5 + Math.floor(indice / 10) * 85 / (filas - 1))),
        forma: 'redonda',
      };
    }
    function titulo(n, p) {
      const alias = typeof p.etiqueta==='string' ? p.etiqueta.trim() : '';
      const visible = Number.isInteger(p.numero_visible) ? p.numero_visible : n;
      return alias || ('Mesa '+visible);
    }
    function modo(v) {
      const tipo = v==='plano' ? 'plano' : 'cuadros';
      grilla.classList.toggle('sf-salon-plano',tipo==='plano');
      root.dataset.sfVistaActual=tipo;
      controles.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.sfVista===tipo)));
    }
    function aplicar(datos) {
      posiciones=datos&&typeof datos==='object'?datos:{};
      const meta=posiciones.__config__||{};
      grilla.style.setProperty('--sf-altura-plano', Math.max(560, Math.ceil(configuradas.length / 10) * 80 + 100) + 'px');
      botones.forEach(b=>{
        const n=Number(b.dataset.mesa), p=posiciones[String(n)]||defaultPos(n);
        b.dataset.sfForma=p.forma==='rectangular'?'rectangular':'redonda';
        b.dataset.sfSillas=String(p.sillas===0?0:(Number(p.sillas)||4));
        b.style.setProperty('--sf-plano-x',(Number(p.x)||0)+'%');
        b.style.setProperty('--sf-plano-y',(Number(p.y)||0)+'%');
        b.style.setProperty('--sf-ancho-mesa',(Number(p.ancho)||68)+'px');
        b.style.setProperty('--sf-alto-mesa',(Number(p.alto)||60)+'px');
        const texto = titulo(n, p);
        b.dataset.sfTituloMesa = texto;
        b.title = texto + ' · Mesa ' + n;
        if (p.etiqueta?.trim()) {
          const codigo = p.numero_visible || n;
          b.dataset.sfCodigoMesa = codigo;
          b.setAttribute('aria-label', 'Abrir ' + texto + ' (código ' + codigo + ')');
          nombradas.append(b);
        } else if (texto !== 'Mesa ' + n) {
          b.setAttribute('aria-label', 'Abrir ' + texto + ' (mesa ' + n + ')');
        }
        const numero=b.querySelector('.salon-pos__mesa-numero');
        if(numero && numero.textContent.trim()!==texto) numero.textContent=texto;
      });
      modo(meta.modo || root.dataset.sfVistaActual || 'cuadros');
      document.dispatchEvent(new Event('sf:salon-layout-actualizado'));
    }
    // Los cambios visuales de nombre no son IDs de cobro ni de comando: data-mesa permanece estable.
    window.sfSalonEtiquetaMesa=function(n){
      const key=String(n), p=posiciones[key]||{};
      return titulo(Number(n),p);
    };
    const rapida = document.getElementById('input-mesa-rapida');
    rapida?.addEventListener('keydown', event => {
      if (event.key !== 'Enter') return;
      const dato = rapida.value.trim().toLocaleLowerCase('es');
      if (!dato) return;

      const numero = /^[0-9]+$/.test(dato) ? Number(dato) : null;
      const posicion = boton => posiciones[boton.dataset.mesa] || {};
      const mesa = numero === null
        ? botones.find(boton => posicion(boton).etiqueta?.toLocaleLowerCase('es') === dato)
        : configuradas.find(boton => Number(boton.dataset.mesa) === numero)
          || configuradas.find(boton => posicion(boton).numero_visible === numero)
          || botones.find(boton => Number(boton.dataset.mesa) === numero)
          || botones.find(boton => posicion(boton).numero_visible === numero);
      if (mesa) rapida.value = mesa.dataset.mesa;
    }, true);
    const plano = JSON.parse(document.getElementById('sf-salon-plano-inicial').textContent);
    root.dataset.tamanoNumeradas = plano?.tamano_numeradas || 'automatico';
    root.dataset.tamanoNombradas = plano?.tamano_nombradas || 'automatico';
    const mesas = plano?.mesas || {};
    aplicar({...mesas, __config__: {...mesas.__config__, modo: plano?.modo || 'cuadros'}});
  }
  try {
    iniciar();
  } finally {
    document.documentElement.classList.remove('sf-salon-iniciando');
  }
})();
