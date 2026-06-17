// ==========================================================================
// MÓDULO 1: GESTIÓN DEL CARRITO DE COMPRAS Y SESIÓN
// ==========================================================================

/**
 * Agrega un producto al carrito comunicándose con el servidor en segundo plano.
 * Lee si el cliente está en un puesto específico por la URL (?puesto=...)
 */
function agregarAlCarrito(productoId) {
    const parametros = new URLSearchParams(window.location.search);
    const puesto = parametros.get('puesto') || '';

    fetch(`/carrito/agregar/${productoId}/?puesto=${puesto}`)
        .then(respuesta => respuesta.json())
        .then(datos => {
            if(datos.status === 'ok') {
                // Actualiza la burbujita roja con la cantidad de items
                document.getElementById('badge-contador').innerText = datos.total_items;
                // Si el menú lateral está abierto, lo actualiza visualmente en el momento
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) {
                    cargarDetalleCarrito();
                }
            }
        });
}

/**
 * Abre el panel lateral del carrito y el fondo oscuro (overlay)
 */
function abrirCarrito() {
    document.getElementById('carrito-sidebar').classList.add('abierto');
    document.getElementById('carrito-overlay').classList.add('activo');
    cargarDetalleCarrito(); // Dibuja los productos actuales
}

/**
 * Cierra el panel lateral del carrito
 */
function cerrarCarrito() {
    document.getElementById('carrito-sidebar').classList.remove('abierto');
    document.getElementById('carrito-overlay').classList.remove('activo');
}

/**
 * Le pide al servidor (Django) el estado actual del carrito y dibuja el HTML.
 * El servidor ya se encarga de calcular los precios con los extras sumados.
 */
function cargarDetalleCarrito() {
    fetch('/carrito/ver/')
        .then(res => res.json())
        .then(datos => {
            const contenedor = document.getElementById('carrito-items');
            contenedor.innerHTML = ''; 
            
            // Si el carrito está vacío, mostramos un mensaje amigable
            if (datos.items.length === 0) {
                contenedor.innerHTML = '<p style="text-align:center; color:var(--texto-mutado); margin-top:20px;">Tu carrito está vacío.</p>';
                document.getElementById('carrito-precio-total').innerText = '0.00';
            } else {
                // Iteramos sobre cada producto y lo dibujamos en la lista
                datos.items.forEach(item => {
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
                // Imprime el Total General
                document.getElementById('carrito-precio-total').innerText = parseFloat(datos.total_general).toFixed(2);
            }
        });
}

// Funciones de control de cantidad (Suman, Restan y Borran items específicos)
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

/**
 * Vacía la memoria entera del carrito. Usa un popup de confirmación elegante.
 */
function vaciarCarritoTotal() {
    Swal.fire({
        title: '¿Vaciar todo el pedido?',
        text: "Vas a eliminar todos los productos del carrito.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#dc3545',
        cancelButtonColor: '#6c757d',
        confirmButtonText: 'Sí, vaciar',
        cancelButtonText: 'Cancelar'
    }).then((result) => {
        if (result.isConfirmed) {
            fetch('/carrito/limpiar/').then(res => res.json()).then(datos => {
                if(datos.status === 'ok') { 
                    document.getElementById('badge-contador').innerText = '0'; 
                    cargarDetalleCarrito(); 
                }
            });
        }
    });
}

// ==========================================================================
// MÓDULO 2: CHECKOUT Y PREPARACIÓN DEL MODAL DE ENTREGA
// ==========================================================================

/**
 * Prepara la ventana modal de cobro antes de mostrarla.
 * Aplica reglas de negocio (ej: si es la Parrilla de la cancha, oculta la opción "Mesa").
 */
function abrirModalEntrega() {
    // Si el carrito vale cero, no deja avanzar
    const total = document.getElementById('carrito-precio-total').innerText;
    if (total === '0.00' || total === '0') { 
        Swal.fire({ icon: 'info', title: 'Carrito Vacío', text: 'Agregá algo rico antes de confirmar tu pedido.', confirmButtonColor: '#1e7b45' });
        return; 
    }

    cerrarCarrito(); 
    document.getElementById('modal-entrega').classList.add('activo');
    document.body.style.overflow = 'hidden'; // Evita que la página scrollee por detrás

    const parametros = new URLSearchParams(window.location.search);
    const puestoActual = parametros.get('puesto') || ''; 

    // Referencias a los botones del DOM
    const radioEfectivo = document.querySelector('input[name="tipo_pago"][value="efectivo"]');
    const labelEfectivo = document.getElementById('label-efectivo');
    const avisoPago = document.getElementById('aviso-pago');
    const radioMP = document.querySelector('input[name="tipo_pago"][value="mercadopago"]');
    const labelMesa = document.getElementById('label-mesa');
    const radioMostrador = document.querySelector('input[name="tipo_entrega"][value="mostrador"]');

    // REGLA: Puestos que no tienen mesas para atender
    const puestosSinMesa = ['kiosco', 'barra', 'parrilla', 'foodtruck'];
    if (puestosSinMesa.includes(puestoActual)) {
        labelMesa.style.display = 'none';
        radioMostrador.checked = true; 
        toggleFormularioMesa(); 
    } else { labelMesa.style.display = 'block'; }

    // REGLA: Puestos alejados de la caja no pueden cobrar en efectivo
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

/**
 * Muestra u oculta la caja para escribir el número de mesa
 */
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

// ==========================================================================
// MÓDULO 3: PROCESAMIENTO AJAX HACIA DJANGO Y MERCADO PAGO / WHATSAPP
// ==========================================================================

/**
 * Valida los datos del cliente, envía la orden a Python y decide a dónde llevar al usuario
 */
function validarYEnviar(event) {
    if (event) event.preventDefault();

    // Recolectamos lo que escribió el cliente
    let nombreCliente = document.getElementById('nombre_cliente').value.trim();
    const telefonoCliente = document.getElementById('telefono_cliente').value.trim(); 
    const comentarios = document.getElementById('comentarios_pedido') ? document.getElementById('comentarios_pedido').value.trim() : "";
    const tipoEntregaElement = document.querySelector('input[name="tipo_entrega"]:checked');
    const tipoPagoElement = document.querySelector('input[name="tipo_pago"]:checked');
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    
    // VALIDACIONES DE SEGURIDAD
    if(!tipoEntregaElement || !tipoPagoElement) { 
        Swal.fire({ icon: 'warning', title: 'Faltan datos', text: 'Por favor completá opciones de entrega y pago.', confirmButtonColor: '#1e7b45' }); 
        return; 
    }
    
    const tipoEntrega = tipoEntregaElement.value;
    const tipoPago = tipoPagoElement.value;
    let numeroMesa = "";
    
    if (nombreCliente === "") { 
        Swal.fire({ icon: 'warning', title: 'Falta tu nombre', text: 'Escribí tu nombre y apellido para identificarte.', confirmButtonColor: '#1e7b45' }); 
        return; 
    }
    if (telefonoCliente === "") { 
        Swal.fire({ icon: 'warning', title: 'Falta tu teléfono', text: 'Ingresá tu WhatsApp para avisarte.', confirmButtonColor: '#1e7b45' }); 
        return; 
    }

    if (tipoEntrega === 'mesa') {
        numeroMesa = document.getElementById('numero_mesa').value.trim();
        if (numeroMesa === "") { 
            Swal.fire({ icon: 'warning', title: 'Número de Mesa', text: 'Ingresá el número de mesa donde estás.', confirmButtonColor: '#1e7b45' }); 
            return; 
        }
    }

    // Unificamos los comentarios con el checkbox de "Traer Cubiertos"
    let comentariosFinales = comentarios;
    if (tipoEntrega === 'mesa') {
        const checkArmar = document.getElementById('armar_mesa');
        if (checkArmar && checkArmar.checked) comentariosFinales = comentariosFinales ? comentariosFinales + " | 🍽️ FALTA ARMAR MESA" : "🍽️ FALTA ARMAR MESA";
    }
    
    // Lo guardamos todo junto en el nombre del cliente para que salga en el ticket
    if (comentariosFinales !== "") nombreCliente = `${nombreCliente} (Nota: ${comentariosFinales})`.substring(0, 99); 

    // Bloqueo del botón para evitar clicks dobles por accidente
    const btnSubmit = document.querySelector('#modal-entrega .btn-pagar-block');
    btnSubmit.innerText = "Procesando...";
    btnSubmit.disabled = true;

    // Paquete de datos para el servidor
    const formData = new FormData();
    formData.append('nombre_cliente', nombreCliente);
    formData.append('telefono_cliente', telefonoCliente); 
    formData.append('tipo_entrega', tipoEntrega);
    formData.append('numero_mesa', numeroMesa);
    formData.append('tipo_pago', tipoPago);

    // Enviar a Django
    fetch('/procesar/', { method: 'POST', body: formData, headers: { 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': csrfToken } })
    .then(res => res.json())
    .then(datos => {
        btnSubmit.innerText = "Enviar Pedido 🚀";
        btnSubmit.disabled = false;

        if (datos.status === 'ok') {
            cerrarModalEntrega();
            
            // RUTEO SEGÚN EL PAGO
            if (tipoPago === 'mercadopago') {
                if (datos.mp_id) window.location.href = `https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=${datos.mp_id}`;
                else Swal.fire({ icon: 'error', title: 'Error de cobro', text: 'El servidor no generó el link de Mercado Pago.' });
            } else {
                // Flujo de Efectivo -> WhatsApp Directo
                let telefonoBuffet = "5491178246455"; 
                let mensaje = `Hola soy ${nombreCliente}, este es mi pedido #${datos.pedido_id} y pago en efectivo.`;
                
                // 🔥 AVISO DE PARRILLA AL WHATSAPP: Si el HTML del carrito contiene "Punto:", sumamos la advertencia
                if (document.getElementById('carrito-items').innerText.includes('Punto:')) {
                    mensaje += `\n\n🥩 (La carne tiene un tiempo de espera de 20 min a 40 min según el tipo de cocción)`;
                }

                let urlWhatsApp = `https://wa.me/${telefonoBuffet}?text=${encodeURIComponent(mensaje)}`;
                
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
            }
        } else {
            Swal.fire({ icon: 'error', title: 'Oops...', text: "Error: " + datos.mensaje });
        }
    }).catch(error => { 
        btnSubmit.innerText = "Enviar Pedido 🚀"; 
        btnSubmit.disabled = false; 
        Swal.fire({ icon: 'error', title: 'Error de red', text: 'No se pudo conectar con el servidor.' });
    });
}

// ==========================================================================
// MÓDULO 4: CREADOR DINÁMICO DE DISEÑO VISUAL (Acordeón, Radios y Checkboxes)
// ==========================================================================

document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.opciones-contenedor').forEach(contenedor => {
        
        // Mapeamos los datos de Django para convertirlos en botones en la web
        const atributos = [
            { nombre: 'Variante', valor: contenedor.dataset.variante, clave: 'variante', tipo: 'radio' },
            { nombre: 'Guarnición', valor: contenedor.dataset.guarnicion, clave: 'guarnicion', tipo: 'radio' },
            { nombre: 'Punto de cocción', valor: contenedor.dataset.punto, clave: 'punto', tipo: 'radio' },
            { nombre: 'Relleno', valor: contenedor.dataset.relleno, clave: 'relleno', tipo: 'radio' },
            { nombre: 'Salsa', valor: contenedor.dataset.salsa, clave: 'salsa', tipo: 'radio' },
            { nombre: 'Hielo', valor: contenedor.dataset.hielo, clave: 'hielo', tipo: 'radio' },
            // 🔥 El Adicional es el único que usa checkbox (selección múltiple)
            { nombre: 'Adicional', valor: contenedor.dataset.adicional, clave: 'adicional', tipo: 'checkbox' } 
        ];

        let tieneOpciones = false;

        // Creamos la "caja fuerte" (Acordeón) que oculta los botones
        const wrapper = document.createElement('div');
        wrapper.className = 'opciones-wrapper';
        wrapper.style.display = 'none'; // Arranca escondida
        wrapper.style.flexDirection = 'column';
        wrapper.style.gap = '8px';

        atributos.forEach(attr => {
            if (attr.valor && attr.valor.trim() !== '') {
                tieneOpciones = true;
                
                const grupo = document.createElement('div');
                grupo.className = `opciones-grupo grupo-${attr.clave}-${contenedor.dataset.id}`;
                grupo.dataset.clave = attr.clave;
                grupo.dataset.requerido = (attr.tipo === 'radio') ? 'true' : 'false';

                const txtOpcional = (attr.tipo === 'checkbox') ? ' (Opcional)' : '';
                grupo.innerHTML = `<div class="opciones-titulo">Elegí ${attr.nombre}${txtOpcional}:</div>`;

                // Dividimos el texto que viene de Python por las comas
                attr.valor.split(',').forEach((opcion) => {
                    const label = document.createElement('label');
                    label.className = 'opcion-item';
                    
                    const input = document.createElement('input');
                    input.type = attr.tipo;
                    input.value = opcion.trim();
                    
                    if (attr.tipo === 'radio') {
                        input.name = `radio-${attr.clave}-${contenedor.dataset.id}`;
                    } else {
                        input.className = `chk-adicional-${contenedor.dataset.id}`;
                    }

                    // Si el usuario toca un botón, quitamos la alerta roja de error
                    input.addEventListener('change', () => { grupo.classList.remove('error'); });

                    const marcador = document.createElement('div');
                    marcador.className = 'opcion-marcador';

                    label.appendChild(input);
                    label.appendChild(marcador);
                    label.appendChild(document.createTextNode(opcion.trim()));
                    
                    grupo.appendChild(label);
                });
                
                // 🔥 AVISO DE PARRILLA VISUAL EN LA TARJETA
                // Si la categoría que estamos creando se llama 'punto', le encajamos el texto amarillo abajo
                if (attr.clave === 'punto') {
                    const avisoParrilla = document.createElement('div');
                    avisoParrilla.style.fontSize = '0.8rem';
                    avisoParrilla.style.color = 'var(--dorado-sanmartin)';
                    avisoParrilla.style.fontWeight = 'bold';
                    avisoParrilla.style.marginTop = '4px';
                    avisoParrilla.innerHTML = '⏱️ La carne tiene una espera de 20 a 40 min según cocción.';
                    grupo.appendChild(avisoParrilla);
                }

                wrapper.appendChild(grupo); 
            }
        });

        // Solo si el producto tiene botones de opciones, fabricamos el botón de "Personalizar"
        if (tieneOpciones) {
            const btnToggle = document.createElement('button');
            btnToggle.type = 'button';
            btnToggle.className = 'btn-toggle-opciones';
            btnToggle.innerHTML = `Personalizar <span class="icono-toggle">▼</span>`;
            
            // Lógica de Acordeón: Abre y Cierra el menú
            btnToggle.addEventListener('click', () => {
                if (wrapper.style.display === 'none') {
                    wrapper.style.display = 'flex';
                    btnToggle.innerHTML = `Ocultar <span class="icono-toggle">▲</span>`;
                    btnToggle.classList.add('abierto');
                } else {
                    wrapper.style.display = 'none';
                    btnToggle.innerHTML = `Personalizar <span class="icono-toggle">▼</span>`;
                    btnToggle.classList.remove('abierto');
                }
            });

            contenedor.appendChild(btnToggle);
            contenedor.appendChild(wrapper);
        }
    });
});

/**
 * Valida los checkboxes/radios y los envía al servidor
 */
function agregarConOpciones(productoId) {
    const contenedor = document.querySelector(`.opciones-contenedor[data-id="${productoId}"]`);
    const parametrosActuales = new URLSearchParams(window.location.search);
    const puesto = parametrosActuales.get('puesto') || '';
    
    let fetchParams = new URLSearchParams();
    if (puesto) fetchParams.append('puesto', puesto);
    
    let faltanOpciones = false;
    let teniaPuntoDeCoccion = false;

    // Validación de todos los grupos de opciones
    contenedor.querySelectorAll('.opciones-grupo').forEach(grupo => {
        const clave = grupo.dataset.clave;
        const esRequerido = grupo.dataset.requerido === 'true';

        // Si es Radio, debe haber uno marcado sí o sí
        if (esRequerido) {
            const inputSeleccionado = grupo.querySelector(`input[type="radio"]:checked`);
            if (!inputSeleccionado) {
                grupo.classList.add('error'); // Prende el borde rojo animado
                faltanOpciones = true;
            } else {
                fetchParams.append(clave, inputSeleccionado.value);
                if (clave === 'punto') teniaPuntoDeCoccion = true; // El radar detecta que pidió Carne
            }
        } 
        // Si es Checkbox, juntamos todos los elegidos con el símbolo "+"
        else if (clave === 'adicional') {
            let adicionalesElegidos = [];
            grupo.querySelectorAll('input[type="checkbox"]:checked').forEach(chk => {
                adicionalesElegidos.push(chk.value);
            });
            if (adicionalesElegidos.length > 0) {
                fetchParams.append('adicional', adicionalesElegidos.join(' + '));
            }
        }
    });

    // Si faltan opciones, interrumpimos el proceso
    if (faltanOpciones) { 
        // Si el menú estaba cerrado, lo abrimos a la fuerza para que el cliente vea qué le faltó
        const wrapper = contenedor.querySelector('.opciones-wrapper');
        const btnToggle = contenedor.querySelector('.btn-toggle-opciones');
        if (wrapper && wrapper.style.display === 'none') {
            wrapper.style.display = 'flex';
            if (btnToggle) {
                btnToggle.innerHTML = `Ocultar <span class="icono-toggle">▲</span>`;
                btnToggle.classList.add('abierto');
            }
        }
        
        Swal.fire({ 
            icon: 'error', 
            title: 'Falta seleccionar opciones', 
            text: 'Por favor, seleccioná las opciones marcadas en rojo.', 
            confirmButtonColor: '#1e7b45' 
        }); 
        return; 
    }

    const urlFinal = `/carrito/agregar/${productoId}/?${fetchParams.toString()}`;
    const boton = contenedor.nextElementSibling;
    const textoOriginal = boton.innerText;
    
    // Botón en modo carga
    boton.innerText = "Cargando...";
    boton.disabled = true;
    
    fetch(urlFinal)
        .then(response => response.json())
        .then(data => {
            boton.disabled = false; 
            if (data.status === 'ok') {
                
                // 🔥 POPUP DE AVISO DE PARRILLA SI ELIGIÓ CARNE
                if (teniaPuntoDeCoccion) {
                    Swal.fire({
                        icon: 'info',
                        title: '¡Marchando a la Parrilla! 🥩',
                        text: 'Recordá que la carne tiene un tiempo de espera de 20 a 40 minutos según el punto de cocción elegido.',
                        confirmButtonColor: '#dfb23e',
                        timer: 5000
                    });
                }

                // Efecto visual de botón exitoso
                boton.innerText = "¡Agregado! ✔";
                boton.style.backgroundColor = "var(--verde-sanmartin)";
                
                // Limpiamos los botones seleccionados para dejar la tarjeta como nueva
                contenedor.querySelectorAll('input').forEach(input => input.checked = false);
                
                // Ocultamos el menú Acordeón de vuelta
                const wrapper = contenedor.querySelector('.opciones-wrapper');
                const btnToggle = contenedor.querySelector('.btn-toggle-opciones');
                if (wrapper) wrapper.style.display = 'none';
                if (btnToggle) {
                    btnToggle.innerHTML = `Personalizar <span class="icono-toggle">▼</span>`;
                    btnToggle.classList.remove('abierto');
                }

                // Devolvemos el botón a su color original después de 1.5 seg
                setTimeout(() => { boton.innerText = textoOriginal; boton.style.backgroundColor = ""; }, 1500);
                
                document.getElementById('badge-contador').innerText = data.total_items;
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) cargarDetalleCarrito();
            }
        }).catch(error => {
            boton.disabled = false;
            boton.innerText = textoOriginal;
        });
}

// ==========================================================================
// MÓDULO 5: DASHBOARD, PANEL DE CONTROL Y ADMINISTRACIÓN AJAX
// ==========================================================================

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
    
    if(requiereConfirmacion) {
        Swal.fire({
            title: '¿Seguro que querés cancelar?',
            text: "Esta acción no se puede deshacer.",
            icon: 'warning',
            showCancelButton: true,
            confirmButtonColor: '#dc3545',
            cancelButtonColor: '#6c757d',
            confirmButtonText: 'Sí, cancelar pedido'
        }).then((result) => {
            if (result.isConfirmed) { procesarCambioEstado(elemento, nuevoEstado); }
        });
    } else {
        procesarCambioEstado(elemento, nuevoEstado);
    }
}

function procesarCambioEstado(elemento, nuevoEstado) {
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
                if(etiqueta) { etiqueta.innerText = 'Cancelado'; etiqueta.style.background = 'var(--error, #dc3545)'; etiqueta.style.color = 'white'; }
                if(contenedorBotones) contenedorBotones.style.display = 'none'; 
            } else if (nuevoEstado === 'listo') {
                tr.style.borderLeft = '5px solid var(--verde-sanmartin, #28a745)';
                if(etiqueta) { etiqueta.innerText = '¡Listo!'; etiqueta.style.background = 'var(--verde-sanmartin, #28a745)'; etiqueta.style.color = 'white'; }
                if(contenedorBotones) contenedorBotones.style.display = 'none'; 
            } else {
                if(etiqueta) { etiqueta.innerText = 'En Preparación'; etiqueta.style.background = 'var(--azul-sanmartin, #007bff)'; etiqueta.style.color = 'white'; }
                elemento.innerHTML = textoOriginal;
                elemento.style.pointerEvents = 'auto';
            }
        }
    }).catch(error => { elemento.innerHTML = textoOriginal; elemento.style.pointerEvents = 'auto'; Swal.fire({ icon: 'error', title: 'Oops...', text: 'Hubo un error de conexión.' }); });
}

function editarPrecioAjax(event, form) {
    event.preventDefault();
    const btn = form.querySelector('button');
    const originalText = btn.innerText;
    btn.innerText = '...';
    fetch(form.action, { method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => { btn.innerText = 'OK'; btn.style.background = 'var(--verde-sanmartin)'; setTimeout(() => { btn.innerText = originalText; btn.style.background = ''; }, 1500); });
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
    Swal.fire({
        title: '¿Borrar producto?',
        text: "Desaparecerá del menú permanentemente.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#dc3545',
        cancelButtonColor: '#6c757d',
        confirmButtonText: 'Borrar'
    }).then((result) => {
        if (result.isConfirmed) {
            fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
            .then(() => { const tr = el.closest('tr'); tr.style.transition = "0.3s"; tr.style.opacity = "0"; setTimeout(() => tr.remove(), 300); });
        }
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
    document.querySelectorAll('.filtros-mostrador button').forEach(btn => { btn.classList.remove('btn-azul', 'active'); btn.classList.add('btn-gris'); });
    btnActivo.classList.remove('btn-gris');
    btnActivo.classList.add('btn-azul', 'active');
    document.querySelectorAll('.fila-pedido').forEach(fila => { fila.style.display = (puestoSlug === 'todos' || fila.getAttribute('data-puesto') === puestoSlug) ? '' : 'none'; });
}

function actualizarPuestosAjax(event, form) {
    event.preventDefault(); 
    fetch(form.action, { method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => { form.style.backgroundColor = "rgba(40, 167, 69, 0.1)"; setTimeout(() => form.style.backgroundColor = "transparent", 800); })
    .catch(error => Swal.fire({ icon: 'error', title: 'Oops...', text: 'Hubo un error al guardar los mostradores.' }));
}
