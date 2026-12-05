(() => {
  const pedidos = document.getElementById('caja-foodtruck-pedidos');
  const estado = document.getElementById('caja-foodtruck-estado');
  const csrf = document.querySelector('#salon-csrf-form input[name=csrfmiddlewaretoken]');
  let ocupado = false;

  async function actualizar() {
    const response = await fetch(pedidos.dataset.url, {cache: 'no-store'});
    if (!response.ok || response.redirected) throw new Error('No se pudo actualizar la lista de pedidos.');
    pedidos.innerHTML = await response.text();
  }

  pedidos.addEventListener('click', async event => {
    const boton = event.target.closest('[data-pedido-accion]');
    if (!boton || ocupado) return;
    ocupado = boton.disabled = true;
    estado.textContent = '';
    try {
      const response = await fetch(boton.dataset.pedidoAccion, {
        method: 'POST',
        headers: {'X-CSRFToken': csrf.value, 'X-Requested-With': 'XMLHttpRequest'}
      });
      const data = await response.json();
      if (!response.ok || data.status !== 'ok') throw new Error(data.mensaje || 'No se pudo cambiar el estado.');
      await actualizar();
    } catch (error) {
      estado.textContent = error.message;
    } finally {
      ocupado = boton.disabled = false;
    }
  });

  window.setInterval(async () => {
    if (ocupado || document.hidden || pedidos.contains(document.activeElement)) return;
    ocupado = true;
    try {
      await actualizar();
    } catch (error) {
      estado.textContent = error.message;
    } finally {
      ocupado = false;
    }
  }, 12000);
})();
