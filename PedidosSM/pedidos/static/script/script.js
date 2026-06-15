// ==========================================
// 1. LÓGICA DEL CARRITO DE COMPRAS
// ==========================================

function agregarAlCarrito(productoId) {
    const parametros = new URLSearchParams(window.location.search);
    const puesto = parametros.get('puesto') || '';

    fetch(`/carrito/agregar/${productoId}/?puesto=${puesto}`)
        .then(respuesta => respuesta.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) {
                    cargarDetalleCarrito();
                }
            }
        });
}

function abrirCarrito() {
    document.getElementById('carrito-sidebar').classList.add('abierto');
    document.getElementById('carrito-overlay').classList.add('activo');
    cargarDetalleCarrito();
}

function cerrarCarrito() {
    document.getElementById('carrito-sidebar').classList.remove('abierto');
    document.getElementById('carrito-overlay').classList.remove('activo');
}

// 🔥 NUEVA FUNCIÓN: Extrae el extra de precio de textos como "Bolognesa (+800)"
function extraerPrecioExtra(opcionTexto) {
    if (!opcionTexto) return 0;
    const match = opcionTexto.match(/\(\+(\d+)\)/);
    return match ? parseFloat(match[1]) : 0;
}

function cargarDetalleCarrito() {
    fetch('/carrito/ver/')
        .then(res => res.json())
        .then(datos => {
            const contenedor = document.getElementById('carrito-items');
            contenedor.innerHTML = ''; 
            
            // Recalculamos el total general acá en base a los extras
            let totalGeneralReal = 0;
            
            if (datos.items.length === 0) {
                contenedor.innerHTML = '<p style="text-align:center; color:var(--texto-mutado); margin-top:20px;">Tu carrito está vacío.</p>';
            } else {
                datos.items.forEach(item => {
                    // Calculamos los extras de este item
                    let extrasItem = 0;
                    if (item.nombre.includes('(+')) {
                        const partesNombre = item.nombre.split('(');
                        // Buscamos todas las coincidencias de (+Precio) en el texto del item
                        const matches = item.nombre.match(/\(\+(\d+)\)/g);
                        if (matches) {
                            matches.forEach(m => {
                                extrasItem += parseFloat(m.replace('(+','').replace(')',''));
                            });
                        }
                    }
                    
                    // Calculamos subtotal real sumando los extras
                    const precioBase = item.precio;
                    const precioFinal = precioBase + extrasItem;
                    const subtotalReal = precioFinal * item.cantidad;
                    totalGeneralReal += subtotalReal;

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
                                <span class="item-precio">$${subtotalReal}</span>
                                <button type="button" class="btn-eliminar" onclick="eliminarItem('${item.llave}')">🗑️ Quitar</button>
                            </div>
                        </div>
                    `;
                });
            }
            document.getElementById('carrito-precio-total').innerText = totalGeneralReal.toFixed(2);
        });
}

function sumarItem(llave) {
    fetch(`/carrito/sumar/${llave}/`)
        .then(res => res.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                cargarDetalleCarrito(); 
            }
        });
}

function restarItem(llave) {
    fetch(`/carrito/restar/${llave}/`)
        .then(res => res.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                cargarDetalleCarrito(); 
            }
        });
}

function eliminarItem(llave) {
    fetch(`/carrito/eliminar/${llave}/`)
        .then(res => res.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                cargarDetalleCarrito(); 
            }
        });
}

// ==========================================
// 2. LÓGICA DEL MODAL DE ENTREGA
// ==========================================

function abrirModalEntrega() {
    const total = document.getElementById('carrito-precio-total').innerText;
    if (total === '0.00' || total === '0') {
        alert("El carrito está vacío.");
        return;
    }

    cerrarCarrito(); 
    document.getElementById('modal-entrega').classList.add('activo');
    document.body.style.overflow = 'hidden'; 

    const parametros = new URLSearchParams(window.location.search);
    const puestoActual = parametros.get('puesto') || ''; 

    const radioEfectivo = document.querySelector('input[name="tipo_pago"][value="efectivo"]');
    const labelEfectivo = document.getElementById('label-efectivo');
    const avisoPago = document.getElementById('aviso-pago');
    const radioMP = document.querySelector('input[name="tipo_pago"][value="mercadopago"]');
    
    const labelMesa = document.getElementById('label-mesa');
    const radioMostrador = document.querySelector('input[name="tipo_entrega"][value="mostrador"]');

    const puestosSinMesa = ['kiosco', 'barra', 'parrilla', 'foodtruck'];
    if (puestosSinMesa.includes(puestoActual)) {
        labelMesa.style.display = 'none';
        radioMostrador.checked = true; 
        toggleFormularioMesa(); 
    } else {
        labelMesa.style.display = 'block'; 
    }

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
// 3. ENVÍO DEL PEDIDO Y ÉXITO (AJAX + WHATSAPP)
// ==========================================

function validarYEnviar(event) {
    if (event) event.preventDefault();
    else if (window.event) window.event.preventDefault();

    let nombreCliente = document.getElementById('nombre_cliente').value.trim();
    const telefonoCliente = document.getElementById('telefono_cliente').value.trim(); 
    const comentarios = document.getElementById('comentarios_pedido') ? document.getElementById('comentarios_pedido').value.trim() : "";

    const tipoEntregaElement = document.querySelector('input[name="tipo_entrega"]:checked');
    const tipoPagoElement = document.querySelector('input[name="tipo_pago"]:checked');
    
    if(!tipoEntregaElement || !tipoPagoElement) {
        alert("Por favor completá todas las opciones de entrega y pago.");
        return;
    }
    
    const tipoEntrega = tipoEntregaElement.value;
    const tipoPago = tipoPagoElement.value;
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    let numeroMesa = "";
    
    if (nombreCliente === "") {
        alert("Por favor, escribí tu nombre para que podamos entregarte el pedido.");
        return;
    }

    if (telefonoCliente === "") {
        alert("Por favor, ingresá tu número de WhatsApp para que podamos avisarte cuando esté listo.");
        return;
    }

    if (tipoEntrega === 'mesa') {
        numeroMesa = document.getElementById('numero_mesa').value.trim();
        if (numeroMesa === "") {
            alert("Por favor, ingresá el número de tu mesa.");
            return; 
        }
    }

    let comentariosFinales = comentarios;
    
    if (tipoEntrega === 'mesa') {
        const checkArmar = document.getElementById('armar_mesa');
        if (checkArmar && checkArmar.checked) {
            comentariosFinales = comentariosFinales ? comentariosFinales + " | 🍽️ FALTA ARMAR MESA" : "🍽️ FALTA ARMAR MESA";
        }
    }

    if (comentariosFinales !== "") {
        const nombreCombinado = `${nombreCliente} (Nota: ${comentariosFinales})`;
        nombreCliente = nombreCombinado.substring(0, 99); 
    }

    const btnSubmit = document.querySelector('#modal-entrega .btn-pagar-block');
    btnSubmit.innerText = "Procesando...";
    btnSubmit.disabled = true;

    // 🔥 Antes de enviar a Python, enviamos también el Total Real para que no haya diferencias
    const totalRecalculado = document.getElementById('carrito-precio-total').innerText;

    const formData = new FormData();
    formData.append('nombre_cliente', nombreCliente);
    formData.append('telefono_cliente', telefonoCliente); 
    formData.append('tipo_entrega', tipoEntrega);
    formData.append('numero_mesa', numeroMesa);
    formData.append('tipo_pago', tipoPago);
    formData.append('total_recalculado', totalRecalculado);

    fetch('/procesar/', {
        method: 'POST',
        body: formData,
        headers: { 
            'X-Requested-With': 'XMLHttpRequest',
            'X-CSRFToken': csrfToken
        }
    })
    .then(res => res.json())
    .then(datos => {
        btnSubmit.innerText = "Enviar Pedido 🚀";
        btnSubmit.disabled = false;

        if (datos.status === 'ok') {
            cerrarModalEntrega();
            
            if (tipoPago === 'mercadopago') {
                if (datos.mp_id) {
                    window.location.href = `https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=${datos.mp_id}`;
                } else {
                    alert("⚠️ El servidor no generó el link de Mercado Pago.");
                }
            } else {
                let telefonoBuffet = "5491178246455"; 
                let pedidoId = datos.pedido_id;
                let mensaje = `Hola soy ${nombreCliente}, este es mi pedido #${pedidoId} y este es el comprobante: `;
                let urlWhatsApp = `https://wa.me/${telefonoBuffet}?text=${encodeURIComponent(mensaje)}`;

                if (typeof Swal !== 'undefined') {
                    Swal.fire({
                        title: '¡Pedido Registrado!',
                        text: 'Avisá a la cocina haciendo clic abajo para que empiecen a prepararlo.',
                        icon: 'success',
                        confirmButtonText: 'Avisar por WhatsApp 📲',
                        confirmButtonColor: '#25D366', 
                        allowOutsideClick: false
                    }).then((result) => {
                        window.open(urlWhatsApp, '_blank'); 
                        window.location.href = "/"; 
                    });
                } else {
                    let abrirWa = confirm(`¡Pedido #${pedidoId} registrado con éxito!\n\nPresioná ACEPTAR para avisar a la cocina por WhatsApp.`);
                    if (abrirWa) {
                        window.open(urlWhatsApp, '_blank');
                    }
                    window.location.href = "/";
                }
            }
            
        } else {
            alert("Error: " + datos.mensaje);
        }
    })
    .catch(error => {
        console.error("❌ Error al procesar:", error);
        btnSubmit.innerText = "Enviar Pedido 🚀";
        btnSubmit.disabled = false;
        alert("Hubo un problema de conexión. Intentá de nuevo.");
    });
}

function cerrarModalExito() {
    const modal = document.getElementById('modal-exito');
    if(modal) {
        modal.classList.remove('activo');
        setTimeout(() => {
            modal.style.display = 'none';
            window.location.reload(); 
        }, 300); 
    }
}

// ==========================================
// 4. LÓGICA DEL PANEL DE CONTROL (DASHBOARD)
// ==========================================

function abrirTab(tabId, btnElement) {
    document.querySelectorAll('.tab-content').forEach(el => el.style.display = 'none');
    document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
    
    const tabSeleccionada = document.getElementById('tab-' + tabId);
    if(tabSeleccionada) tabSeleccionada.style.display = 'block';
    
    if(btnElement) {
        btnElement.classList.add('active');
    } else {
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

/* =========================================
   LÓGICA DE OPCIONES MINIMALISTAS - MENÚ
========================================= */

// 🔥 ACÁ LE DECIMOS A JS QUE CREE EL COMBO DESPLEGABLE PARA "SALSAS"
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.opciones-contenedor').forEach(contenedor => {
        const atributos = [
            { nombre: 'Variante', valor: contenedor.dataset.variante, clave: 'variante' },
            { nombre: 'Guarnición', valor: contenedor.dataset.guarnicion, clave: 'guarnicion' },
            { nombre: 'Punto de cocción', valor: contenedor.dataset.punto, clave: 'punto' },
            { nombre: 'Relleno', valor: contenedor.dataset.relleno, clave: 'relleno' },
            { nombre: 'Salsa', valor: contenedor.dataset.salsa, clave: 'salsa' }
        ];

        atributos.forEach(attr => {
            if (attr.valor && attr.valor.trim() !== '') {
                const select = document.createElement('select');
                select.className = 'select-opcion';
                select.id = `sel-${attr.clave}-${contenedor.dataset.id}`;

                const defaultOpt = document.createElement('option');
                defaultOpt.text = `Elegí ${attr.nombre}`;
                defaultOpt.value = "";
                defaultOpt.disabled = true;
                defaultOpt.selected = true;
                select.appendChild(defaultOpt);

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

function agregarConOpciones(productoId) {
    const contenedor = document.querySelector(`.opciones-contenedor[data-id="${productoId}"]`);
    
    const parametrosActuales = new URLSearchParams(window.location.search);
    const puesto = parametrosActuales.get('puesto') || '';
    
    let fetchParams = new URLSearchParams();
    if (puesto) fetchParams.append('puesto', puesto);
    
    let faltanOpciones = false;

    contenedor.querySelectorAll('select').forEach(select => {
        if (!select.value) {
            select.style.borderColor = "red"; 
            faltanOpciones = true;
        } else {
            select.style.borderColor = "var(--gris-borde)";
            const clave = select.id.split('-')[1]; 
            fetchParams.append(clave, select.value);
        }
    });

    if (faltanOpciones) {
        alert("Por favor, seleccioná todas las opciones antes de agregar al pedido.");
        return;
    }

    const urlFinal = `/carrito/agregar/${productoId}/?${fetchParams.toString()}`;
    
    fetch(urlFinal)
        .then(response => response.json())
        .then(data => {
            if (data.status === 'ok') {
                const boton = contenedor.nextElementSibling;
                const textoOriginal = boton.innerText;
                boton.innerText = "¡Agregado! ✔";
                boton.style.backgroundColor = "var(--verde-sanmartin)";
                setTimeout(() => {
                    boton.innerText = textoOriginal;
                    boton.style.backgroundColor = ""; 
                }, 1500);
                
                document.getElementById('badge-contador').innerText = data.total_items;
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) {
                    cargarDetalleCarrito();
                }
            }
        })
        .catch(error => {
            console.error("Error agregando al carrito:", error);
        });
}

function actualizarPuestosAjax(event, form) {
    event.preventDefault(); 
    
    fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: {'X-Requested-With': 'XMLHttpRequest'}
    })
    .then(() => {
        form.style.backgroundColor = "rgba(40, 167, 69, 0.1)";
        setTimeout(() => form.style.backgroundColor = "transparent", 800);
    })
    .catch(error => {
        console.error("Error al actualizar puestos:", error);
        alert("Hubo un error al guardar los mostradores.");
    });
}