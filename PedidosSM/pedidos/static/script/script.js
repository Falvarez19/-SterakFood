// ==========================================
// MÓDULO 1: GESTIÓN DEL CARRITO DE COMPRAS
// ==========================================

// Llama al servidor para agregar un producto a la sesión de Django
function agregarAlCarrito(productoId) {
    const parametros = new URLSearchParams(window.location.search);
    const puesto = parametros.get('puesto') || '';

    fetch(`/carrito/agregar/${productoId}/?puesto=${puesto}`)
        .then(respuesta => respuesta.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                // Si el menú lateral está abierto, lo actualiza visualmente
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) {
                    cargarDetalleCarrito();
                }
            }
        });
}

// Controles visuales del menú lateral (Sidebar)
function abrirCarrito() {
    document.getElementById('carrito-sidebar').classList.add('abierto');
    document.getElementById('carrito-overlay').classList.add('activo');
    cargarDetalleCarrito();
}

function cerrarCarrito() {
    document.getElementById('carrito-sidebar').classList.remove('abierto');
    document.getElementById('carrito-overlay').classList.remove('activo');
}

// Renderiza los ítems del carrito consultando al servidor (El servidor envía los precios ya calculados)
function cargarDetalleCarrito() {
    fetch('/carrito/ver/')
        .then(res => res.json())
        .then(datos => {
            const contenedor = document.getElementById('carrito-items');
            contenedor.innerHTML = ''; 
            
            if (datos.items.length === 0) {
                contenedor.innerHTML = '<p style="text-align:center; color:var(--texto-mutado); margin-top:20px;">Tu carrito está vacío.</p>';
                document.getElementById('carrito-precio-total').innerText = '0.00';
            } else {
                datos.items.forEach(item => {
                    // Dibuja cada "renglón" del ticket usando el subtotal pre-calculado por Django
                    contenedor.innerHTML += `
                        <div class="item-carrito">
                            <div class="item-info">
                                <h4>${item.nombre}</h4>
                                <div class="control-cantidad">
                                    <button type="button" class="btn-cantidad" onclick="restarItem('${item.llave}')">-</button>
                                    <span class="cantidad-numero">${item.cantidad}</span>
                                    <button type="button" class="btn-cantidad" onclick="sumarItem('${item.llave}')">+</button>
                                </div>
                            </div>
                            <div class="item-acciones">
                                <span class="item-precio">$${item.subtotal}</span>
                                <button type="button" class="btn-eliminar" onclick="eliminarItem('${item.llave}')">🗑️ Quitar</button>
                            </div>
                        </div>
                    `;
                });
                // Actualiza el gran total
                document.getElementById('carrito-precio-total').innerText = parseFloat(datos.total_general).toFixed(2);
            }
        });
}

// Peticiones de control de cantidad y eliminación
function sumarItem(llave) {
    fetch(`/carrito/sumar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') { document.getElementById('badge-contador').innerText = datos.total_items; cargarDetalleCarrito(); }
    });
}

function restarItem(llave) {
    fetch(`/carrito/restar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') { document.getElementById('badge-contador').innerText = datos.total_items; cargarDetalleCarrito(); }
    });
}

function eliminarItem(llave) {
    fetch(`/carrito/eliminar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') { document.getElementById('badge-contador').innerText = datos.total_items; cargarDetalleCarrito(); }
    });
}

// Vacía toda la sesión de Django
function vaciarCarritoTotal() {
    if(!confirm("¿Estás seguro de que querés vaciar todo el pedido?")) return;
    fetch('/carrito/limpiar/').then(res => res.json()).then(datos => {
        if(datos.status === 'ok') { document.getElementById('badge-contador').innerText = '0'; cargarDetalleCarrito(); }
    });
}


// ==========================================
// MÓDULO 2: CHECKOUT Y MODAL DE ENTREGA
// ==========================================

// Prepara el formulario antes de mostrarlo (Oculta efectivo/mesa según el puesto)
function abrirModalEntrega() {
    const total = document.getElementById('carrito-precio-total').innerText;
    if (total === '0.00' || total === '0') { alert("El carrito está vacío."); return; }

    cerrarCarrito(); 
    document.getElementById('modal-entrega').classList.add('activo');
    document.body.style.overflow = 'hidden'; 

    const parametros = new URLSearchParams(window.location.search);
    const puestoActual = parametros.get('puesto') || ''; 

    // Elementos del DOM a manipular
    const radioEfectivo = document.querySelector('input[name="tipo_pago"][value="efectivo"]');
    const labelEfectivo = document.getElementById('label-efectivo');
    const avisoPago = document.getElementById('aviso-pago');
    const radioMP = document.querySelector('input[name="tipo_pago"][value="mercadopago"]');
    const labelMesa = document.getElementById('label-mesa');
    const radioMostrador = document.querySelector('input[name="tipo_entrega"][value="mostrador"]');

    // Regla de Negocio: Parrillas/Foodtrucks no tienen mesas
    const puestosSinMesa = ['kiosco', 'barra', 'parrilla', 'foodtruck'];
    if (puestosSinMesa.includes(puestoActual)) {
        labelMesa.style.display = 'none';
        radioMostrador.checked = true; 
        toggleFormularioMesa(); 
    } else {
        labelMesa.style.display = 'block'; 
    }

    // Regla de Negocio: Puestos alejados solo aceptan MercadoPago
    if (puestoActual === 'kiosco' || puestoActual === 'parrilla') {
        if(radioEfectivo && labelEfectivo) {
            radioEfectivo.disabled = true;
            labelEfectivo.style.opacity = '0.4'; 
            labelEfectivo.style.cursor = 'not-allowed';
        }
        if(radioMP) radioMP.checked = true; 
        if(avisoPago) avisoPago.style.display = 'block'; 
    } else {
        if(radioEfectivo && labelEfectivo) {
            radioEfectivo.disabled = false;
            labelEfectivo.style.opacity = '1';
            labelEfectivo.style.cursor = 'pointer';
        }
        if(avisoPago) avisoPago.style.display = 'none';
    }
}

function cerrarModalEntrega() {
    document.getElementById('modal-entrega').classList.remove('activo');
    document.body.style.overflow = 'auto'; 
}

// Muestra u oculta el input de número de mesa
function toggleFormularioMesa() {
    const opcionMesa = document.querySelector('input[name="tipo_entrega"][value="mesa"]');
    const formMesa = document.getElementById('form-mesa');
    
    if (formMesa) {
        if (opcionMesa && opcionMesa.checked) {
            formMesa.classList.remove('oculto');
            formMesa.style.display = 'flex';
        } else {
            formMesa.classList.add('oculto');
            formMesa.style.display = 'none';
        }
    }
}


// ==========================================
// MÓDULO 3: PROCESAMIENTO AJAX Y REDIRECCIONES
// ==========================================

function validarYEnviar(event) {
    if (event) event.preventDefault();

    // Recolección de datos
    let nombreCliente = document.getElementById('nombre_cliente').value.trim();
    const telefonoCliente = document.getElementById('telefono_cliente').value.trim(); 
    const comentarios = document.getElementById('comentarios_pedido') ? document.getElementById('comentarios_pedido').value.trim() : "";
    const tipoEntregaElement = document.querySelector('input[name="tipo_entrega"]:checked');
    const tipoPagoElement = document.querySelector('input[name="tipo_pago"]:checked');
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    
    if(!tipoEntregaElement || !tipoPagoElement) { alert("Por favor completá opciones de entrega y pago."); return; }
    
    const tipoEntrega = tipoEntregaElement.value;
    const tipoPago = tipoPagoElement.value;
    let numeroMesa = "";
    
    // Validaciones
    if (nombreCliente === "") { alert("Por favor, escribí tu nombre."); return; }
    if (telefonoCliente === "") { alert("Ingresá tu número de WhatsApp."); return; }

    if (tipoEntrega === 'mesa') {
        numeroMesa = document.getElementById('numero_mesa').value.trim();
        if (numeroMesa === "") { alert("Ingresá el número de mesa."); return; }
    }

    // Unificamos notas y requerimientos de cubiertos en un solo texto
    let comentariosFinales = comentarios;
    if (tipoEntrega === 'mesa') {
        const checkArmar = document.getElementById('armar_mesa');
        if (checkArmar && checkArmar.checked) {
            comentariosFinales = comentariosFinales ? comentariosFinales + " | 🍽️ FALTA ARMAR MESA" : "🍽️ FALTA ARMAR MESA";
        }
    }
    if (comentariosFinales !== "") {
        nombreCliente = `${nombreCliente} (Nota: ${comentariosFinales})`.substring(0, 99); 
    }

    // Bloqueo visual del botón
    const btnSubmit = document.querySelector('#modal-entrega .btn-pagar-block');
    btnSubmit.innerText = "Procesando...";
    btnSubmit.disabled = true;

    // Armado del objeto a enviar
    const formData = new FormData();
    formData.append('nombre_cliente', nombreCliente);
    formData.append('telefono_cliente', telefonoCliente); 
    formData.append('tipo_entrega', tipoEntrega);
    formData.append('numero_mesa', numeroMesa);
    formData.append('tipo_pago', tipoPago);

    // Petición al Backend
    fetch('/procesar/', {
        method: 'POST',
        body: formData,
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': csrfToken }
    })
    .then(res => res.json())
    .then(datos => {
        btnSubmit.innerText = "Enviar Pedido 🚀";
        btnSubmit.disabled = false;

        if (datos.status === 'ok') {
            cerrarModalEntrega();
            
            // LÓGICA DE RUTEO POST-COMPRA
            if (tipoPago === 'mercadopago') {
                if (datos.mp_id) window.location.href = `https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=${datos.mp_id}`;
                else alert("⚠️ El servidor no generó el link de Mercado Pago.");
            } else {
                // Pago en Efectivo: Redirección directa a WhatsApp
                let telefonoBuffet = "5491178246455"; 
                let mensaje = `Hola soy ${nombreCliente}, este es mi pedido #${datos.pedido_id} y pago en efectivo.`;
                let urlWhatsApp = `https://wa.me/${telefonoBuffet}?text=${encodeURIComponent(mensaje)}`;

                if (typeof Swal !== 'undefined') {
                    Swal.fire({
                        title: '¡Pedido Registrado!',
                        text: 'Avisá a la cocina haciendo clic abajo.',
                        icon: 'success',
                        confirmButtonText: 'Avisar por WhatsApp 📲',
                        confirmButtonColor: '#25D366', 
                        allowOutsideClick: false
                    }).then(() => {
                        window.open(urlWhatsApp, '_blank'); 
                        window.location.href = "/"; 
                    });
                } else {
                    if(confirm(`¡Pedido #${datos.pedido_id} registrado!\nAceptá para avisar por WhatsApp.`)) { window.open(urlWhatsApp, '_blank'); }
                    window.location.href = "/";
                }
            }
        } else alert("Error: " + datos.mensaje);
    })
    .catch(error => {
        console.error("Error al procesar:", error);
        btnSubmit.innerText = "Enviar Pedido 🚀";
        btnSubmit.disabled = false;
    });
}


// ==========================================
// MÓDULO 4: CREADOR DINÁMICO DE SELECTS
// ==========================================

// Lee los "data attributes" del HTML y fabrica menús desplegables (<select>) al vuelo
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.opciones-contenedor').forEach(contenedor => {
        
        // Mapeo de la base de datos a Javascript
        const atributos = [
            { nombre: 'Variante', valor: contenedor.dataset.variante, clave: 'variante' },
            { nombre: 'Guarnición', valor: contenedor.dataset.guarnicion, clave: 'guarnicion' },
            { nombre: 'Punto de cocción', valor: contenedor.dataset.punto, clave: 'punto' },
            { nombre: 'Relleno', valor: contenedor.dataset.relleno, clave: 'relleno' },
            { nombre: 'Salsa', valor: contenedor.dataset.salsa, clave: 'salsa' },
            { nombre: 'Adicional', valor: contenedor.dataset.adicional, clave: 'adicional' },
            { nombre: 'Hielo', valor: contenedor.dataset.hielo, clave: 'hielo' } // 🔥 Opción incluida
        ];

        atributos.forEach(attr => {
            if (attr.valor && attr.valor.trim() !== '') {
                // Creación del elemento HTML
                const select = document.createElement('select');
                select.className = 'select-opcion';
                select.id = `sel-${attr.clave}-${contenedor.dataset.id}`;

                // Opción placeholder por defecto
                const defaultOpt = document.createElement('option');
                defaultOpt.text = `Elegí ${attr.nombre}`;
                defaultOpt.value = "";
                defaultOpt.disabled = true;
                defaultOpt.selected = true;
                select.appendChild(defaultOpt);

                // Divide las opciones por coma y las agrega
                attr.valor.split(',').forEach(opcion => {
                    const opt = document.createElement('option');
                    opt.value = opcion.trim();
                    opt.text = opcion.trim();
                    select.appendChild(opt);
                });

                contenedor.appendChild(select);
            }
        });
    });
});

// Función que se ejecuta al clickear "Agregar" en la tarjeta del producto
function agregarConOpciones(productoId) {
    const contenedor = document.querySelector(`.opciones-contenedor[data-id="${productoId}"]`);
    const parametrosActuales = new URLSearchParams(window.location.search);
    const puesto = parametrosActuales.get('puesto') || '';
    
    let fetchParams = new URLSearchParams();
    if (puesto) fetchParams.append('puesto', puesto);
    
    let faltanOpciones = false;

    // Validamos que todos los combos tengan algo seleccionado
    contenedor.querySelectorAll('select').forEach(select => {
        if (!select.value) {
            select.style.borderColor = "red"; 
            faltanOpciones = true;
        } else {
            select.style.borderColor = "var(--gris-borde)";
            const clave = select.id.split('-')[1]; // Extrae "salsa" de "sel-salsa-1"
            fetchParams.append(clave, select.value);
        }
    });

    if (faltanOpciones) { alert("Por favor, seleccioná todas las opciones antes de agregar al pedido."); return; }

    const urlFinal = `/carrito/agregar/${productoId}/?${fetchParams.toString()}`;
    
    // Envío silencioso al backend
    fetch(urlFinal)
        .then(response => response.json())
        .then(data => {
            if (data.status === 'ok') {
                // Feedback visual de éxito
                const boton = contenedor.nextElementSibling;
                const textoOriginal = boton.innerText;
                boton.innerText = "¡Agregado! ✔";
                boton.style.backgroundColor = "var(--verde-sanmartin)";
                setTimeout(() => { boton.innerText = textoOriginal; boton.style.backgroundColor = ""; }, 1500);
                
                document.getElementById('badge-contador').innerText = data.total_items;
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) cargarDetalleCarrito();
            }
        });
}

// ==========================================
// MÓDULO 5: DASHBOARD Y PANEL DE CONTROL
// ==========================================

function abrirTab(tabId, btnElement) {
    document.querySelectorAll('.tab-content').forEach(el => el.style.display = 'none');
    document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
    
    const tabSeleccionada = document.getElementById('tab-' + tabId);
    if(tabSeleccionada) tabSeleccionada.style.display = 'block';
    
    if(btnElement) btnElement.classList.add('active');
    else {
        const btnActivo = document.getElementById('btn-tab-' + tabId);
        if(btnActivo) btnActivo.classList.add('active');
    }
    
    localStorage.setItem('tabDashboardActiva', tabId);
}

document.addEventListener("DOMContentLoaded", function() {
    if(document.querySelector('.dash-tabs') || document.querySelector('.panel-tabs')) {
        let tabGuardada = localStorage.getItem('tabDashboardActiva') || 'pedidos';
        abrirTab(tabGuardada, document.getElementById('btn-tab-' + tabGuardada));
    }
});

function cambiarEstadoAjax(event, elemento, nuevoEstado, requiereConfirmacion=false) {
    event.preventDefault(); 
    if(requiereConfirmacion && !confirm('¿Seguro que querés cancelar este pedido?')) return;
    
    const url = elemento.getAttribute('href');
    const textoOriginal = elemento.innerHTML;
    elemento.innerHTML = '⏳...';
    elemento.style.pointerEvents = 'none';

    fetch(url, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(res => res.json())
    .then(data => {
        if(data.status === 'ok') {
            const tr = elemento.closest('tr');
            tr.style.transition = "0.3s";
            
            const etiqueta = tr.querySelector('.badge-estado');
            const contenedorBotones = tr.querySelector('td:last-child div');
            
            if(nuevoEstado === 'cancelado') {
                tr.style.opacity = '0.5';
                if(etiqueta) {
                    etiqueta.innerText = 'Cancelado';
                    etiqueta.style.background = 'var(--error, #dc3545)'; 
                    etiqueta.style.color = 'white';
                }
                if(contenedorBotones) contenedorBotones.style.display = 'none'; 

            } else if (nuevoEstado === 'listo') {
                tr.style.borderLeft = '5px solid var(--verde-sanmartin, #28a745)';
                if(etiqueta) {
                    etiqueta.innerText = '¡Listo!';
                    etiqueta.style.background = 'var(--verde-sanmartin, #28a745)'; 
                    etiqueta.style.color = 'white';
                }
                if(contenedorBotones) contenedorBotones.style.display = 'none'; 

            } else {
                if(etiqueta) {
                    etiqueta.innerText = 'En Preparación';
                    etiqueta.style.background = 'var(--azul-sanmartin, #007bff)'; 
                    etiqueta.style.color = 'white';
                }
                elemento.innerHTML = textoOriginal;
                elemento.style.pointerEvents = 'auto';
            }
        }
    })
    .catch(error => {
        console.error("Error al actualizar:", error);
        elemento.innerHTML = textoOriginal;
        elemento.style.pointerEvents = 'auto';
        alert("Hubo un error de conexión.");
    });
}

function editarPrecioAjax(event, form) {
    event.preventDefault();
    const btn = form.querySelector('button');
    const originalText = btn.innerText;
    
    btn.innerText = '...';
    fetch(form.action, { method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => { 
        btn.innerText = 'OK';
        btn.style.background = 'var(--verde-sanmartin)'; 
        setTimeout(() => { btn.innerText = originalText; btn.style.background = ''; }, 1500);
    });
}

function cambiarDisponibilidadAjax(event, el) {
    event.preventDefault();
    fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(res => res.json())
    .then(data => {
        const tr = el.closest('tr');
        tr.style.opacity = data.disponible ? '1' : '0.5';
        el.innerText = data.disponible ? 'Pausar' : 'Activar';
        el.className = data.disponible ? 'btn-panel btn-gris' : 'btn-panel btn-verde';
    });
}

function eliminarProductoAjax(event, el) {
    event.preventDefault();
    if(!confirm('¿Borrar producto?')) return;
    fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => {
        const tr = el.closest('tr');
        tr.style.transition = "0.3s";
        tr.style.opacity = "0";
        setTimeout(() => tr.remove(), 300);
    });
}

function ejecutarAjax(event, el) {
    event.preventDefault();
    fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(response => response.json()) 
    .then(data => {
        const estaAbierto = data.esta_abierto; 
        
        el.innerText = estaAbierto ? "Cerrar" : "Abrir";
        el.classList.remove('btn-verde', 'btn-rojo');
        el.classList.add(estaAbierto ? 'btn-rojo' : 'btn-verde');
        
        const p = el.previousElementSibling;
        p.innerText = estaAbierto ? "🟢 ABIERTO" : "🔴 CERRADO";
        p.style.color = estaAbierto ? "var(--verde-sanmartin)" : "var(--error)";
    });
}

function filtrarPedidos(puestoSlug, btnActivo) {
    const botones = document.querySelectorAll('.filtros-mostrador button');
    botones.forEach(btn => {
        btn.classList.remove('btn-azul', 'active');
        btn.classList.add('btn-gris'); 
    });
    
    btnActivo.classList.remove('btn-gris');
    btnActivo.classList.add('btn-azul', 'active');

    const filas = document.querySelectorAll('.fila-pedido');
    filas.forEach(fila => {
        if (puestoSlug === 'todos' || fila.getAttribute('data-puesto') === puestoSlug) {
            fila.style.display = ''; 
        } else {
            fila.style.display = 'none'; 
        }
    });
}

function actualizarPuestosAjax(event, form) {
    event.preventDefault(); 
    fetch(form.action, { method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => {
        form.style.backgroundColor = "rgba(40, 167, 69, 0.1)";
        setTimeout(() => form.style.backgroundColor = "transparent", 800);
    }).catch(error => alert("Hubo un error al guardar los mostradores."));
}