// ==========================================================================
// # MÓDULO 0: PANTALLA DE CARGA MODERNA SAN MARTÍN
// ==========================================================================

document.addEventListener('DOMContentLoaded', function() {
    const porcentajeEl = document.getElementById('carga-porcentaje');
    const preloader = document.getElementById('pantalla-carga');
    if (!preloader) {
        document.body.classList.remove('bloquear-scroll');
        return;
    }
    let progreso = 0;
    let finalizado = false;
    const intervalo = setInterval(() => {
        if (!porcentajeEl || finalizado) return;
        if (progreso < 90) {
            progreso += Math.floor(Math.random() * 12) + 4;
            if (progreso > 90) progreso = 90;
            porcentajeEl.textContent = progreso + '%';
        }
    }, 90);
    window.addEventListener('load', function() {
        if (finalizado) return;
        finalizado = true;
        clearInterval(intervalo);
        if (porcentajeEl) {
            porcentajeEl.textContent = '100%';
        }
        setTimeout(() => {
            preloader.style.opacity = '0';
            preloader.style.visibility = 'hidden';
            document.body.classList.remove('bloquear-scroll');
            setTimeout(() => {
                if (preloader.parentNode) {
                    preloader.remove();
                }
            }, 600);
        }, 250);
    });
});
// ==========================================================================
// # MÓDULO 1: GESTIÓN DEL CARRITO DE COMPRAS Y SESIÓN
// ==========================================================================

document.addEventListener("DOMContentLoaded", function() {
    const badge = document.getElementById('badge-contador');
    if (badge) {
        fetch('/carrito/ver/')
            .then(res => res.json())
            .then(datos => {
                let total = 0;
                if (datos.items && datos.items.length > 0) {
                    datos.items.forEach(item => {
                        total += item.cantidad;
                    });
                }
                badge.innerText = total;
            })
            .catch(err => console.log('Error sincronizando carrito'));
    }
});
function agregarAlCarrito(productoId) {
    const parametros = new URLSearchParams(window.location.search);
    const puesto = parametros.get('puesto') || '';
    const ahora = new Date();
    const hora = ahora.getHours();
    const diaSemana = ahora.getDay();
    if (puesto === 'foodtruck') {
        if (hora < 10 || hora >= 18) {
            Swal.fire({
                icon: 'warning',
                title: 'Foodtruck Cerrado 🌙',
                text: 'El Foodtruck solo toma pedidos de 10:00 a 18:00 hs.',
                confirmButtonColor: '#dfb23e',
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            });
            return;
        }
    } else {
        if (diaSemana === 1 || diaSemana === 2) {
            if (hora < 8 || hora >= 21) {
                Swal.fire({
                    icon: 'warning',
                    title: 'Buffet Cerrado 🌙',
                    text: 'Hoy tomamos pedidos de 08:00 a 21:00 hs. ¡Pero podés ir mirando el menú para tentarte!',
                    confirmButtonColor: '#dfb23e',
                    background: 'var(--card-bg)',
                    color: 'var(--text-color)'
                });
                return;
            }
        } else if (diaSemana === 3 || diaSemana === 4 || diaSemana === 5) {
            if (hora < 8 || hora >= 23) {
                 Swal.fire({
                     icon: 'warning',
                     title: 'Buffet Cerrado 🌙',
                     text: 'Hoy tomamos pedidos de 08:00 a 23:00 hs. ¡Pero podés ir mirando el menú para tentarte!',
                     confirmButtonColor: '#dfb23e',
                     background: 'var(--card-bg)',
                     color: 'var(--text-color)'
                 });
                 return;
            }
        } else {
            if (hora < 8 || hora >= 19) {
                 Swal.fire({
                     icon: 'warning',
                     title: 'Buffet Cerrado 🌙',
                     text: 'Hoy tomamos pedidos de 08:00 a 19:00 hs. ¡Pero podés ir mirando el menú para tentarte!',
                     confirmButtonColor: '#dfb23e',
                     background: 'var(--card-bg)',
                     color: 'var(--text-color)'
                 });
                 return;
            }
        }
    }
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
                document.getElementById('carrito-precio-total').innerText = parseFloat(datos.total_general).toFixed(2);
            }
        });
}
function sumarItem(llave) {
    fetch(`/carrito/sumar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') {
            document.getElementById('badge-contador').innerText = datos.total_items;
            cargarDetalleCarrito();
        }
    });
}
function restarItem(llave) {
    fetch(`/carrito/restar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') {
            document.getElementById('badge-contador').innerText = datos.total_items;
            cargarDetalleCarrito();
        }
    });
}
function eliminarItem(llave) {
    fetch(`/carrito/eliminar/${llave}/`).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') {
            document.getElementById('badge-contador').innerText = datos.total_items;
            cargarDetalleCarrito();
        }
    });
}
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
// # MÓDULO 2: CHECKOUT Y PREPARACIÓN DEL MODAL DE ENTREGA
// ==========================================================================

function abrirModalEntrega() {
    const total = document.getElementById('carrito-precio-total').innerText;
    if (total === '0.00' || total === '0') {
        Swal.fire({
            icon: 'info',
            title: 'Carrito Vacío',
            text: 'Agregá algo rico antes de confirmar tu pedido.',
            confirmButtonColor: '#1e7b45'
        });
        return;
    }
    const parametros = new URLSearchParams(window.location.search);
    const puestoActual = parametros.get('puesto') || '';
    const ahora = new Date();
    const hora = ahora.getHours();
    const diaSemana = ahora.getDay();
    if (puestoActual === 'foodtruck') {
        if (hora < 10 || hora >= 18) {
            Swal.fire({
                icon: 'warning',
                title: 'Foodtruck Cerrado 🌙',
                text: 'Solo tomamos pedidos de 10:00 a 18:00 hs.',
                confirmButtonColor: '#dfb23e',
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            });
            return;
        }
    } else {
        if (diaSemana === 1 || diaSemana === 2) {
            if (hora < 8 || hora >= 21) {
                Swal.fire({
                    icon: 'warning',
                    title: 'Buffet Cerrado 🌙',
                    text: 'Hoy tomamos pedidos hasta las 21:00 hs.',
                    confirmButtonColor: '#dfb23e',
                    background: 'var(--card-bg)',
                    color: 'var(--text-color)'
                });
                return;
            }
        } else if (diaSemana === 3 || diaSemana === 4 || diaSemana === 5) {
            if (hora < 8 || hora >= 23) {
                 Swal.fire({
                     icon: 'warning',
                     title: 'Buffet Cerrado 🌙',
                     text: 'Hoy tomamos pedidos hasta las 23:00 hs.',
                     confirmButtonColor: '#dfb23e',
                     background: 'var(--card-bg)',
                     color: 'var(--text-color)'
                 });
                 return;
            }
        } else {
            if (hora < 8 || hora >= 19) {
                 Swal.fire({
                     icon: 'warning',
                     title: 'Buffet Cerrado 🌙',
                     text: 'Hoy tomamos pedidos hasta las 19:00 hs.',
                     confirmButtonColor: '#dfb23e',
                     background: 'var(--card-bg)',
                     color: 'var(--text-color)'
                 });
                 return;
            }
        }
    }
    cerrarCarrito();
    document.getElementById('modal-entrega').classList.add('activo');
    document.body.style.overflow = 'hidden';
    const labelMesa = document.getElementById('label-mesa');
    const radioMostrador = document.querySelector('input[name="tipo_entrega"][value="mostrador"]');
    const puestosSinMesa = ['kiosco', 'barra', 'parrilla', 'foodtruck'];
    if (puestosSinMesa.includes(puestoActual)) {
        if(labelMesa) labelMesa.style.display = 'none';
        if(radioMostrador) radioMostrador.checked = true;
    } else {
        if(labelMesa) labelMesa.style.display = 'block';
    }
    toggleFormularioMesa();
}
function cerrarModalEntrega() {
    document.getElementById('modal-entrega').classList.remove('activo');
    document.body.style.overflow = 'auto';
}
function toggleFormularioMesa() {
    const opcionMesa = document.querySelector('input[name="tipo_entrega"]:checked');
    const pagoEfectivo = document.querySelector('input[name="tipo_pago"]:checked');
    const formMesa = document.getElementById('form-mesa');
    const formTelefono = document.getElementById('form-telefono');
    if (formTelefono) {
        if (pagoEfectivo && pagoEfectivo.value === 'efectivo') {
            formTelefono.classList.remove('oculto');
            formTelefono.style.display = 'flex';
        } else {
            formTelefono.classList.add('oculto');
            formTelefono.style.display = 'none';
        }
    }
    if (formMesa) {
        if (opcionMesa && opcionMesa.value === 'mesa') {
            formMesa.classList.remove('oculto');
            formMesa.style.display = 'flex';
        } else {
            formMesa.classList.add('oculto');
            formMesa.style.display = 'none';
        }
    }
    const totalTexto = document.getElementById('carrito-precio-total').innerText;
    const totalOriginal = parseFloat(totalTexto) || 0;
    let totalFinal = totalOriginal;
    const avisoDescuento = document.getElementById('modal-descuento-aviso');
    const modalTotalFinal = document.getElementById('modal-total-final');
    const modalTotalOriginal = document.getElementById('modal-total-original');
    const resumenPago = document.getElementById('resumen-pago');
    const descuentoActivo =
        resumenPago &&
        (
            resumenPago.dataset.descuentoActivo === '1' ||
            resumenPago.dataset.descuentoActivo === 'true'
        );

    const descuentoPorcentaje = resumenPago
        ? (parseFloat(resumenPago.dataset.descuentoPorcentaje || '0') || 0)
        : 0;

    if (descuentoActivo && descuentoPorcentaje > 0 && pagoEfectivo && pagoEfectivo.value === 'efectivo') {
        totalFinal = totalOriginal * (1 - (descuentoPorcentaje / 100));
        if(avisoDescuento) avisoDescuento.style.display = 'inline-block';
        if(modalTotalOriginal) {
            modalTotalOriginal.style.display = 'inline';
            modalTotalOriginal.innerText = '$' + totalOriginal.toFixed(2);
        }
    } else {
        if(avisoDescuento) avisoDescuento.style.display = 'none';
        if(modalTotalOriginal) modalTotalOriginal.style.display = 'none';
    }
    if (modalTotalFinal) {
        modalTotalFinal.innerText = '$' + totalFinal.toFixed(2);
    }
}
// ==========================================================================
// # MÓDULO 3: PROCESAMIENTO AJAX HACIA DJANGO Y MERCADO PAGO / NAVE / WA
// ==========================================================================

function validarYEnviar(event) {
    if (event) event.preventDefault();
    let nombreCliente = document.getElementById('nombre_cliente').value.trim();
    const telefonoInput = document.getElementById('telefono_cliente');
    const telefonoCliente = telefonoInput ? telefonoInput.value.trim() : "";
    const comentarios = document.getElementById('comentarios_pedido') ? document.getElementById('comentarios_pedido').value.trim() : "";
    const tipoEntregaElement = document.querySelector('input[name="tipo_entrega"]:checked');
    const tipoPagoElement = document.querySelector('input[name="tipo_pago"]:checked');
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    if(!tipoEntregaElement || !tipoPagoElement) {
        Swal.fire({
            icon: 'warning',
            title: 'Faltan datos',
            text: 'Por favor completá opciones de entrega y pago.',
            confirmButtonColor: '#1e7b45'
        });
        return;
    }
    const tipoEntrega = tipoEntregaElement.value;
    const tipoPago = tipoPagoElement.value;
    let numeroMesa = "";
    if (nombreCliente === "") {
        Swal.fire({
            icon: 'warning',
            title: 'Falta tu nombre',
            text: 'Escribí tu nombre y apellido para identificarte.',
            confirmButtonColor: '#1e7b45'
        });
        return;
    }
    if (tipoPago === 'efectivo' && telefonoCliente === "") {
        Swal.fire({
            icon: 'warning',
            title: 'Teléfono requerido',
            text: 'Por favor dejanos tu WhatsApp para coordinar el pago.',
            confirmButtonColor: '#1e7b45'
        });
        return;
    }
    if (tipoEntrega === 'mesa') {
        numeroMesa = document.getElementById('numero_mesa').value.trim();
        if (numeroMesa === "") {
            Swal.fire({
                icon: 'warning',
                title: 'Número de Mesa',
                text: 'Ingresá el número de mesa donde estás.',
                confirmButtonColor: '#1e7b45'
            });
            return;
        }
    }
    let comentariosFinales = comentarios;
    if (tipoEntrega === 'mesa') {
        const checkArmar = document.getElementById('armar_mesa');
        if (checkArmar && checkArmar.checked) {
            comentariosFinales = comentariosFinales ? comentariosFinales + " | FALTA ARMAR MESA" : "FALTA ARMAR MESA";
        }
    }
    if (comentariosFinales !== "") {
        nombreCliente = `${nombreCliente} (Nota: ${comentariosFinales})`.substring(0, 99);
    }
    // 🔥 FIX DEL CARTEL TRANSPARENTE: Se actualizó background a var(--card-bg) 🔥
    Swal.fire({
        title: 'Procesando...',
        text: '¡Llevando el pedido a toda velocidad!',
        imageUrl: '/static/img/corriendo.gif',
        imageWidth: 120,
        showConfirmButton: false,
        allowOutsideClick: false,
        allowEscapeKey: false,
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    });
    const formData = new FormData();
    formData.append('nombre_cliente', nombreCliente);
    formData.append('telefono_cliente', telefonoCliente);
    formData.append('tipo_entrega', tipoEntrega);
    formData.append('numero_mesa', numeroMesa);
    formData.append('tipo_pago', tipoPago);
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
        if (datos.status === 'ok') {
            cerrarModalEntrega();
            if (tipoPago === 'mercadopago') {
                if (datos.mp_id) {
                    window.location.href = `https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=${datos.mp_id}`;
                } else {
                    Swal.fire({ icon: 'error', title: 'Error de cobro', text: 'El servidor no generó el link de Mercado Pago.', background: 'var(--card-bg)', color: 'var(--text-color)' });
                }
            } else if (tipoPago === 'nave') {
                if (datos.nave_url) {
                    window.location.href = datos.nave_url;
                } else {
                    Swal.fire({ title: '¡MODO / Nave!', text: 'Estamos terminando de configurar la conexión con Nave.', icon: 'info', confirmButtonColor: '#103b70', background: 'var(--card-bg)', color: 'var(--text-color)' });
                }
            } else if (tipoPago === 'efectivo') {
                let fraseUbicacion = tipoEntrega === 'mesa' ? `ando en la mesa ${numeroMesa}` : `pedí para retirar en el mostrador`;
                let mensajeWa = `Hola soy ${document.getElementById('nombre_cliente').value.trim()}, ${fraseUbicacion}, mi número de pedido es #${datos.pedido_id} y lo quiero confirmar para acercarme a pagarlo o avísame si me cobras cuando el pedido llegue a la mesa.`;
                let numeroBuffet = "5491178246455";
                let linkWa = `https://wa.me/${numeroBuffet}?text=${encodeURIComponent(mensajeWa)}`;
                Swal.fire({
                    title: '¡Pedido Registrado!',
                    text: 'Toca el botón para enviarnos un WhatsApp y confirmarnos tu pago.',
                    icon: 'success',
                    confirmButtonText: 'Enviar WhatsApp 💬',
                    confirmButtonColor: '#25D366',
                    allowOutsideClick: false,
                    background: 'var(--card-bg)',
                    color: 'var(--text-color)'
                }).then(() => {
                    window.open(linkWa, '_blank');
                    setTimeout(() => {
                        window.location.href = `/seguimiento/${datos.pedido_id}/`;
                    }, 500);
                });
            } else {
                window.location.href = `/seguimiento/${datos.pedido_id}/`;
            }
        } else {
            Swal.fire({ icon: 'error', title: 'Oops...', text: "Error: " + datos.mensaje, background: 'var(--card-bg)', color: 'var(--text-color)' });
        }
    }).catch(error => {
        Swal.fire({ icon: 'error', title: 'Error de red', text: 'No se pudo conectar con el servidor.', background: 'var(--card-bg)', color: 'var(--text-color)' });
    });
}
// ==========================================================================

// # MÓDULO 4: CREADOR DINÁMICO DE DISEÑO VISUAL
//           OPCIONES SIN CONFLICTO ENTRE PRODUCTOS REPETIDOS
// ==========================================================================

function actualizarPrecioVisual(contenedor) {
    if (!contenedor) {
        return;
    }
    const tarjeta =
        contenedor.closest(
            '.tarjeta-producto'
        );
    if (!tarjeta) {
        return;
    }
    const precioElement =
        tarjeta.querySelector(
            '.precio'
        );
    if (!precioElement) {
        return;
    }
    if (
        !precioElement.dataset.precioOriginal
    ) {
        const precioBaseTexto =
            precioElement.innerText
                .replace('$', '')
                .replace(',', '.');
        precioElement.dataset.precioOriginal =
            parseFloat(
                precioBaseTexto
            );
    }
    let precioActual =
        parseFloat(
            precioElement.dataset.precioOriginal
        );
    contenedor
        .querySelectorAll(
            'input:checked'
        )
        .forEach(
            input => {
                const texto =
                    input.value;
                if (
                    texto.includes(
                        '(+'
                    )
                ) {
                    const extra =
                        parseFloat(
                            texto
                                .split('(+')[1]
                                .split(')')[0]
                        );
                    if (
                        !isNaN(extra)
                    ) {
                        precioActual +=
                            extra;
                    }
                }
                if (
                    texto.includes(
                        '(-'
                    )
                ) {
                    const descuento =
                        parseFloat(
                            texto
                                .split('(-')[1]
                                .split(')')[0]
                        );
                    if (
                        !isNaN(
                            descuento
                        )
                    ) {
                        precioActual -=
                            descuento;
                    }
                }
            }
        );
    precioElement.innerText =
        '$'
        +
        precioActual.toFixed(
            2
        );
    precioElement.style.transition =
        'all 0.3s ease';
    precioElement.style.transform =
        'scale(1.15)';
    precioElement.style.color =
        'var(--naranja-sterak)';
    setTimeout(
        () => {
            precioElement.style.transform =
                'scale(1)';
            precioElement.style.color =
                '';
        },
        300
    );
}
// ==========================================================================
// # Generar Opciones
// ==========================================================================
document.addEventListener(
    'DOMContentLoaded',
    function () {
        document
            .querySelectorAll(
                '.opciones-contenedor'
            )
            .forEach(
                (
                    contenedor,
                    indiceContenedor
                ) => {
                    const atributos = [
                        {
                            nombre:
                                'Variante',
                            valor:
                                contenedor.dataset.variante,
                            clave:
                                'variante',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Guarnición',
                            valor:
                                contenedor.dataset.guarnicion,
                            clave:
                                'guarnicion',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Punto de cocción',
                            valor:
                                contenedor.dataset.punto,
                            clave:
                                'punto',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Relleno',
                            valor:
                                contenedor.dataset.relleno,
                            clave:
                                'relleno',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Salsa',
                            valor:
                                contenedor.dataset.salsa,
                            clave:
                                'salsa',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Hielo',
                            valor:
                                contenedor.dataset.hielo,
                            clave:
                                'hielo',
                            tipo:
                                'radio'
                        },
                        {
                            nombre:
                                'Adicional',
                            valor:
                                contenedor.dataset.adicional,
                            clave:
                                'adicional',
                            tipo:
                                'checkbox'
                        }
                    ];
                    let tieneOpciones =
                        false;
                    const wrapper =
                        document.createElement(
                            'div'
                        );
                    wrapper.className =
                        'opciones-wrapper';
                    wrapper.style.display =
                        'none';
                    wrapper.style.flexDirection =
                        'column';
                    wrapper.style.gap =
                        '8px';
                    const tarjetaProducto =
                        contenedor.closest(
                            '.tarjeta-producto'
                        );
                    const nombreDelPlato =
                        tarjetaProducto
                            ?
                            tarjetaProducto
                                .querySelector('h3')
                                .innerText
                                .toLowerCase()
                            :
                            '';
                    const esPlatoDeHuevo =
                        nombreDelPlato.includes(
                            'omel'
                        )
                        ||
                        nombreDelPlato.includes(
                            'tortilla'
                        );
                    atributos.forEach(
                        attr => {
                            if (
                                attr.valor
                                &&
                                attr.valor.trim()
                                !==
                                ''
                            ) {
                                tieneOpciones =
                                    true;
                                const grupo =
                                    document.createElement(
                                        'div'
                                    );
                                grupo.className =
                                    'opciones-grupo grupo-'
                                    +
                                    attr.clave
                                    +
                                    '-'
                                    +
                                    contenedor.dataset.id;
                                grupo.dataset.clave =
                                    attr.clave;
                                grupo.dataset.requerido =
                                    (
                                        attr.tipo
                                        ===
                                        'radio'
                                    )
                                        ?
                                        'true'
                                        :
                                        'false';
                                const txtOpcional =
                                    (
                                        attr.tipo
                                        ===
                                        'checkbox'
                                    )
                                        ?
                                        ' (Opcional)'
                                        :
                                        '';
                                grupo.innerHTML =
                                    '<div class="opciones-titulo">'
                                    +
                                    'Elegí '
                                    +
                                    attr.nombre
                                    +
                                    txtOpcional
                                    +
                                    ':'
                                    +
                                    '</div>';
                                attr.valor
                                    .split(',')
                                    .forEach(
                                        opcion => {
                                            const label =
                                                document.createElement(
                                                    'label'
                                                );
                                            label.className =
                                                'opcion-item';
                                            const input =
                                                document.createElement(
                                                    'input'
                                                );
                                            input.type =
                                                attr.tipo;
                                            input.value =
                                                opcion.trim();
                                            // Cada copia del producto
                                            // tiene su propio grupo de radios.
                                            if (
                                                attr.tipo
                                                ===
                                                'radio'
                                            ) {
                                                input.name =
                                                    'radio-'
                                                    +
                                                    attr.clave
                                                    +
                                                    '-'
                                                    +
                                                    contenedor.dataset.id
                                                    +
                                                    '-'
                                                    +
                                                    indiceContenedor;
                                            } else {
                                                input.className =
                                                    'chk-adicional-'
                                                    +
                                                    contenedor.dataset.id;
                                            }
                                            input.addEventListener(
                                                'change',
                                                () => {
                                                    grupo
                                                        .classList
                                                        .remove(
                                                            'error'
                                                        );
                                                    actualizarPrecioVisual(
                                                        contenedor
                                                    );
                                                }
                                            );
                                            const marcador =
                                                document.createElement(
                                                    'div'
                                                );
                                            marcador.className =
                                                'opcion-marcador';
                                            label.appendChild(
                                                input
                                            );
                                            label.appendChild(
                                                marcador
                                            );
                                            label.appendChild(
                                                document.createTextNode(
                                                    opcion.trim()
                                                )
                                            );
                                            grupo.appendChild(
                                                label
                                            );
                                        }
                                    );
                                if (
                                    attr.clave
                                    ===
                                    'punto'
                                    &&
                                    !esPlatoDeHuevo
                                ) {
                                    const avisoParrilla =
                                        document.createElement(
                                            'div'
                                        );
                                    avisoParrilla.style.fontSize =
                                        '0.8rem';
                                    avisoParrilla.style.color =
                                        'var(--naranja-brillo)';
                                    avisoParrilla.style.fontWeight =
                                        'bold';
                                    avisoParrilla.style.marginTop =
                                        '4px';
                                    avisoParrilla.innerHTML =
                                        '⏱️ La carne tiene una espera de 20 a 40 min según cocción.';
                                    grupo.appendChild(
                                        avisoParrilla
                                    );
                                }
                                wrapper.appendChild(
                                    grupo
                                );
                            }
                        }
                    );
                    if (
                        tieneOpciones
                    ) {
                        const btnToggle =
                            document.createElement(
                                'button'
                            );
                        btnToggle.type =
                            'button';
                        btnToggle.className =
                            'btn-toggle-opciones';
                        btnToggle.innerHTML =
                            'Personalizar '
                            +
                            '<span class="icono-toggle">▼</span>';
                        btnToggle.addEventListener(
                            'click',
                            () => {
                                if (
                                    wrapper.style.display
                                    ===
                                    'none'
                                ) {
                                    wrapper.style.display =
                                        'flex';
                                    btnToggle.innerHTML =
                                        'Ocultar '
                                        +
                                        '<span class="icono-toggle">▲</span>';
                                    btnToggle
                                        .classList
                                        .add(
                                            'abierto'
                                        );
                                } else {
                                    wrapper.style.display =
                                        'none';
                                    btnToggle.innerHTML =
                                        'Personalizar '
                                        +
                                        '<span class="icono-toggle">▼</span>';
                                    btnToggle
                                        .classList
                                        .remove(
                                            'abierto'
                                        );
                                }
                            }
                        );
                        contenedor.appendChild(
                            btnToggle
                        );
                        contenedor.appendChild(
                            wrapper
                        );
                    }
                }
            );
    }
);
// ==========================================================================
// # Agregar Producto Con Sus Opciones
// ==========================================================================
function agregarConOpciones(
    productoId,
    boton
) {
    // IMPORTANTE:
    // Ya no buscamos el producto en toda la página.
    // Buscamos dentro de la tarjeta exacta cuyo botón se tocó.
    const tarjeta =
        boton.closest(
            '.tarjeta-producto'
        );
    if (!tarjeta) {
        return;
    }
    const contenedor =
        tarjeta.querySelector(
            '.opciones-contenedor[data-id="'
            +
            productoId
            +
            '"]'
        );
    if (!contenedor) {
        return;
    }
    const parametrosActuales =
        new URLSearchParams(
            window.location.search
        );
    const puesto =
        parametrosActuales.get(
            'puesto'
        )
        ||
        '';
    let fetchParams =
        new URLSearchParams();
    if (puesto) {
        fetchParams.append(
            'puesto',
            puesto
        );
    }
    let faltanOpciones =
        false;
    let teniaPuntoDeCoccion =
        false;
    const tarjetaProducto =
        contenedor.closest(
            '.tarjeta-producto'
        );
    const nombreDelPlato =
        tarjetaProducto
            ?
            tarjetaProducto
                .querySelector('h3')
                .innerText
                .toLowerCase()
            :
            '';
    const esPlatoDeHuevo =
        nombreDelPlato.includes(
            'omel'
        )
        ||
        nombreDelPlato.includes(
            'tortilla'
        );
    contenedor
        .querySelectorAll(
            '.opciones-grupo'
        )
        .forEach(
            grupo => {
                const clave =
                    grupo.dataset.clave;
                const esRequerido =
                    grupo.dataset.requerido
                    ===
                    'true';
                if (
                    esRequerido
                ) {
                    const inputSeleccionado =
                        grupo.querySelector(
                            'input[type="radio"]:checked'
                        );
                    if (
                        !inputSeleccionado
                    ) {
                        grupo
                            .classList
                            .add(
                                'error'
                            );
                        faltanOpciones =
                            true;
                    } else {
                        grupo
                            .classList
                            .remove(
                                'error'
                            );
                        fetchParams.append(
                            clave,
                            inputSeleccionado.value
                        );
                        if (
                            clave
                            ===
                            'punto'
                            &&
                            !esPlatoDeHuevo
                        ) {
                            teniaPuntoDeCoccion =
                                true;
                        }
                    }
                } else if (
                    clave
                    ===
                    'adicional'
                ) {
                    let adicionalesElegidos =
                        [];
                    grupo
                        .querySelectorAll(
                            'input[type="checkbox"]:checked'
                        )
                        .forEach(
                            chk => {
                                adicionalesElegidos
                                    .push(
                                        chk.value
                                    );
                            }
                        );
                    if (
                        adicionalesElegidos.length
                        >
                        0
                    ) {
                        fetchParams.append(
                            'adicional',
                            adicionalesElegidos.join(
                                ' + '
                            )
                        );
                    }
                }
            }
        );
    // ======================================================================
    // # FALTAN OPCIONES
    // ======================================================================
    if (
        faltanOpciones
    ) {
        const wrapper =
            contenedor.querySelector(
                '.opciones-wrapper'
            );
        const btnToggle =
            contenedor.querySelector(
                '.btn-toggle-opciones'
            );
        if (
            wrapper
            &&
            wrapper.style.display
            ===
            'none'
        ) {
            wrapper.style.display =
                'flex';
            if (
                btnToggle
            ) {
                btnToggle.innerHTML =
                    'Ocultar '
                    +
                    '<span class="icono-toggle">▲</span>';
                btnToggle
                    .classList
                    .add(
                        'abierto'
                    );
            }
        }
        Swal.fire(
            {
                icon:
                    'error',
                title:
                    'Falta seleccionar opciones',
                text:
                    'Por favor, seleccioná las opciones marcadas en rojo.',
                confirmButtonColor:
                    '#ff6600'
            }
        );
        return;
    }
    // ======================================================================
    // # AGREGAR AL CARRITO
    // ======================================================================
    const urlFinal =
        '/carrito/agregar/'
        +
        productoId
        +
        '/?'
        +
        fetchParams.toString();
    const textoOriginal =
        boton.innerText;
    boton.innerText =
        'Cargando...';
    boton.disabled =
        true;
    fetch(
        urlFinal
    )
        .then(
            response =>
                response.json()
        )
        .then(
            data => {
                boton.disabled =
                    false;
                if (
                    data.status
                    ===
                    'ok'
                ) {
                    if (
                        teniaPuntoDeCoccion
                    ) {
                        Swal.fire(
                            {
                                icon:
                                    'info',
                                title:
                                    '¡Marchando a la Parrilla! 🥩',
                                text:
                                    'Recordá que la carne tiene un tiempo de espera de 20 a 40 minutos según el punto de cocción elegido.',
                                confirmButtonColor:
                                    '#ff6600',
                                timer:
                                    5000
                            }
                        );
                    }
                    boton.innerText =
                        '¡Agregado! ✔';
                    boton.style.backgroundColor =
                        'var(--naranja-sterak)';
                    boton.style.color =
                        '#000';
                    // Limpiamos únicamente esta tarjeta.
                    contenedor
                        .querySelectorAll(
                            'input'
                        )
                        .forEach(
                            input => {
                                input.checked =
                                    false;
                            }
                        );
                    actualizarPrecioVisual(
                        contenedor
                    );
                    const wrapper =
                        contenedor.querySelector(
                            '.opciones-wrapper'
                        );
                    const btnToggle =
                        contenedor.querySelector(
                            '.btn-toggle-opciones'
                        );
                    if (
                        wrapper
                    ) {
                        wrapper.style.display =
                            'none';
                    }
                    if (
                        btnToggle
                    ) {
                        btnToggle.innerHTML =
                            'Personalizar '
                            +
                            '<span class="icono-toggle">▼</span>';
                        btnToggle
                            .classList
                            .remove(
                                'abierto'
                            );
                    }
                    setTimeout(
                        () => {
                            boton.innerText =
                                textoOriginal;
                            boton.style.backgroundColor =
                                '';
                            boton.style.color =
                                '';
                        },
                        1500
                    );
                    const badge =
                        document.getElementById(
                            'badge-contador'
                        );
                    if (
                        badge
                    ) {
                        badge.innerText =
                            data.total_items;
                    }
                    const carritoSidebar =
                        document.getElementById(
                            'carrito-sidebar'
                        );
                    if (
                        carritoSidebar
                        &&
                        carritoSidebar
                            .classList
                            .contains(
                                'abierto'
                            )
                    ) {
                        cargarDetalleCarrito();
                    }
                } else {
                    boton.innerText =
                        textoOriginal;
                    Swal.fire(
                        {
                            icon:
                                'error',
                            title:
                                'No se pudo agregar',
                            text:
                                data.mensaje
                                ||
                                'Intentá nuevamente.'
                        }
                    );
                }
            }
        )
        .catch(
            error => {
                console.error(
                    'Error agregando producto:',
                    error
                );
                boton.disabled =
                    false;
                boton.innerText =
                    textoOriginal;
                Swal.fire(
                    {
                        icon:
                            'error',
                        title:
                            'Error de conexión',
                        text:
                            'No se pudo agregar el producto al carrito.'
                    }
                );
            }
        );
}
// ==========================================================================
// # MÓDULO 5: DASHBOARD, PANEL DE CONTROL Y ADMINISTRACIÓN AJAX
// ==========================================================================

function abrirTab(tabId, btnElement) {
    document.querySelectorAll('.tab-content').forEach(el => el.style.display = 'none');
    document.querySelectorAll('.tab-btn, .panel-tab-btn').forEach(el => el.classList.remove('active', 'is-active'));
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
        let tabGuardada = localStorage.getItem('tabDashboardActiva') || 'inicio';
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
            confirmButtonText: 'Sí, cancelar pedido',
            background: 'var(--card-bg)',
            color: 'var(--text-color)'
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
                if(etiqueta) {
                    etiqueta.innerText = 'Cancelado';
                    etiqueta.style.background = 'var(--error, #dc3545)';
                    etiqueta.style.color = 'white';
                    etiqueta.className = "badge-estado badge-cancelado";
                }
                if(contenedorBotones) contenedorBotones.style.display = 'none';
            } else if (nuevoEstado === 'listo') {
                tr.style.borderLeft = '5px solid var(--verde-sanmartin, #28a745)';
                if(etiqueta) {
                    etiqueta.innerText = '¡Listo!';
                    etiqueta.style.background = 'var(--verde-sanmartin, #28a745)';
                    etiqueta.style.color = 'white';
                    etiqueta.className = "badge-estado badge-listo";
                }
            } else if (nuevoEstado === 'entregado') {
                tr.style.opacity = '0.5';
                tr.style.borderLeft = '5px solid var(--texto-mutado, #6c757d)';
                if(etiqueta) {
                    etiqueta.innerText = 'Entregado';
                    etiqueta.style.background = 'var(--texto-mutado, #6c757d)';
                    etiqueta.style.color = 'white';
                    etiqueta.className = "badge-estado badge-entregado";
                }
                if(contenedorBotones) contenedorBotones.style.display = 'none';
            } else if (nuevoEstado === 'demorado') {
                if(etiqueta) {
                    etiqueta.innerText = 'Demorado';
                    etiqueta.style.background = '#fd7e14';
                    etiqueta.style.color = 'white';
                }
                elemento.innerHTML = textoOriginal;
                elemento.style.pointerEvents = 'auto';
            } else {
                if(etiqueta) {
                    etiqueta.innerText = 'En Preparación';
                    etiqueta.style.background = 'var(--azul-sanmartin, #007bff)';
                    etiqueta.style.color = 'white';
                    etiqueta.className = "badge-estado badge-preparacion";
                }
                elemento.innerHTML = textoOriginal;
                elemento.style.pointerEvents = 'auto';
            }
        }
    }).catch(error => {
        elemento.innerHTML = textoOriginal;
        elemento.style.pointerEvents = 'auto';
        Swal.fire({ icon: 'error', title: 'Oops...', text: 'Hubo un error de conexión.', background: 'var(--card-bg)', color: 'var(--text-color)' });
    });
}
function editarPrecioAjax(event, form) {
    event.preventDefault();

    const boton = form.querySelector('button');
    const input = form.querySelector('input[name="precio"]');
    const textoOriginal = boton ? boton.innerText : 'OK';

    if (boton) {
        boton.disabled = true;
        boton.innerText = '...';
    }

    fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: {
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('No se pudo actualizar el precio.');
        }
        return response.json().catch(() => ({ status: 'ok' }));
    })
    .then(data => {
        if (data.status && data.status !== 'ok') {
            throw new Error(data.mensaje || 'No se pudo actualizar el precio.');
        }

        if (boton) {
            boton.innerText = '✓';
            boton.style.background = 'var(--verde-sanmartin)';
            boton.style.color = '#fff';
        }

        if (input) {
            input.blur();
        }

        setTimeout(() => {
            if (boton) {
                boton.innerText = textoOriginal;
                boton.style.background = '';
                boton.style.color = '';
                boton.disabled = false;
            }
        }, 900);
    })
    .catch(error => {
        if (boton) {
            boton.innerText = textoOriginal;
            boton.disabled = false;
        }

        Swal.fire({
            icon: 'error',
            title: 'No se pudo cambiar el precio',
            text: error.message,
            background: 'var(--card-bg)',
            color: 'var(--text-color)'
        });
    });
}

function cambiarDisponibilidadAjax(event, el) {
    event.preventDefault();
    fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(res => res.json())
    .then(data => {
        const fila = el.closest('.fila-producto-menu') || el.closest('tr');
        if (fila) {
            fila.classList.toggle('is-pausado', !data.disponible);
            fila.style.opacity = '';
            const estado = fila.querySelector('.menu-admin-estado');
            if (estado) {
                estado.classList.toggle('is-activo', data.disponible);
                estado.classList.toggle('is-pausado', !data.disponible);
                estado.textContent = data.disponible ? '● ACTIVO' : '● PAUSADO';
            }
        }
        el.innerText = data.disponible ? '⏸ Pausar' : '▶ Activar';
        if (el.classList.contains('menu-admin-btn')) {
            el.classList.toggle('is-pausar', data.disponible);
            el.classList.toggle('is-activar', !data.disponible);
        } else {
            el.className = data.disponible ? 'btn-panel btn-gris' : 'btn-panel btn-verde';
        }
    });
}
function eliminarProductoAjax(event, el) {
    event.preventDefault();
    Swal.fire({
        title: '¿Borrar producto?',
        text: 'Desaparecerá del menú permanentemente.',
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#dc3545',
        cancelButtonColor: '#6c757d',
        confirmButtonText: 'Borrar',
        cancelButtonText: 'Cancelar',
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    }).then((result) => {
        if (!result.isConfirmed) return;
        fetch(el.href, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
        .then(() => {
            const fila = el.closest('.fila-producto-menu') || el.closest('tr');
            if (!fila) return;
            fila.style.transition = '0.3s';
            fila.style.opacity = '0';
            setTimeout(() => {
                const categoria = fila.closest('.categoria-menu');
                fila.remove();
                if (categoria && !categoria.querySelector('.fila-producto-menu')) {
                    categoria.remove();
                }
                if (typeof aplicarFiltrosMenuAdmin === 'function') {
                    aplicarFiltrosMenuAdmin();
                }
            }, 300);
        });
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
function actualizarPuestosAjax(event, form) {
    event.preventDefault();
    fetch(form.action, { method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'XMLHttpRequest'} })
    .then(() => {
        form.style.backgroundColor = "rgba(40, 167, 69, 0.1)";
        setTimeout(() => form.style.backgroundColor = "transparent", 800);
    })
    .catch(error => Swal.fire({ icon: 'error', title: 'Oops...', text: 'Hubo un error al guardar.', background: 'var(--card-bg)', color: 'var(--text-color)' }));
}
let deferredPrompt;
let clicsIOS = parseInt(localStorage.getItem('clicsIOS')) || 0;
window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    document.getElementById('btn-instalar-nav').style.display = 'block';
});
document.getElementById('btn-instalar-nav').addEventListener('click', async () => {
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
    if (deferredPrompt) {
        deferredPrompt.prompt();
        deferredPrompt = null;
        document.getElementById('btn-instalar-nav').style.display = 'none';
    } else if (isIOS) {
        clicsIOS++;
        localStorage.setItem('clicsIOS', clicsIOS);
        if (clicsIOS >= 1) { alert("Para tener el Buffet en tu inicio: Tocá el botón 'Compartir' (el cuadrado con la flecha) y elegí 'Agregar al inicio'."); }
    }
});
window.addEventListener('appinstalled', () => { document.getElementById('btn-instalar-nav').style.display = 'none'; });
// ==========================================================================
// # SELECTOR DE CATEGORÍAS BUSCABLE
// ========================================================================== 

function sincronizarSelectorCategoria(select) {
    if (!select || !select._categoriaPicker) return;

    const opcion = select.options[select.selectedIndex];
    const texto = opcion && opcion.value
        ? opcion.textContent.trim()
        : 'Elegí una categoría';

    select._categoriaPicker.label.textContent = texto;

    select._categoriaPicker.items.forEach(item => {
        item.classList.toggle(
            'is-selected',
            String(item.dataset.value) === String(select.value)
        );
    });
}

function inicializarSelectorCategoria(select) {
    if (!select || select.dataset.categoriaPickerInicializado === '1') return;

    select.dataset.categoriaPickerInicializado = '1';
    select.classList.add('categoria-select-native');

    const picker = document.createElement('div');
    picker.className = 'categoria-picker';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'categoria-picker__trigger';
    trigger.innerHTML = '<span>Elegí una categoría</span><b>⌄</b>';

    const panel = document.createElement('div');
    panel.className = 'categoria-picker__panel';
    panel.hidden = true;

    const search = document.createElement('input');
    search.type = 'search';
    search.className = 'categoria-picker__search';
    search.placeholder = 'Buscar categoría...';
    search.autocomplete = 'off';

    const list = document.createElement('div');
    list.className = 'categoria-picker__list';

    const items = [];

    Array.from(select.options).forEach(opcion => {
        if (!opcion.value) return;

        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'categoria-picker__item';
        item.dataset.value = opcion.value;
        item.dataset.busqueda = normalizarTextoMenuAdmin(opcion.textContent);
        item.textContent = opcion.textContent.trim();

        item.addEventListener('click', function() {
            select.value = item.dataset.value;
            select.dispatchEvent(new Event('change', {bubbles: true}));
            panel.hidden = true;
            picker.classList.remove('is-open');
        });

        items.push(item);
        list.appendChild(item);
    });

    search.addEventListener('input', function() {
        const texto = normalizarTextoMenuAdmin(search.value);
        items.forEach(item => {
            item.hidden = Boolean(texto) && !item.dataset.busqueda.includes(texto);
        });
    });

    trigger.addEventListener('click', function(event) {
        event.preventDefault();
        event.stopPropagation();

        const abrir = panel.hidden;

        document.querySelectorAll('.categoria-picker.is-open').forEach(otro => {
            if (otro !== picker) {
                otro.classList.remove('is-open');
                const otroPanel = otro.querySelector('.categoria-picker__panel');
                if (otroPanel) otroPanel.hidden = true;
            }
        });

        panel.hidden = !abrir;
        picker.classList.toggle('is-open', abrir);

        if (abrir) {
            search.value = '';
            items.forEach(item => item.hidden = false);
            window.setTimeout(() => search.focus(), 30);
        }
    });

    picker.addEventListener('click', event => event.stopPropagation());

    panel.appendChild(search);
    panel.appendChild(list);
    picker.appendChild(trigger);
    picker.appendChild(panel);
    select.insertAdjacentElement('afterend', picker);

    select._categoriaPicker = {
        picker: picker,
        panel: panel,
        label: trigger.querySelector('span'),
        search: search,
        items: items
    };

    select.addEventListener('change', function() {
        sincronizarSelectorCategoria(select);
    });

    sincronizarSelectorCategoria(select);
}

function cerrarSelectoresCategoria() {
    document.querySelectorAll('.categoria-picker.is-open').forEach(picker => {
        picker.classList.remove('is-open');
        const panel = picker.querySelector('.categoria-picker__panel');
        if (panel) panel.hidden = true;
    });
}

document.addEventListener('click', cerrarSelectoresCategoria);

// ==========================================================================
// # MÓDULO 5B: GESTOR VISUAL DEL MENÚ EN EL DASHBOARD
// ==========================================================================
let filtroPuestoMenuAdmin = 'todos';

function normalizarTextoMenuAdmin(valor) {
    return String(valor || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .trim();
}

function filtrarMenu(puestoId, btnActivo) {
    filtroPuestoMenuAdmin = String(puestoId || 'todos');
    document.querySelectorAll('.menu-admin-filtro').forEach(btn => {
        btn.classList.remove('is-active');
    });
    if (btnActivo) {
        btnActivo.classList.add('is-active');
    }
    aplicarFiltrosMenuAdmin();
}

function aplicarFiltrosMenuAdmin() {
    const buscador = document.getElementById('buscador-menu-admin');
    const texto = normalizarTextoMenuAdmin(buscador ? buscador.value : '');
    let totalVisibles = 0;

    document.querySelectorAll('.categoria-menu').forEach(categoria => {
        let visiblesCategoria = 0;
        categoria.querySelectorAll('.fila-producto-menu').forEach(fila => {
            const puestos = String(fila.dataset.puestos || '')
                .split(',')
                .map(valor => valor.trim())
                .filter(Boolean);
            const busqueda = normalizarTextoMenuAdmin(fila.dataset.busqueda || fila.innerText);
            const coincidePuesto = filtroPuestoMenuAdmin === 'todos' || puestos.includes(filtroPuestoMenuAdmin);
            const coincideTexto = !texto || busqueda.includes(texto);
            const visible = coincidePuesto && coincideTexto;
            fila.hidden = !visible;
            if (visible) {
                visiblesCategoria++;
                totalVisibles++;
            }
        });
        categoria.hidden = visiblesCategoria === 0;
    });

    const sinResultados = document.getElementById('menu-admin-sin-resultados');
    if (sinResultados) {
        sinResultados.hidden = totalVisibles !== 0;
    }
}

function actualizarAvisoCategoriaSalon() {
    const select = document.getElementById('editor-categoria');
    const aviso = document.getElementById('editor-aviso-salon');
    if (!select || !aviso) return;
    const opcion = select.options[select.selectedIndex];
    const esSalon = opcion && normalizarTextoMenuAdmin(opcion.textContent) === 'salon';
    aviso.hidden = !esSalon;
}

function actualizarPreviewEditorProducto(url) {
    const preview = document.getElementById('editor-imagen-preview');
    if (!preview) return;
    preview.innerHTML = '';
    if (!url) {
        const texto = document.createElement('span');
        texto.textContent = 'Sin imagen';
        preview.appendChild(texto);
        return;
    }
    const imagen = document.createElement('img');
    imagen.src = url;
    imagen.alt = 'Imagen actual del producto';
    preview.appendChild(imagen);
}

function abrirEditorProducto(boton) {
    const modal = document.getElementById('modal-editor-producto');
    const form = document.getElementById('form-editor-producto');
    if (!modal || !form || !boton) return;

    form.action = boton.dataset.url || '';
    document.getElementById('editor-nombre').value = boton.dataset.nombre || '';
    document.getElementById('editor-codigo').value = boton.dataset.codigo || '';
    const editorCategoria = document.getElementById('editor-categoria');
    editorCategoria.value = boton.dataset.categoria || '';
    editorCategoria.dispatchEvent(new Event('change', {bubbles: true}));
    document.getElementById('editor-precio').value = boton.dataset.precio || '';
    document.getElementById('editor-orden').value = boton.dataset.orden || '0';
    document.getElementById('editor-descripcion').value = boton.dataset.descripcion || '';
    document.getElementById('editor-disponible').checked = boton.dataset.disponible === '1';
    document.getElementById('editor-promo').checked = boton.dataset.promo === '1';
    document.getElementById('editor-variantes').value = boton.dataset.variantes || '';
    document.getElementById('editor-guarniciones').value = boton.dataset.guarniciones || '';
    document.getElementById('editor-coccion').value = boton.dataset.coccion || '';
    document.getElementById('editor-rellenos').value = boton.dataset.rellenos || '';
    document.getElementById('editor-salsas').value = boton.dataset.salsas || '';
    document.getElementById('editor-adicionales').value = boton.dataset.adicionales || '';
    document.getElementById('editor-hielo').value = boton.dataset.hielo || '';

    const puntosSeleccionados = String(boton.dataset.puestos || '')
        .split(',')
        .map(valor => valor.trim())
        .filter(Boolean);

    document.querySelectorAll('#editor-puntos-venta input[name="puntos_venta"]').forEach(input => {
        input.checked = puntosSeleccionados.includes(String(input.value));
    });

    const inputImagen = document.getElementById('editor-imagen');
    if (inputImagen) inputImagen.value = '';
    actualizarPreviewEditorProducto(boton.dataset.imagen || '');
    actualizarAvisoCategoriaSalon();

    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.classList.add('menu-editor-abierto');

    window.setTimeout(() => {
        const nombre = document.getElementById('editor-nombre');
        if (nombre) {
            nombre.focus();
            nombre.select();
        }
    }, 60);
}

function cerrarEditorProducto() {
    const modal = document.getElementById('modal-editor-producto');
    if (!modal) return;
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('menu-editor-abierto');
}

function guardarEditorProducto(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const boton = document.getElementById('btn-guardar-editor-producto');
    const puntosMarcados = form.querySelectorAll('input[name="puntos_venta"]:checked');

    if (!puntosMarcados.length) {
        Swal.fire({
            icon: 'warning',
            title: 'Elegí un mostrador',
            text: 'El producto tiene que estar asignado al menos a un punto de venta.',
            background: 'var(--card-bg)',
            color: 'var(--text-color)',
            confirmButtonColor: 'var(--dorado-sanmartin)'
        });
        return;
    }

    const textoOriginal = boton ? boton.innerHTML : '';
    if (boton) {
        boton.disabled = true;
        boton.innerHTML = '⏳ Guardando...';
    }

    fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: {'X-Requested-With': 'XMLHttpRequest'}
    })
    .then(async response => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok || data.status !== 'ok') {
            throw new Error(data.mensaje || 'No se pudo guardar el producto.');
        }
        return data;
    })
    .then(() => {
        localStorage.setItem('tabDashboardActiva', 'menu');
        cerrarEditorProducto();
        return Swal.fire({
            icon: 'success',
            title: 'Producto actualizado',
            text: 'Los cambios quedaron guardados.',
            timer: 900,
            showConfirmButton: false,
            background: 'var(--card-bg)',
            color: 'var(--text-color)'
        });
    })
    .then(() => {
        window.location.reload();
    })
    .catch(error => {
        Swal.fire({
            icon: 'error',
            title: 'No se pudo guardar',
            text: error.message || 'Revisá los datos e intentá nuevamente.',
            background: 'var(--card-bg)',
            color: 'var(--text-color)',
            confirmButtonColor: 'var(--dorado-sanmartin)'
        });
    })
    .finally(() => {
        if (boton) {
            boton.disabled = false;
            boton.innerHTML = textoOriginal;
        }
    });
}

document.addEventListener('DOMContentLoaded', function() {
    const buscador = document.getElementById('buscador-menu-admin');
    if (buscador) {
        buscador.addEventListener('input', aplicarFiltrosMenuAdmin);
    }

    const categoria = document.getElementById('editor-categoria');
    if (categoria) {
        categoria.addEventListener('change', actualizarAvisoCategoriaSalon);
    }

    const imagen = document.getElementById('editor-imagen');
    if (imagen) {
        imagen.addEventListener('change', function() {
            const archivo = imagen.files && imagen.files[0];
            if (!archivo) return;
            const lector = new FileReader();
            lector.onload = function() {
                actualizarPreviewEditorProducto(lector.result);
            };
            lector.readAsDataURL(archivo);
        });
    }

    const formEditor = document.getElementById('form-editor-producto');
    if (formEditor) {
        formEditor.addEventListener('submit', guardarEditorProducto);
    }

    document.addEventListener('keydown', function(event) {
        if (event.key === 'Escape') {
            const modal = document.getElementById('modal-editor-producto');
            if (modal && modal.classList.contains('is-open')) {
                cerrarEditorProducto();
            }
        }
    });

    document.querySelectorAll('#id_categoria, #editor-categoria, select[data-categoria-select]').forEach(
        inicializarSelectorCategoria
    );

    aplicarFiltrosMenuAdmin();
});


// ==========================================================================
// # MÓDULO 6: CONTROL DE MODO OSCURO / CLARO
// ==========================================================================

document.addEventListener('DOMContentLoaded', () => {
    const themeToggle = document.getElementById('theme-toggle');
    const currentTheme = localStorage.getItem('theme') || 'dark';
    document.body.setAttribute('data-theme', currentTheme);
    if(themeToggle) {
        themeToggle.checked = (currentTheme === 'dark');
        themeToggle.addEventListener('change', () => {
            const newTheme = themeToggle.checked ? 'dark' : 'light';
            document.body.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
        });
    }
});
// ==========================================================================
// # MÓDULO 7: CIERRE DE CAJA Y ESTADÍSTICAS POR MOSTRADOR
// ==========================================================================

function abrirCierreCaja() {
    fetch('/api/resumen-ventas/')
        .then(res => res.json())
        .then(data => {
            if(data.status === 'ok') {
                document.getElementById('gran-total-cierre').innerText = '$' + data.gran_total.toLocaleString('es-AR', {minimumFractionDigits: 2});
                let htmlMostradores = '';
                if(data.mostradores.length === 0) {
                    htmlMostradores = '<p style="text-align:center; color: var(--texto-mutado);">No hay ventas registradas en este turno.</p>';
                } else {
                    data.mostradores.forEach(m => {
                        let htmlProductos = '';
                        if(m.productos.length > 0) {
                            m.productos.forEach(p => {
                                htmlProductos += `
                                <div style="display: flex; justify-content: space-between; font-size: 0.9rem; margin-bottom: 5px; border-bottom: 1px dashed var(--borde); padding-bottom: 4px; color: var(--text-color);">
                                    <span>${p.nombre}</span> <strong>x${p.cantidad}</strong>
                                </div>`;
                            });
                        } else { htmlProductos = '<span style="color: var(--texto-mutado); font-size: 0.85rem;">Sin productos vendidos.</span>'; }
                        htmlMostradores += `
                        <details class="panel-accordion" style="margin-bottom: 12px; border: 1px solid var(--borde); background: var(--bg-color); border-radius: 8px;">
                            <summary style="padding: 12px 15px; font-size: 1.05rem; border-left: 4px solid var(--dorado-sanmartin); background: transparent; cursor: pointer;">
                                <div style="display: flex; justify-content: space-between; width: 100%; align-items: center; padding-right: 10px;">
                                    <span style="font-weight: 800;">🏪 ${m.nombre}</span>
                                    <strong style="color: var(--verde-sanmartin);">$${m.total_ventas.toLocaleString('es-AR')}</strong>
                                </div>
                            </summary>
                            <div style="padding: 15px; border-top: 1px solid var(--borde);">
                                <div style="display: flex; gap: 10px; margin-bottom: 20px;">
                                    <div style="flex: 1; text-align: center; background: var(--card-bg); padding: 10px; border-radius: 8px; border: 1px solid var(--borde);">
                                        <small style="color: var(--texto-mutado); display: block; font-size: 0.75rem; text-transform: uppercase;">Pedidos</small>
                                        <strong style="color: var(--text-color); font-size: 1.3rem;">${m.cantidad_pedidos}</strong>
                                    </div>
                                    <div style="flex: 1.5; background: var(--card-bg); padding: 10px; border-radius: 8px; border: 1px solid var(--borde); font-size: 0.85rem;">
                                        <div style="display: flex; justify-content: space-between; color: var(--text-color);"><span>💵 Efectivo:</span> <strong>$${m.efectivo.toLocaleString('es-AR')}</strong></div>
                                        <div style="display: flex; justify-content: space-between; color: var(--text-color);"><span>📱 MP:</span> <strong>$${m.mercadopago.toLocaleString('es-AR')}</strong></div>
                                        <div style="display: flex; justify-content: space-between; color: var(--text-color);"><span>💳 Débito:</span> <strong>$${m.debito.toLocaleString('es-AR')}</strong></div>
                                    </div>
                                </div>
                                <h4 style="margin-top: 0; margin-bottom: 10px; font-size: 0.95rem; color: var(--text-color); border-bottom: 1px solid var(--borde); padding-bottom: 5px;">🍔 Desglose de Productos</h4>
                                ${htmlProductos}
                            </div>
                        </details>
                        `;
                    });
                }
                document.getElementById('contenedor-mostradores').innerHTML = htmlMostradores;
                document.getElementById('modalCierre').classList.add('activo');
            }
        }).catch(error => console.error("Error al obtener cierre:", error));
}
function cerrarCierreCaja() { document.getElementById('modalCierre').classList.remove('activo'); }
function confirmarCierreYLimpiar() {
    Swal.fire({
        title: '¿Seguro que querés cerrar el turno?',
        text: "Esto va a borrar todos los pedidos del panel para arrancar de cero mañana.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: 'var(--error)',
        cancelButtonColor: 'var(--texto-mutado)',
        confirmButtonText: 'Sí, Cerrar Turno',
        cancelButtonText: 'Cancelar',
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    }).then((result) => { if (result.isConfirmed) { window.location.href = "/dashboard/eliminar-todo/"; } });
}
// ==========================================================================
// # MÓDULO 8: LÓGICA DE MESAS (AGRUPACIÓN MÁGICA Y SEGURA)
// ==========================================================================


function renderizarMesas() {
    const grid = document.getElementById('grid-mesas');
    if (!grid) return;

    let mesas = {};

    function parseMonto(valor) {
        let texto = String(valor || '0')
            .replace(/\$/g, '')
            .replace(/\s/g, '')
            .trim();

        if (texto.includes(',') && texto.includes('.')) {
            texto = texto.replace(/\./g, '').replace(',', '.');
        } else if (texto.includes(',')) {
            texto = texto.replace(',', '.');
        }

        const numero = parseFloat(texto);
        return Number.isFinite(numero) ? numero : 0;
    }

    document.querySelectorAll('.fila-pedido').forEach(function (fila) {
        const estado = String(
            fila.dataset.estado ||
            (fila.querySelector('.badge-estado') ? fila.querySelector('.badge-estado').innerText : '')
        ).toLowerCase();

        if (
            estado.includes('cancelado') ||
            estado.includes('entregado')
        ) {
            return;
        }

        const pago = String(
            fila.dataset.pago ||
            (fila.querySelector('td:first-child') ? fila.querySelector('td:first-child').innerText : '')
        ).toLowerCase();

        if (!pago.includes('efectivo')) {
            return;
        }

        let numMesa = String(fila.dataset.mesa || '').trim();

        if (!numMesa) {
            const detalle = fila.querySelector('.order-details-box');
            const textoDetalle = detalle ? detalle.textContent : fila.textContent;
            const matchMesa = textoDetalle.match(/\(Mesa\s+([^)]+)\)/i) || textoDetalle.match(/Mesa\s+([0-9A-Za-z_-]+)/i);
            if (matchMesa) {
                numMesa = String(matchMesa[1] || '').trim();
            }
        }

        if (!numMesa) {
            return;
        }

        const total = parseMonto(
            fila.dataset.total ||
            (fila.querySelector('td:nth-child(3)') ? fila.querySelector('td:nth-child(3)').innerText : '0')
        );

        const idPedido = (fila.id || '').replace('pedido-', '');

        if (!mesas[numMesa]) {
            mesas[numMesa] = {
                total: 0,
                pedidos: []
            };
        }

        mesas[numMesa].total += total;

        if (idPedido) {
            mesas[numMesa].pedidos.push(idPedido);
        }
    });

    grid.innerHTML = '';

    const numerosMesa = Object.keys(mesas).sort(function (a, b) {
        const na = parseInt(a, 10);
        const nb = parseInt(b, 10);

        if (Number.isFinite(na) && Number.isFinite(nb)) {
            return na - nb;
        }

        return String(a).localeCompare(String(b), 'es');
    });

    if (numerosMesa.length === 0) {
        grid.innerHTML = '<div class="mesa-empty">No hay mesas activas con pagos en efectivo por el momento.</div>';
        return;
    }

    numerosMesa.forEach(function (mesa) {
        const data = mesas[mesa];
        const cuentaSalon = obtenerCuentaSalonGuardada(mesa);
        const mozoMesa = cuentaSalon && cuentaSalon.mozo_nombre
            ? cuentaSalon.mozo_nombre
            : 'Sin asignar';

        grid.innerHTML += `
            <div class="mesa-card">
                <div class="mesa-header">
                    <h3 class="mesa-titulo">🍽️ Mesa ${mesa}</h3>
                    <span class="mesa-badge">${data.pedidos.length} Pedido/s</span>
                </div>
                <div class="mesa-mozo">🧑‍🍳 ${mozoMesa}</div>
                <div class="mesa-total">$${data.total.toLocaleString('es-AR', {minimumFractionDigits: 2})}</div>
                <div class="mesa-acciones">
                    <button onclick="dividirCuenta('${mesa}', ${data.total})" class="btn-panel btn-amarillo" style="flex: 1; padding: 12px; font-size: 1rem; border-radius: 8px;">➗ Dividir</button>
                    <button onclick="cobrarMesa('${mesa}', '${data.pedidos.join(',')}')" class="btn-panel btn-verde" style="flex: 1; padding: 12px; font-size: 1rem; border-radius: 8px;">💵 Cobrar</button>
                </div>
            </div>
        `;
    });
}

function dividirCuenta(mesa, total) {
    Swal.fire({
        title: `Mesa ${mesa} - Dividir Cuenta`,
        text: `El total de la mesa es $${total.toLocaleString('es-AR')}`,
        input: 'number',
        inputAttributes: { min: 2, max: 20, step: 1 },
        inputLabel: '¿Entre cuántas personas dividimos?',
        inputValue: 2,
        showCancelButton: true,
        confirmButtonColor: 'var(--azul-sanmartin)',
        confirmButtonText: 'Calcular',
        cancelButtonText: 'Cancelar',
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    }).then((result) => {
        if (result.isConfirmed && result.value) {
            const personas = parseInt(result.value);
            const porCabeza = (total / personas).toFixed(2);
            Swal.fire({ icon: 'info', title: `Tienen que poner $${parseFloat(porCabeza).toLocaleString('es-AR')} c/u`, text: `(Dividido en ${personas} personas)`, confirmButtonColor: 'var(--verde-sanmartin)', background: 'var(--card-bg)', color: 'var(--text-color)' });
        }
    });
}
function cobrarMesa(mesa, pedidosStr) {
    Swal.fire({
        title: `¿Cobrar Mesa ${mesa}?`,
        text: "Se marcarán como Entregados y Cobrados todos los pedidos acumulados de esta mesa.",
        icon: 'question',
        showCancelButton: true,
        confirmButtonColor: 'var(--verde-sanmartin)',
        cancelButtonColor: 'var(--texto-mutado)',
        confirmButtonText: 'Sí, cobrar la mesa',
        cancelButtonText: 'Cancelar',
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    }).then((result) => {
        if (result.isConfirmed) {
            Swal.fire({title: 'Cobrando mesa...', showConfirmButton: false, background: 'var(--card-bg)', color: 'var(--text-color)'});
            const pedidos = pedidosStr.split(',');
            let fetchPromises = pedidos.map(id => {
                const fila = document.getElementById(`pedido-${id}`);
                if (!fila) return Promise.resolve();
                const aTag = fila.querySelector('td:last-child a');
                if (!aTag) {
                    fila.style.opacity = '0.5';
                    fila.style.display = 'none';
                    return Promise.resolve();
                }
                let baseHref = aTag.getAttribute('href');
                let parts = baseHref.split('/');
                parts[parts.length - 2] = 'entregado';
                const finalUrl = parts.join('/');
                return fetch(finalUrl, { headers: {'X-Requested-With': 'XMLHttpRequest'} })
                    .then(res => res.json())
                    .then(data => {
                        if(data.status === 'ok') {
                            fila.style.opacity = '0.5';
                            fila.style.display = 'none';
                            const badge = fila.querySelector('.badge-estado');
                            if(badge) { badge.innerText = "Entregado"; }
                        }
                    });
            });
            Promise.all(fetchPromises).then(() => {
                Swal.fire({ icon: 'success', title: '¡Mesa Cobrada!', text: `La mesa ${mesa} ya fue liquidada.`, confirmButtonColor: 'var(--verde-sanmartin)', background: 'var(--card-bg)', color: 'var(--text-color)' });
                renderizarMesas();
            });
        }
    });
}

// ==========================================================================
// # MÓDULO 8B: OPINIONES Y SUGERENCIAS DE CLIENTES
// ==========================================================================

function abrirModalOpinion() {
    const modal = document.getElementById('modal-opinion');
    if (!modal) return;
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
}

function cerrarModalOpinion() {
    const modal = document.getElementById('modal-opinion');
    if (!modal) return;
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
}

function obtenerCsrfDashboard() {
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : '';
}

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('form-opinion');
    if (!form) return;

    form.addEventListener('submit', function(event) {
        event.preventDefault();

        const boton = document.getElementById('btn-enviar-opinion');
        const textoOriginal = boton ? boton.innerHTML : '';
        if (boton) {
            boton.disabled = true;
            boton.innerHTML = 'Enviando...';
        }

        fetch(form.action || '/opinion/enviar/', {
            method: 'POST',
            body: new FormData(form),
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        })
        .then(async function(response) {
            const data = await response.json().catch(function() { return {}; });
            if (!response.ok || data.status !== 'ok') {
                throw new Error(data.mensaje || 'No se pudo enviar el comentario.');
            }
            return data;
        })
        .then(function() {
            form.reset();
            cerrarModalOpinion();
            Swal.fire({
                icon: 'success',
                title: '¡Gracias por contarnos!',
                text: 'Tu comentario fue enviado de forma privada.',
                confirmButtonColor: 'var(--verde-sanmartin)',
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            });
        })
        .catch(function(error) {
            Swal.fire({
                icon: 'error',
                title: 'No se pudo enviar',
                text: error.message,
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            });
        })
        .finally(function() {
            if (boton) {
                boton.disabled = false;
                boton.innerHTML = textoOriginal;
            }
        });
    });
});

function marcarOpinionLeida(opinionId, url) {
    fetch(url, {
        method: 'POST',
        headers: {
            'X-CSRFToken': obtenerCsrfDashboard(),
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
    .then(function(response) { return response.json(); })
    .then(function(data) {
        if (data.status !== 'ok') return;
        const tarjeta = document.getElementById('opinion-' + opinionId);
        if (!tarjeta) return;
        tarjeta.classList.remove('is-nueva');
        const badge = tarjeta.querySelector('.opinion-nueva-badge');
        if (badge) badge.remove();
        const boton = tarjeta.querySelector('.opinion-btn--leida');
        if (boton) boton.remove();
    });
}

function eliminarOpinion(opinionId, url) {
    Swal.fire({
        title: '¿Eliminar comentario?',
        text: 'No se puede recuperar después.',
        icon: 'warning',
        showCancelButton: true,
        confirmButtonText: 'Eliminar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: 'var(--error)',
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    }).then(function(resultado) {
        if (!resultado.isConfirmed) return;

        fetch(url, {
            method: 'POST',
            headers: {
                'X-CSRFToken': obtenerCsrfDashboard(),
                'X-Requested-With': 'XMLHttpRequest'
            }
        })
        .then(function(response) { return response.json(); })
        .then(function(data) {
            if (data.status !== 'ok') return;
            const tarjeta = document.getElementById('opinion-' + opinionId);
            if (tarjeta) {
                tarjeta.style.opacity = '0';
                window.setTimeout(function() { tarjeta.remove(); }, 250);
            }
        });
    });
}

// ==========================================================================
// # MÓDULO 9: POS DE SALÓN - TECLADO + COMANDA FLOTANTE + PAGO PARCIAL
// ==========================================================================

(function () {
    'use strict';
    var root = document.getElementById('salon-pos');
    if (!root) {
        return;
    }
    // ======================================================================
    // # PRODUCTOS
    // ======================================================================
    var productosData = document.getElementById('salon-productos-data');
    var productos = [];
    try {
        productos = JSON.parse(
            productosData
                ? productosData.textContent
                : '[]'
        );
    } catch (error) {
        console.error(
            'No se pudieron leer los productos del salón:',
            error
        );
        productos = [];
    }
    productos = productos.map(function (producto) {
        return {
            id: Number(
                producto.id
                ||
                0
            ),
            codigo: String(
                producto.codigo
                ||
                producto.codigo_rapido
                ||
                producto.id
                ||
                ''
            ),
            nombre: String(
                producto.nombre
                ||
                'Producto'
            ),
            precio: Number(
                producto.precio
                ||
                0
            )
        };
    });
    var mozosData =
        document.getElementById(
            'salon-mozos-data'
        );
    var mozos =
        [];
    try {
        mozos =
            JSON.parse(
                mozosData
                    ? mozosData.textContent
                    : '[]'
            );
    } catch (error) {
        console.error(
            'No se pudieron leer los mozos del salón:',
            error
        );
        mozos =
            [];
    }
    mozos =
        mozos.map(
            function (mozo) {
                return {
                    id:
                        Number(
                            mozo.id
                            ||
                            0
                        ),
                    nombre:
                        String(
                            mozo.nombre
                            ||
                            ''
                        )
                };
            }
        )

        .filter(
            function (mozo) {
                return (
                    mozo.id
                    &&
                    mozo.nombre
                );
            }
        );

    var pedidosWebData =
        document.getElementById(
            'salon-pedidos-web-data'
        );
    var pedidosWebSalon =
        [];
    try {
        pedidosWebSalon =
            JSON.parse(
                pedidosWebData
                    ? pedidosWebData.textContent
                    : '[]'
            );
    } catch (error) {
        console.warn(
            'No se pudieron leer los pedidos web de salón:',
            error
        );
        pedidosWebSalon =
            [];
    }


    // ======================================================================
    // # ESTADO / STORAGE
    // ======================================================================
    var storageKey =
        'sistemasm_salon_cuentas_v2';
    var storageAnteriores = [
        'sistemasm_salon_cuentas_v1',
        'sistemasm_salon_cuentas_v0',
        'sterakfood_salon_cuentas_v5',
        'sterakfood_salon_cuentas_v4',
        'sterakfood_salon_cuentas_v3',
        'sterakfood_salon_cuentas_v2',
        'sterakfood_salon_cuentas_v1',
        'shortyfood_pos_salon_v2'
    ];
    var mesaActualKey =
        'sistemasm_salon_mesa_actual_v2';
    var cuentas =
        cargarCuentas();
    var mesaActual =
        cargarUltimaMesa();
    var sugerencias =
        [];
    var sugerenciaActiva =
        -1;
    var enviando =
        false;
    var modoParcial =
        false;
    var filaTeclado =
        0;
    // ======================================================================
    // # DOM
    // ======================================================================
    var botonesMesa =
        Array.prototype.slice.call(
            document.querySelectorAll(
                '.salon-pos__mesa'
            )
        );
    var inputMesaRapida =
        document.getElementById(
            'input-mesa-rapida'
        );
    var tituloMesa =
        document.getElementById(
            'titulo-mesa'
        );
    var estadoMesa =
        document.getElementById(
            'estado-mesa'
        );
    var selectorMozoMesa =
        document.getElementById(
            'selector-mozo-mesa'
        );
    var mensajeSeleccionar =
        document.getElementById(
            'mensaje-seleccionar-mesa'
        );
    var areaComanda =
        document.getElementById(
            'area-comanda'
        );
    var inputCant =
        document.getElementById(
            'input-cant'
        );
    var buscador =
        document.getElementById(
            'buscador'
        );
    var listaSugerencias =
        document.getElementById(
            'lista-sugerencias'
        );
    var listaComanda =
        document.getElementById(
            'lista-comanda'
        );
    var listaVacia =
        document.getElementById(
            'salon-lista-vacia'
        );
    var totalCuenta =
        document.getElementById(
            'total-cuenta'
        );
    var cantidadLineas =
        document.getElementById(
            'cantidad-lineas'
        );
    var resumenAccion =
        document.getElementById(
            'resumen-accion'
        );
    var totalSeleccionado =
        document.getElementById(
            'total-seleccionado'
        );
    var btnParcial =
        document.getElementById(
            'btn-pago-parcial'
        );
    var btnAccion =
        document.getElementById(
            'btn-accion-principal'
        );
    var btnTicket =
        document.getElementById(
            'btn-imprimir-mesa'
        );
    var modalComanda =
        document.getElementById(
            'salon-comanda-modal'
        );
    var modalOverlay =
        document.getElementById(
            'salon-modal-overlay'
        );
    var btnCerrarComanda =
        document.getElementById(
            'btn-cerrar-comanda'
        );
    var btnCerrarComandaInferior =
        document.getElementById(
            'btn-cerrar-comanda-inferior'
        );
    // ======================================================================
    // # STORAGE
    // ======================================================================
    function cargarCuentas() {
        var claves =
            [
                storageKey
            ]
            .concat(
                storageAnteriores
            );
        for (
            var i = 0;
            i < claves.length;
            i++
        ) {
            try {
                var guardado =
                    localStorage.getItem(
                        claves[i]
                    );
                if (!guardado) {
                    continue;
                }
                var datos =
                    JSON.parse(
                        guardado
                    );
                if (
                    datos
                    &&
                    typeof datos
                    ===
                    'object'
                ) {
                    if (
                        claves[i]
                        !==
                        storageKey
                    ) {
                        localStorage.setItem(
                            storageKey,
                            JSON.stringify(
                                datos
                            )
                        );
                    }
                    return datos;
                }
            } catch (error) {
                console.warn(
                    'No se pudo recuperar el salón:',
                    error
                );
            }
        }
        return {};
    }
    function cargarUltimaMesa() {
        var claves = [
            mesaActualKey,
            'sistemasm_salon_mesa_actual_v1'
        ];
        for (
            var i = 0;
            i < claves.length;
            i++
        ) {
            try {
                var guardada =
                    localStorage.getItem(
                        claves[i]
                    );
                if (guardada) {
                    return String(
                        guardada
                    );
                }
            } catch (error) {
                console.warn(
                    'No se pudo recuperar la última mesa:',
                    error
                );
            }
        }
        return null;
    }
    function guardar() {
        try {
            localStorage.setItem(
                storageKey,
                JSON.stringify(
                    cuentas
                )
            );
            if (mesaActual) {
                localStorage.setItem(
                    mesaActualKey,
                    String(
                        mesaActual
                    )
                );
            }
        } catch (error) {
            console.error(
                'No se pudo guardar el salón:',
                error
            );
        }
    }
    function borrarMesaActualGuardada() {
        try {
            localStorage.removeItem(
                mesaActualKey
            );
            localStorage.removeItem(
                'sistemasm_salon_mesa_actual_v1'
            );
        } catch (error) {
            console.warn(
                'No se pudo limpiar la mesa actual:',
                error
            );
        }
    }
    // ======================================================================
    // # CUENTAS
    // ======================================================================
    function normalizarCuenta(
        numeroMesa
    ) {
        var clave =
            String(
                numeroMesa
            );
        if (
            !cuentas[clave]
            ||
            !Array.isArray(
                cuentas[clave].items
            )
        ) {
            cuentas[clave] = {
                items: [],
                total: 0,
                mozo_id: null,
                mozo_nombre: ''
            };
        }
        if (!Object.prototype.hasOwnProperty.call(cuentas[clave], 'mozo_id')) {
            cuentas[clave].mozo_id = null;
        }
        if (!Object.prototype.hasOwnProperty.call(cuentas[clave], 'mozo_nombre')) {
            cuentas[clave].mozo_nombre = '';
        }
        cuentas[clave].items =
            cuentas[clave].items
                .filter(
                    function (item) {
                        return (
                            item
                            &&
                            Number(
                                item.cantidad
                                ||
                                0
                            )
                            >
                            0
                        );
                    }
                )
                .map(
                    function (item) {
                        var cantidad =
                            Number(
                                item.cantidad
                                ||
                                1
                            );
                        var cantPagar =
                            Number(
                                item.cant_pagar
                                ||
                                cantidad
                            );
                        if (
                            cantidad
                            <
                            1
                        ) {
                            cantidad =
                                1;
                        }
                        if (
                            cantPagar
                            <
                            1
                        ) {
                            cantPagar =
                                1;
                        }
                        if (
                            cantPagar
                            >
                            cantidad
                        ) {
                            cantPagar =
                                cantidad;
                        }
                        return {
                            producto_id:
                                Number(
                                    item.producto_id
                                    ||
                                    item.id
                                    ||
                                    0
                                ),
                            codigo:
                                String(
                                    item.codigo
                                    ||
                                    ''
                                ),
                            nombre:
                                String(
                                    item.nombre
                                    ||
                                    'Producto'
                                ),
                            precio:
                                Number(
                                    item.precio
                                    ||
                                    0
                                ),
                            cantidad:
                                cantidad,
                            seleccionado:
                                Boolean(
                                    item.seleccionado
                                ),
                            cant_pagar:
                                cantPagar,
                            origen:
                                String(
                                    item.origen
                                    ||
                                    ''
                                ),
                            pedido_id:
                                Number(
                                    item.pedido_id
                                    ||
                                    0
                                ),
                            detalle_id:
                                Number(
                                    item.detalle_id
                                    ||
                                    0
                                )
                        };
                    }
                );
        recalcular(
            cuentas[clave]
        );
        return cuentas[
            clave
        ];
    }

    function integrarPedidosWebSalon() {
        if (!Array.isArray(pedidosWebSalon) || !pedidosWebSalon.length) {
            return;
        }

        pedidosWebSalon.forEach(function (itemWeb) {
            var mesa = String(itemWeb.mesa || '').trim();
            if (!mesa) {
                return;
            }

            var cuenta = normalizarCuenta(mesa);
            var pedidoId = Number(itemWeb.pedido_id || 0);
            var detalleId = Number(itemWeb.detalle_id || 0);

            var existe = cuenta.items.some(function (item) {
                return (
                    item.origen === 'web'
                    &&
                    Number(item.pedido_id || 0) === pedidoId
                    &&
                    Number(item.detalle_id || 0) === detalleId
                );
            });

            if (existe) {
                return;
            }

            var cantidad = Number(itemWeb.cantidad || 1);
            if (!cantidad || cantidad < 1) {
                cantidad = 1;
            }

            cuenta.items.push({
                producto_id: Number(itemWeb.producto_id || 0),
                codigo: String(itemWeb.codigo || ''),
                nombre: String(itemWeb.nombre || 'Producto'),
                precio: Number(itemWeb.precio || 0),
                cantidad: cantidad,
                seleccionado: false,
                cant_pagar: cantidad,
                origen: 'web',
                pedido_id: pedidoId,
                detalle_id: detalleId
            });

            recalcular(cuenta);
        });

        guardar();
    }

    function cuentaActual() {
        if (!mesaActual) {
            return null;
        }
        return normalizarCuenta(
            mesaActual
        );
    }
    function recalcular(
        cuenta
    ) {
        cuenta.total =
            cuenta.items.reduce(
                function (
                    total,
                    item
                ) {
                    return (
                        total
                        +
                        Number(
                            item.precio
                            ||
                            0
                        )
                        *
                        Number(
                            item.cantidad
                            ||
                            0
                        )
                    );
                },
                0
            );
    }
    function limpiarSeleccion(
        cuenta
    ) {
        if (!cuenta) {
            return;
        }
        cuenta.items.forEach(
            function (item) {
                item.seleccionado =
                    false;
                item.cant_pagar =
                    Number(
                        item.cantidad
                        ||
                        1
                    );
            }
        );
    }
    // ======================================================================
    // # HELPERS
    // ======================================================================
    function dinero(
        valor
    ) {
        return (
            '$'
            +
            Number(
                valor
                ||
                0
            )
            .toLocaleString(
                'es-AR',
                {
                    minimumFractionDigits:
                        0,
                    maximumFractionDigits:
                        2
                }
            )
        );
    }
    function escapar(
        valor
    ) {
        return String(
            valor
            ||
            ''
        )
        .replace(
            /&/g,
            '&amp;'
        )
        .replace(
            /</g,
            '&lt;'
        )
        .replace(
            />/g,
            '&gt;'
        )
        .replace(
            /"/g,
            '&quot;'
        )
        .replace(
            /'/g,
            '&#039;'
        );
    }
    function modalEstaAbierto() {
        return Boolean(
            modalComanda
            &&
            modalComanda
                .classList
                .contains(
                    'is-open'
                )
        );
    }
    function enfocarMesaRapida() {
        window.setTimeout(
            function () {
                if (inputMesaRapida) {
                    inputMesaRapida.value =
                        '';
                    inputMesaRapida.focus();
                    inputMesaRapida.select();
                }
            },
            70
        );
    }
    function enfocarCantidad() {
        window.setTimeout(
            function () {
                if (inputCant) {
                    inputCant.focus();
                    inputCant.select();
                }
            },
            60
        );
    }
    function abrirComanda() {
        if (modalComanda) {
            modalComanda
                .classList
                .add(
                    'is-open'
                );
        }
        if (modalOverlay) {
            modalOverlay
                .classList
                .add(
                    'is-open'
                );
            modalOverlay.setAttribute(
                'aria-hidden',
                'false'
            );
        }
        document.body.style.overflow =
            'hidden';
        // Al abrir la mesa, cae en CANTIDAD.
        enfocarCantidad();
    }
    function cerrarComanda() {
        cerrarSugerencias();
        modoParcial =
            false;
        filaTeclado =
            0;
        var cuenta =
            cuentaActual();
        limpiarSeleccion(
            cuenta
        );
        guardar();
        if (modalComanda) {
            modalComanda
                .classList
                .remove(
                    'is-open'
                );
        }
        if (modalOverlay) {
            modalOverlay
                .classList
                .remove(
                    'is-open'
                );
            modalOverlay.setAttribute(
                'aria-hidden',
                'true'
            );
        }
        document.body.style.overflow =
            '';
        actualizarMesas();
        // Al cerrar vuelve automáticamente al número de mesa.
        enfocarMesaRapida();
    }
    // ======================================================================
    // # MESAS
    // ======================================================================
    function actualizarSelectorMozo(cuenta) {
        if (!selectorMozoMesa) return;

        selectorMozoMesa.value =
            cuenta && cuenta.mozo_id
                ? String(cuenta.mozo_id)
                : '';
    }

    function finalizarAperturaMesa(cuenta) {
        modoParcial = false;
        filaTeclado = 0;

        limpiarSeleccion(cuenta);

        tituloMesa.textContent = 'Mesa ' + mesaActual;

        estadoMesa.textContent =
            cuenta.mozo_nombre
                ? 'MESA ' + mesaActual + ' · ' + cuenta.mozo_nombre
                : 'MESA ' + mesaActual;

        actualizarSelectorMozo(cuenta);

        mensajeSeleccionar.hidden = true;
        mensajeSeleccionar.classList.add('is-hidden');
        areaComanda.hidden = false;

        guardar();
        actualizarMesas();
        render();
        abrirComanda();
    }

    function asignarMozoCuenta(cuenta, mozoId) {
        var id = Number(mozoId || 0);

        var mozo = mozos.find(function(item) {
            return Number(item.id) === id;
        });

        if (!mozo) {
            cuenta.mozo_id = null;
            cuenta.mozo_nombre = '';
        } else {
            cuenta.mozo_id = mozo.id;
            cuenta.mozo_nombre = mozo.nombre;
        }

        guardar();

        estadoMesa.textContent =
            cuenta.mozo_nombre
                ? 'MESA ' + mesaActual + ' · ' + cuenta.mozo_nombre
                : 'MESA ' + mesaActual;

        actualizarMesas();
    }

    function seleccionarMesa(numero) {
        var numeroStr = String(numero || '').trim();
        var numeroInt = parseInt(numeroStr, 10);

        if (!numeroStr || isNaN(numeroInt) || numeroInt < 1 || numeroInt > 100) {
            Swal.fire({
                icon: 'warning',
                title: 'Mesa inválida',
                text: 'Ingresá una mesa del 1 al 100.',
                confirmButtonColor: 'var(--azul-sanmartin)',
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            }).then(function() {
                enfocarMesaRapida();
            });
            return;
        }

        mesaActual = String(numeroInt);

        var cuenta = normalizarCuenta(mesaActual);

        if (cuenta.mozo_nombre || !mozos.length) {
            finalizarAperturaMesa(cuenta);
            return;
        }

        var opciones = {};

        mozos.forEach(function(mozo) {
            opciones[String(mozo.id)] = mozo.nombre;
        });

        Swal.fire({
            title: 'Mesa ' + mesaActual,
            text: '¿Qué mozo atiende esta mesa?',
            input: 'select',
            inputOptions: opciones,
            inputPlaceholder: 'Seleccioná un mozo',
            showCancelButton: true,
            confirmButtonText: 'Abrir mesa',
            cancelButtonText: 'Cancelar',
            confirmButtonColor: 'var(--verde-sanmartin)',
            background: 'var(--card-bg)',
            color: 'var(--text-color)',
            inputValidator: function(valor) {
                if (!valor) return 'Seleccioná el mozo de la mesa.';
                return null;
            }
        }).then(function(resultado) {
            if (!resultado.isConfirmed) {
                mesaActual = null;
                borrarMesaActualGuardada();
                enfocarMesaRapida();
                return;
            }

            asignarMozoCuenta(cuenta, resultado.value);
            finalizarAperturaMesa(cuenta);
        });
    }

    function liberarMesaActual() {
        var numeroMesa =
            mesaActual;
        if (numeroMesa) {
            cuentas[
                numeroMesa
            ] = {
                items: [],
                total: 0,
                mozo_id: null,
                mozo_nombre: ''
            };
        }
        modoParcial =
            false;
        filaTeclado =
            0;
        mesaActual =
            null;
        borrarMesaActualGuardada();
        guardar();
        actualizarMesas();
        if (modalComanda) {
            modalComanda
                .classList
                .remove(
                    'is-open'
                );
        }
        if (modalOverlay) {
            modalOverlay
                .classList
                .remove(
                    'is-open'
                );
            modalOverlay.setAttribute(
                'aria-hidden',
                'true'
            );
        }
        document.body.style.overflow =
            '';
        // Mesa cobrada: listo para escribir la siguiente.
        enfocarMesaRapida();
    }
    function actualizarMesas() {
        botonesMesa.forEach(
            function (boton) {
                var numero =
                    String(
                        boton.getAttribute(
                            'data-mesa'
                        )
                    );
                var cuenta =
                    cuentas[
                        numero
                    ];
                var items =
                    [];
                if (
                    cuenta
                    &&
                    Array.isArray(
                        cuenta.items
                    )
                ) {
                    items =
                        cuenta.items.filter(
                            function (item) {
                                return (
                                    item
                                    &&
                                    Number(
                                        item.cantidad
                                        ||
                                        0
                                    )
                                    >
                                    0
                                );
                            }
                        );
                }
                var ocupada =
                    items.length
                    >
                    0;
                var total =
                    0;
                items.forEach(
                    function (item) {
                        total +=
                            Number(
                                item.precio
                                ||
                                0
                            )
                            *
                            Number(
                                item.cantidad
                                ||
                                0
                            );
                    }
                );
                var seleccionada =
                    numero
                    ===
                    String(
                        mesaActual
                        ||
                        ''
                    );
                boton.classList.toggle(
                    'mesa-ocupada',
                    ocupada
                );
                boton.classList.toggle(
                    'is-ocupada',
                    ocupada
                );
                boton.classList.toggle(
                    'mesa-seleccionada',
                    seleccionada
                );
                boton.classList.toggle(
                    'is-actual',
                    seleccionada
                );
                if (
                    ocupada
                ) {
                    boton.innerHTML =
                        '<span class="salon-pos__mesa-numero">'
                        +
                        escapar(
                            numero
                        )
                        +
                        '</span>'
                        +
                        '<span class="salon-pos__mesa-total">'
                        +
                        dinero(
                            total
                        )
                        +
                        '</span>'
                        +
                        (
                            cuenta && cuenta.mozo_nombre
                                ? '<span class="salon-pos__mesa-mozo">🧑‍🍳 '
                                    + escapar(cuenta.mozo_nombre)
                                    + '</span>'
                                : ''
                        )
                        +
                        '<span class="salon-pos__mesa-items">'
                        +
                        items.length
                        +
                        (
                            items.length
                            ===
                            1
                                ?
                                ' producto'
                                :
                                ' productos'
                        )
                        +
                        '</span>';
                } else {
                    boton.innerHTML =
                        '<span class="salon-pos__mesa-numero">'
                        +
                        escapar(
                            numero
                        )
                        +
                        '</span>'
                        +
                        '<span class="salon-pos__mesa-libre">Libre</span>';
                }
            }
        );
    }
    // ======================================================================
    // # AGREGAR PRODUCTO
    // ======================================================================
    function agregarProducto(
        producto
    ) {
        var cuenta =
            cuentaActual();
        if (!cuenta) {
            return;
        }
        var cantidad =
            parseInt(
                inputCant.value,
                10
            );
        if (
            !cantidad
            ||
            cantidad
            <
            1
        ) {
            cantidad =
                1;
        }
        var existente =
            cuenta.items.find(
                function (item) {
                    if (item.origen === 'web') {
                        return false;
                    }
                    if (
                        producto.id
                        &&
                        item.producto_id
                    ) {
                        return (
                            Number(
                                producto.id
                            )
                            ===
                            Number(
                                item.producto_id
                            )
                        );
                    }
                    return (
                        String(
                            producto.codigo
                        )
                        ===
                        String(
                            item.codigo
                        )
                    );
                }
            );
        if (existente) {
            existente.cantidad +=
                cantidad;
            if (
                existente.seleccionado
            ) {
                existente.cant_pagar =
                    existente.cantidad;
            }
        } else {
            cuenta.items.push(
                {
                    producto_id:
                        producto.id,
                    codigo:
                        producto.codigo,
                    nombre:
                        producto.nombre,
                    precio:
                        producto.precio,
                    cantidad:
                        cantidad,
                    seleccionado:
                        false,
                    cant_pagar:
                        cantidad
                }
            );
        }
        recalcular(
            cuenta
        );
        guardar();
        actualizarMesas();
        render();
        inputCant.value =
            1;
        buscador.value =
            '';
        cerrarSugerencias();
        // Después de agregar el producto vuelve a CANTIDAD.
        enfocarCantidad();
    }
    // ======================================================================
    // # BUSCADOR
    // ======================================================================
    function buscarProductos(
        texto
    ) {
        texto =
            String(
                texto
                ||
                ''
            )
            .trim()
            .toLowerCase();
        if (
            !texto
            ||
            texto
            ===
            '..'
        ) {
            return [];
        }
        var exactos =
            [];
        var otros =
            [];
        productos.forEach(
            function (producto) {
                var codigo =
                    String(
                        producto.codigo
                    )
                    .toLowerCase();
                var nombre =
                    String(
                        producto.nombre
                    )
                    .toLowerCase();
                if (
                    codigo
                    ===
                    texto
                ) {
                    exactos.unshift(
                        producto
                    );
                    return;
                }
                if (
                    codigo.indexOf(
                        texto
                    )
                    ===
                    0
                ) {
                    exactos.push(
                        producto
                    );
                    return;
                }
                if (
                    codigo.indexOf(
                        texto
                    )
                    !==
                    -1
                    ||
                    nombre.indexOf(
                        texto
                    )
                    !==
                    -1
                ) {
                    otros.push(
                        producto
                    );
                }
            }
        );
        return exactos
            .concat(
                otros
            )
            .slice(
                0,
                8
            );
    }
    function cerrarSugerencias() {
        sugerencias =
            [];
        sugerenciaActiva =
            -1;
        if (
            listaSugerencias
        ) {
            listaSugerencias.innerHTML =
                '';
            listaSugerencias
                .classList
                .remove(
                    'is-visible'
                );
        }
    }
    function pintarSugerencias() {
        if (
            !listaSugerencias
            ||
            !sugerencias.length
        ) {
            cerrarSugerencias();
            return;
        }
        var html =
            '';
        sugerencias.forEach(
            function (
                producto,
                index
            ) {
                var clase =
                    index
                    ===
                    sugerenciaActiva
                        ?
                        ' is-activa'
                        :
                        '';
                html +=
                    '<li class="salon-pos__sugerencia'
                    +
                    clase
                    +
                    '" data-index="'
                    +
                    index
                    +
                    '">'
                    +
                    '<div class="salon-pos__sugerencia-main">'
                    +
                    '<strong>'
                    +
                    escapar(
                        producto.nombre
                    )
                    +
                    '</strong>'
                    +
                    '<span>Cód. '
                    +
                    escapar(
                        producto.codigo
                    )
                    +
                    '</span>'
                    +
                    '</div>'
                    +
                    '<b>'
                    +
                    dinero(
                        producto.precio
                    )
                    +
                    '</b>'
                    +
                    '</li>';
            }
        );
        listaSugerencias.innerHTML =
            html;
        listaSugerencias
            .classList
            .add(
                'is-visible'
            );
    }
    // ======================================================================
    // # PAGO PARCIAL
    // ======================================================================
    function resumenSeleccion(
        cuenta
    ) {
        var cantidad =
            0;
        var total =
            0;
        if (!cuenta) {
            return {
                cantidad: 0,
                total: 0
            };
        }
        cuenta.items.forEach(
            function (item) {
                if (
                    !item.seleccionado
                ) {
                    return;
                }
                var cant =
                    Number(
                        item.cant_pagar
                        ||
                        item.cantidad
                    );
                if (
                    cant
                    <
                    1
                ) {
                    cant =
                        1;
                }
                if (
                    cant
                    >
                    item.cantidad
                ) {
                    cant =
                        item.cantidad;
                }
                cantidad +=
                    cant;
                total +=
                    item.precio
                    *
                    cant;
            }
        );
        return {
            cantidad: cantidad,
            total: total
        };
    }
    function toggleSeleccion(
        index
    ) {
        var cuenta =
            cuentaActual();
        if (
            !cuenta
            ||
            !cuenta.items[
                index
            ]
        ) {
            return;
        }
        var item =
            cuenta.items[
                index
            ];
        item.seleccionado =
            !item.seleccionado;
        item.cant_pagar =
            item.cantidad;
        guardar();
        render();
    }
    function cambiarPago(
        index,
        diferencia
    ) {
        var cuenta =
            cuentaActual();
        if (
            !cuenta
            ||
            !cuenta.items[
                index
            ]
        ) {
            return;
        }
        var item =
            cuenta.items[
                index
            ];
        if (
            !item.seleccionado
        ) {
            return;
        }
        var cantidad =
            Number(
                item.cant_pagar
                ||
                item.cantidad
            )
            +
            diferencia;
        if (
            cantidad
            <
            1
        ) {
            cantidad =
                1;
        }
        if (
            cantidad
            >
            item.cantidad
        ) {
            cantidad =
                item.cantidad;
        }
        item.cant_pagar =
            cantidad;
        guardar();
        render();
    }
    function cambiarCantidad(
        index,
        diferencia
    ) {
        var cuenta =
            cuentaActual();
        if (
            !cuenta
            ||
            !cuenta.items[
                index
            ]
        ) {
            return;
        }
        var item =
            cuenta.items[
                index
            ];
        item.cantidad +=
            diferencia;
        if (
            item.cantidad
            <=
            0
        ) {
            cuenta.items.splice(
                index,
                1
            );
        } else if (
            item.cant_pagar
            >
            item.cantidad
        ) {
            item.cant_pagar =
                item.cantidad;
        }
        if (
            filaTeclado
            >=
            cuenta.items.length
        ) {
            filaTeclado =
                Math.max(
                    0,
                    cuenta.items.length
                    -
                    1
                );
        }
        recalcular(
            cuenta
        );
        guardar();
        actualizarMesas();
        render();
    }
    function cambiarModoParcial(
        activar
    ) {
        var cuenta =
            cuentaActual();
        if (
            !cuenta
            ||
            !cuenta.items.length
        ) {
            return;
        }
        modoParcial =
            Boolean(
                activar
            );
        filaTeclado =
            0;
        limpiarSeleccion(
            cuenta
        );
        if (
            modoParcial
        ) {
            cerrarSugerencias();
            if (
                document.activeElement
                &&
                typeof document.activeElement.blur
                ===
                'function'
            ) {
                document.activeElement.blur();
            }
        } else {
            enfocarCantidad();
        }
        guardar();
        render();
    }
    function toggleModoParcial() {
        cambiarModoParcial(
            !modoParcial
        );
    }
    function moverFilaTeclado(
        diferencia
    ) {
        var cuenta =
            cuentaActual();
        if (
            !modoParcial
            ||
            !cuenta
            ||
            !cuenta.items.length
        ) {
            return;
        }
        filaTeclado +=
            diferencia;
        if (
            filaTeclado
            <
            0
        ) {
            filaTeclado =
                cuenta.items.length
                -
                1;
        }
        if (
            filaTeclado
            >=
            cuenta.items.length
        ) {
            filaTeclado =
                0;
        }
        render();
        var fila =
            listaComanda.querySelector(
                '.salon-pos__fila-pos[data-index="'
                +
                filaTeclado
                +
                '"]'
            );
        if (
            fila
            &&
            typeof fila.scrollIntoView
            ===
            'function'
        ) {
            fila.scrollIntoView(
                {
                    block:
                        'nearest'
                }
            );
        }
    }
    // ======================================================================
    // # RENDER
    // ======================================================================
    function render() {
        var cuenta =
            cuentaActual();
        if (!cuenta) {
            return;
        }
        recalcular(
            cuenta
        );

        var actionbarPosV92 =
            document.querySelector(
                '.salon-pos__actionbar--pos'
            );
        if (
            actionbarPosV92
        ) {
            actionbarPosV92
                .classList
                .toggle(
                    'is-parcial',
                    Boolean(
                        modoParcial
                    )
                );
        }
        if (
            !cuenta.items.length
        ) {
            listaComanda.innerHTML =
                '';
            listaVacia.hidden =
                false;
        } else {
            listaVacia.hidden =
                true;
            var html =
                '';
            cuenta.items.forEach(
                function (
                    item,
                    index
                ) {
                    var clase =
                        '';
                    if (
                        item.seleccionado
                    ) {
                        clase +=
                            ' is-seleccionado';
                    }
                    if (
                        modoParcial
                        &&
                        index
                        ===
                        filaTeclado
                    ) {
                        clase +=
                            ' is-teclado';
                    }
                    html +=
                        '<div class="salon-pos__fila-pos'
                        +
                        clase
                        +
                        '" data-index="'
                        +
                        index
                        +
                        '">';
                    html +=
                        '<div class="salon-pos__fila-cant" data-no-toggle="1">'
                        +
                        '<button type="button" data-action="restar" data-index="'
                        +
                        index
                        +
                        '">−</button>'
                        +
                        '<strong>'
                        +
                        item.cantidad
                        +
                        '</strong>'
                        +
                        '<button type="button" data-action="sumar" data-index="'
                        +
                        index
                        +
                        '">+</button>'
                        +
                        '</div>';
                    html +=
                        '<div class="salon-pos__fila-codigo">'
                        +
                        escapar(
                            item.codigo
                        )
                        +
                        '</div>';
                    html +=
                        '<div class="salon-pos__fila-descripcion">'
                        +
                        '<strong>'
                        +
                        escapar(
                            item.nombre
                        )
                        +
                        '</strong>'
                        +
                        (
                            item.origen === 'web'
                                ? '<small>Pedido web</small>'
                                : ''
                        );
                    if (
                        modoParcial
                        &&
                        item.seleccionado
                    ) {
                        html +=
                            '<div class="salon-pos__pago-inline" data-no-toggle="1">'
                            +
                            '<span>Cobrar</span>'
                            +
                            '<button type="button" data-action="pagar-menos" data-index="'
                            +
                            index
                            +
                            '">−</button>'
                            +
                            '<strong>'
                            +
                            item.cant_pagar
                            +
                            '</strong>'
                            +
                            '<button type="button" data-action="pagar-mas" data-index="'
                            +
                            index
                            +
                            '">+</button>'
                            +
                            '<small>de '
                            +
                            item.cantidad
                            +
                            '</small>'
                            +
                            '</div>';
                    }
                    html +=
                        '</div>';
                    html +=
                        '<div class="salon-pos__fila-unitario">'
                        +
                        dinero(
                            item.precio
                        )
                        +
                        '</div>';
                    html +=
                        '<div class="salon-pos__fila-total">'
                        +
                        dinero(
                            item.precio
                            *
                            item.cantidad
                        )
                        +
                        '</div>';
                    html +=
                        '</div>';
                }
            );
            listaComanda.innerHTML =
                html;
        }
        var resumen =
            resumenSeleccion(
                cuenta
            );
        cantidadLineas.textContent =
            cuenta.items.length
            ===
            1
                ?
                '1 producto'
                :
                cuenta.items.length
                +
                ' productos';
        totalCuenta.textContent =
            dinero(
                cuenta.total
            );
        if (
            modoParcial
        ) {
            resumenAccion.textContent =
                resumen.cantidad
                >
                0
                    ?
                    (
                        resumen.cantidad
                        +
                        (
                            resumen.cantidad
                            ===
                            1
                                ?
                                ' unidad seleccionada'
                                :
                                ' unidades seleccionadas'
                        )
                    )
                    :
                    'F2 salir · ↑↓ mover · Enter seleccionar · +/- cantidad';
            totalSeleccionado.textContent =
                resumen.cantidad
                >
                0
                    ?
                    dinero(
                        resumen.total
                    )
                    :
                    '$0';
            if (
                btnParcial
            ) {
                btnParcial.textContent =
                    '✕ Cancelar parcial';
                btnParcial
                    .classList
                    .add(
                        'is-activo'
                    );
            }
            btnAccion.textContent =
                resumen.cantidad
                >
                0
                    ?
                    (
                        '💵 Cobrar selección · '
                        +
                        dinero(
                            resumen.total
                        )
                    )
                    :
                    '💵 Seleccioná productos';
            btnAccion
                .classList
                .add(
                    'is-parcial'
                );
            btnAccion
                .classList
                .remove(
                    'is-completa'
                );
        } else {
            resumenAccion.textContent =
                cuenta.items.length
                    ?
                    (
                        'Mesa '
                        +
                        mesaActual
                        +
                        ' · '
                        +
                        cuenta.items.length
                        +
                        (
                            cuenta.items.length
                            ===
                            1
                                ?
                                ' producto'
                                :
                                ' productos'
                        )
                    )
                    :
                    'Mesa sin productos';
            totalSeleccionado.textContent =
                cuenta.items.length
                    ?
                    dinero(
                        cuenta.total
                    )
                    :
                    '$0';
            if (
                btnParcial
            ) {
                btnParcial.textContent =
                    '✂ Dividir / Pago parcial';
                btnParcial
                    .classList
                    .remove(
                        'is-activo'
                    );
            }
            btnAccion.textContent =
                cuenta.items.length
                    ?
                    (
                        '💵 Pagar mesa · '
                        +
                        dinero(
                            cuenta.total
                        )
                    )
                    :
                    '💵 Pagar mesa';
            btnAccion
                .classList
                .add(
                    'is-completa'
                );
            btnAccion
                .classList
                .remove(
                    'is-parcial'
                );
        }
        if (
            btnParcial
        ) {
            btnParcial.disabled =
                !cuenta.items.length
                ||
                enviando;
        }
        btnAccion.disabled =
            !cuenta.items.length
            ||
            enviando
            ||
            (
                modoParcial
                &&
                resumen.cantidad
                ===
                0
            );
        btnTicket.disabled =
            !cuenta.items.length
            ||
            enviando;
        guardar();
        actualizarMesas();
    }
    // ======================================================================
    // # TICKET
    // ======================================================================
    function obtenerCsrf() {
        var input =
            document.querySelector(
                '#salon-csrf-form input[name="csrfmiddlewaretoken"]'
            );
        return input
            ?
            input.value
            :
            '';
    }
    function obtenerItemsTicket(
        cuenta,
        soloSeleccionados
    ) {
        var items =
            [];
        cuenta.items.forEach(
            function (item) {
                if (
                    soloSeleccionados
                    &&
                    !item.seleccionado
                ) {
                    return;
                }
                var cantidad =
                    soloSeleccionados
                        ?
                        Number(
                            item.cant_pagar
                            ||
                            item.cantidad
                        )
                        :
                        Number(
                            item.cantidad
                        );
                items.push(
                    {
                        producto_id:
                            item.producto_id,
                        codigo:
                            item.codigo,
                        nombre:
                            item.nombre,
                        precio:
                            item.precio,
                        cantidad:
                            cantidad,
                        origen:
                            item.origen || '',
                        pedido_id:
                            item.pedido_id || 0,
                        detalle_id:
                            item.detalle_id || 0
                    }
                );
            }
        );
        return items;
    }
    function enviarTicket(
        items,
        tipo
    ) {
        var url =
            root.getAttribute(
                'data-print-url'
            );
        if (!url) {
            return Promise.reject(
                new Error(
                    'No se encontró la URL de impresión.'
                )
            );
        }
        enviando =
            true;
        render();
        return fetch(
            url,
            {
                method:
                    'POST',
                headers: {
                    'Content-Type':
                        'application/json',
                    'X-CSRFToken':
                        obtenerCsrf()
                },
                body:
                    JSON.stringify(
                        {
                            mesa:
                                mesaActual,
                            mozo:
                                (cuentaActual() && cuentaActual().mozo_nombre)
                                    ? cuentaActual().mozo_nombre
                                    : '',
                            tipo:
                                tipo,
                            items:
                                items
                        }
                    )
            }
        )
        .then(
            function (response) {
                return response
                    .json()
                    .catch(
                        function () {
                            return {};
                        }
                    )
                    .then(
                        function (data) {
                            if (
                                !response.ok
                                ||
                                data.status
                                !==
                                'ok'
                            ) {
                                throw new Error(
                                    data.mensaje
                                    ||
                                    'No se pudo enviar el ticket.'
                                );
                            }
                            return data;
                        }
                    );
            }
        )
        .finally(
            function () {
                enviando =
                    false;
                if (
                    mesaActual
                ) {
                    render();
                }
            }
        );
    }
    function elegirMedioPago(total, titulo) {
        return Swal.fire({
            title: titulo || 'Registrar cobro',
            html:
                '<div style="margin-bottom:10px;color:var(--texto-mutado);">Total a cobrar</div>'
                + '<div style="font-size:1.55rem;font-weight:900;margin-bottom:14px;">'
                + dinero(total)
                + '</div>',
            input: 'radio',
            inputOptions: {
                efectivo: '💵 Efectivo',
                mercadopago: '📱 Mercado Pago',
                debito: '💳 Débito'
            },
            inputValidator: function(valor) {
                if (!valor) return 'Elegí cómo se pagó la mesa.';
                return null;
            },
            showCancelButton: true,
            confirmButtonText: 'Cobrar',
            cancelButtonText: 'Cancelar',
            confirmButtonColor: 'var(--verde-sanmartin)',
            cancelButtonColor: 'var(--texto-mutado)',
            background: 'var(--card-bg)',
            color: 'var(--text-color)'
        });
    }

    function registrarCobroSalon(items, tipoPago, modoFiscal) {
        var cuenta = cuentaActual();
        if (!cuenta || !items.length) {
            return Promise.reject(new Error('No hay productos para cobrar.'));
        }

        var url = root.getAttribute('data-charge-url');
        if (!url) {
            return Promise.reject(new Error('Falta configurar la URL de cobro del salón.'));
        }

        enviando = true;
        render();

        return fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': obtenerCsrf()
            },
            body: JSON.stringify({
                mesa: mesaActual,
                mozo: cuenta.mozo_nombre || '',
                tipo_pago: tipoPago,
                modo_fiscal: !!modoFiscal,
                items: items
            })
        })
        .then(function(response) {
            return response.json().catch(function() { return {}; }).then(function(data) {
                if (!response.ok || data.status !== 'ok') {
                    throw new Error(data.mensaje || 'No se pudo registrar el cobro.');
                }
                return data;
            });
        })
        .finally(function() {
            enviando = false;
            if (mesaActual) render();
        });
    }

    function mostrarError(
        error
    ) {
        Swal.fire(
            {
                icon:
                    'error',
                title:
                    'No se pudo completar',
                text:
                    error.message
                    ||
                    'Ocurrió un error.',
                background:
                    'var(--card-bg)',
                color:
                    'var(--text-color)'
            }
        );
    }
    
function imprimirMesa() {
        var cuenta =
            cuentaActual();
        if (
            !cuenta
            ||
            !cuenta.items.length
            ||
            enviando
        ) {
            return Promise.resolve();
        }

        if (
            modoParcial
        ) {
            var resumen =
                resumenSeleccion(
                    cuenta
                );
            var itemsParciales =
                obtenerItemsTicket(
                    cuenta,
                    true
                );

            if (
                !itemsParciales.length
                ||
                resumen.cantidad
                <=
                0
            ) {
                return Swal.fire(
                    {
                        icon:
                            'warning',
                        title:
                            'Seleccioná productos',
                        text:
                            'Marcá qué productos querés imprimir en este ticket parcial.',
                        background:
                            'var(--card-bg)',
                        color:
                            'var(--text-color)'
                    }
                );
            }

            return enviarTicket(
                itemsParciales,
                'cuenta_mesa_parcial'
            )
            .then(
                function () {
                    cuenta.items.forEach(
                        function (item) {
                            if (
                                !item.seleccionado
                            ) {
                                return;
                            }

                            var cantidad =
                                Number(
                                    item.cant_pagar
                                    ||
                                    item.cantidad
                                );

                            item.cantidad -=
                                cantidad;
                            item.seleccionado =
                                false;
                            item.cant_pagar =
                                item.cantidad > 0
                                    ? item.cantidad
                                    : 0;
                        }
                    );

                    cuenta.items =
                        cuenta.items.filter(
                            function (item) {
                                return (
                                    Number(
                                        item.cantidad
                                        ||
                                        0
                                    )
                                    >
                                    0
                                );
                            }
                        );

                    recalcular(
                        cuenta
                    );
                    guardar();

                    if (
                        !cuenta.items.length
                    ) {
                        Swal.fire(
                            {
                                icon:
                                    'success',
                                title:
                                    'Ticket parcial enviado',
                                text:
                                    'La selección se imprimió y la mesa quedó sin productos.',
                                timer:
                                    1400,
                                showConfirmButton:
                                    false,
                                background:
                                    'var(--card-bg)',
                                color:
                                    'var(--text-color)'
                            }
                        );
                        liberarMesaActual();
                        return;
                    }

                    modoParcial =
                        false;
                    filaTeclado =
                        0;

                    actualizarMesas();
                    render();

                    return Swal.fire(
                        {
                            icon:
                                'success',
                            title:
                                'Ticket parcial enviado',
                            text:
                                'La selección se imprimió y se descontó de la mesa principal.',
                            timer:
                                1400,
                            showConfirmButton:
                                false,
                            background:
                                'var(--card-bg)',
                            color:
                                'var(--text-color)'
                        }
                    );
                }
            )
            .catch(
                function (error) {
                    mostrarError(
                        error
                    );
                }
            );
        }

        return enviarTicket(
            obtenerItemsTicket(
                cuenta,
                false
            ),
            'cuenta_mesa'
        )
        .then(
            function () {
                return Swal.fire(
                    {
                        icon:
                            'success',
                        title:
                            'Ticket enviado',
                        timer:
                            900,
                        showConfirmButton:
                            false,
                        background:
                            'var(--card-bg)',
                        color:
                            'var(--text-color)'
                    }
                );
            }
        )
        .catch(
            function (error) {
                mostrarError(
                    error
                );
            }
        );
    }

    // ======================================================================
    // # COBRAR PARCIAL
    // ======================================================================
    function cobrarParcial() {
        var cuenta = cuentaActual();
        if (!cuenta) return;

        var resumen = resumenSeleccion(cuenta);
        var items = obtenerItemsTicket(cuenta, true);

        if (!items.length || resumen.cantidad <= 0) return;

        elegirMedioPago(
            resumen.total,
            'Cobro parcial · Mesa ' + mesaActual
        ).then(function(resultado) {
            if (!resultado.isConfirmed) return;

            registrarCobroSalon(items, resultado.value, !!modoFiscal)
            .then(function() {
                cuenta.items.forEach(function(item) {
                    if (!item.seleccionado) return;

                    var cantidad = Number(item.cant_pagar || item.cantidad);
                    item.cantidad -= cantidad;
                    item.seleccionado = false;
                    item.cant_pagar = item.cantidad > 0 ? item.cantidad : 0;
                });

                cuenta.items = cuenta.items.filter(function(item) {
                    return item.cantidad > 0;
                });

                recalcular(cuenta);
                guardar();

                if (!cuenta.items.length) {
                    Swal.fire({
                        icon: 'success',
                        title: 'Pago registrado',
                        text: 'La venta ya quedó incluida en el cierre de caja.',
                        timer: 1200,
                        showConfirmButton: false,
                        background: 'var(--card-bg)',
                        color: 'var(--text-color)'
                    });
                    liberarMesaActual();
                    return;
                }

                filaTeclado = Math.min(filaTeclado, cuenta.items.length - 1);
                actualizarMesas();
                render();

                Swal.fire({
                    icon: 'success',
                    title: 'Pago parcial registrado',
                    text: 'Ya suma al cierre de caja.',
                    timer: 1100,
                    showConfirmButton: false,
                    background: 'var(--card-bg)',
                    color: 'var(--text-color)'
                });
            })
            .catch(mostrarError);
        });
    }

    // ======================================================================
    // # COBRAR MESA COMPLETA Y REGISTRAR EN CAJA
    // ======================================================================
    function cobrarMesa(modoFiscal) {
        var cuenta = cuentaActual();
        if (!cuenta || !cuenta.items.length) return;

        var numeroMesa = mesaActual;
        var items = obtenerItemsTicket(cuenta, false);

        elegirMedioPago(
            cuenta.total,
            modoFiscal ? ('Cierre fiscal Mesa ' + numeroMesa) : ('Cobrar Mesa ' + numeroMesa)
        ).then(function(resultado) {
            if (!resultado.isConfirmed) return;

            registrarCobroSalon(items, resultado.value, !!modoFiscal)
            .then(function() {
                Swal.fire({
                    icon: 'success',
                    title: 'Mesa cobrada',
                    text: 'La venta quedó registrada en el cierre de caja.',
                    timer: 1200,
                    showConfirmButton: false,
                    background: 'var(--card-bg)',
                    color: 'var(--text-color)'
                });
                liberarMesaActual();
            })
            .catch(mostrarError);
        });
    }

    // ======================================================================
    // # EVENTOS MESAS
    // ======================================================================
    botonesMesa.forEach(
        function (boton) {
            boton.addEventListener(
                'click',
                function () {
                    seleccionarMesa(
                        boton.getAttribute(
                            'data-mesa'
                        )
                    );
                }
            );
        }
    );
    // ======================================================================
    // MESA RÁPIDA
    // NÚMERO + ENTER
    // ======================================================================
    if (
        inputMesaRapida
    ) {
        inputMesaRapida.addEventListener(
            'keydown',
            function (event) {
                if (
                    event.key
                    !==
                    'Enter'
                ) {
                    return;
                }
                event.preventDefault();
                event.stopPropagation();
                seleccionarMesa(
                    inputMesaRapida.value
                );
            }
        );
    }
    // ======================================================================
    // # CANTIDAD + ENTER -> CÓDIGO / PRODUCTO
    // ======================================================================
    if (
        inputCant
    ) {
        inputCant.addEventListener(
            'keydown',
            function (event) {
                if (
                    event.key
                    !==
                    'Enter'
                ) {
                    return;
                }
                event.preventDefault();
                event.stopPropagation();
                var cantidad =
                    parseInt(
                        inputCant.value,
                        10
                    );
                if (
                    !cantidad
                    ||
                    cantidad
                    <
                    1
                ) {
                    inputCant.value =
                        1;
                }
                if (
                    buscador
                ) {
                    buscador.focus();
                    buscador.select();
                }
            }
        );
    }
    // ======================================================================
    // # BUSCADOR
    // ======================================================================
    if (
        buscador
    ) {
        buscador.addEventListener(
            'input',
            function () {
                if (
                    String(
                        buscador.value
                        ||
                        ''
                    )
                    .trim()
                    ===
                    '..'
                ) {
                    cerrarSugerencias();
                    return;
                }
                sugerencias =
                    buscarProductos(
                        buscador.value
                    );
                sugerenciaActiva =
                    sugerencias.length
                        ?
                        0
                        :
                        -1;
                pintarSugerencias();
            }
        );
        buscador.addEventListener(
            'keydown',
            function (event) {
                if (
                    event.key
                    ===
                    'ArrowDown'
                    &&
                    sugerencias.length
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    sugerenciaActiva++;
                    if (
                        sugerenciaActiva
                        >=
                        sugerencias.length
                    ) {
                        sugerenciaActiva =
                            0;
                    }
                    pintarSugerencias();
                    return;
                }
                if (
                    event.key
                    ===
                    'ArrowUp'
                    &&
                    sugerencias.length
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    sugerenciaActiva--;
                    if (
                        sugerenciaActiva
                        <
                        0
                    ) {
                        sugerenciaActiva =
                            sugerencias.length
                            -
                            1;
                    }
                    pintarSugerencias();
                    return;
                }
                if (
                    event.key
                    ===
                    'Escape'
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    cerrarSugerencias();
                    return;
                }
                if (
                    event.key
                    !==
                    'Enter'
                ) {
                    return;
                }
                event.preventDefault();
                event.stopPropagation();
                var valor =
                    String(
                        buscador.value
                        ||
                        ''
                    )
                    .trim();

                if (
                    valor
                    ===
                    '//'
                ) {
                    buscador.value =
                        '';
                    cerrarSugerencias();
                    cobrarMesa(false);
                    enfocarCantidad();
                    return;
                }
                if (
                    valor
                    ===
                    '*'
                ) {
                    buscador.value =
                        '';
                    cerrarSugerencias();
                    cobrarMesa(true);
                    enfocarCantidad();
                    return;
                }
                // ==========================================================
                // # ".." + ENTER = IMPRIMIR TICKET
                // ==========================================================
                if (
                    valor
                    ===
                    '..'
                ) {
                    buscador.value =
                        '';
                    cerrarSugerencias();
                    imprimirMesa();
                    enfocarCantidad();
                    return;
                }
                // ==========================================================
                // # ENTER = AGREGAR PRODUCTO
                // ==========================================================
                if (
                    sugerencias.length
                ) {
                    var index =
                        sugerenciaActiva
                        >=
                        0
                            ?
                            sugerenciaActiva
                            :
                            0;
                    agregarProducto(
                        sugerencias[
                            index
                        ]
                    );
                }
            }
        );
    }
    if (
        listaSugerencias
    ) {
        listaSugerencias.addEventListener(
            'click',
            function (event) {
                var item =
                    event.target.closest(
                        '.salon-pos__sugerencia'
                    );
                if (
                    !item
                ) {
                    return;
                }
                var index =
                    Number(
                        item.getAttribute(
                            'data-index'
                        )
                    );
                if (
                    sugerencias[
                        index
                    ]
                ) {
                    agregarProducto(
                        sugerencias[
                            index
                        ]
                    );
                }
            }
        );
    }
    // ======================================================================
    // # COMANDA
    // ======================================================================
    if (
        listaComanda
    ) {
        listaComanda.addEventListener(
            'click',
            function (event) {
                var boton =
                    event.target.closest(
                        '[data-action]'
                    );
                if (
                    boton
                ) {
                    event.stopPropagation();
                    var index =
                        Number(
                            boton.getAttribute(
                                'data-index'
                            )
                        );
                    var accion =
                        boton.getAttribute(
                            'data-action'
                        );
                    if (
                        accion
                        ===
                        'sumar'
                    ) {
                        cambiarCantidad(
                            index,
                            1
                        );
                    }
                    if (
                        accion
                        ===
                        'restar'
                    ) {
                        cambiarCantidad(
                            index,
                            -1
                        );
                    }
                    if (
                        accion
                        ===
                        'pagar-mas'
                    ) {
                        cambiarPago(
                            index,
                            1
                        );
                    }
                    if (
                        accion
                        ===
                        'pagar-menos'
                    ) {
                        cambiarPago(
                            index,
                            -1
                        );
                    }
                    return;
                }
                if (
                    event.target.closest(
                        '[data-no-toggle="1"]'
                    )
                ) {
                    return;
                }
                var fila =
                    event.target.closest(
                        '.salon-pos__fila-pos'
                    );
                if (
                    fila
                    &&
                    modoParcial
                ) {
                    filaTeclado =
                        Number(
                            fila.getAttribute(
                                'data-index'
                            )
                        );
                    toggleSeleccion(
                        filaTeclado
                    );
                }
            }
        );
    }
    if (selectorMozoMesa) {
        selectorMozoMesa.addEventListener(
            'change',
            function () {
                var cuenta = cuentaActual();
                if (!cuenta) return;

                asignarMozoCuenta(
                    cuenta,
                    selectorMozoMesa.value
                );
            }
        );
    }

    // ======================================================================
    // # BOTONES
    // ======================================================================
    if (
        btnParcial
    ) {
        btnParcial.addEventListener(
            'click',
            toggleModoParcial
        );
    }
    if (
        btnAccion
    ) {
        btnAccion.addEventListener(
            'click',
            function () {
                if (
                    modoParcial
                ) {
                    cobrarParcial();
                } else {
                    cobrarMesa();
                }
            }
        );
    }
    if (
        btnTicket
    ) {
        btnTicket.addEventListener(
            'click',
            imprimirMesa
        );
    }
    if (
        btnCerrarComanda
    ) {
        btnCerrarComanda.addEventListener(
            'click',
            cerrarComanda
        );
    }
    if (
        btnCerrarComandaInferior
    ) {
        btnCerrarComandaInferior.addEventListener(
            'click',
            cerrarComanda
        );
    }
    if (
        modalOverlay
    ) {
        modalOverlay.addEventListener(
            'click',
            cerrarComanda
        );
    }
    // ======================================================================
    // # ATAJOS GENERALES
    // ======================================================================
    document.addEventListener(
        'keydown',
        function (event) {
            if (
                !mesaActual
            ) {
                return;
            }
            // ==============================================================
            // # F2 = DIVIDIR / PAGO PARCIAL
            // ==============================================================
            if (
                event.key
                ===
                'F2'
            ) {
                event.preventDefault();
                event.stopPropagation();
                toggleModoParcial();
                return;
            }
            // ==============================================================
            // # CTRL + ENTER = COBRAR
            // ==============================================================
            if (
                event.ctrlKey
                &&
                event.key
                ===
                'Enter'
            ) {
                event.preventDefault();
                event.stopPropagation();
                if (
                    modoParcial
                ) {
                    cobrarParcial();
                } else {
                    cobrarMesa();
                }
                return;
            }
            // ==============================================================
            // # MODO PAGO PARCIAL POR TECLADO
            // ==============================================================
            if (
                modoParcial
            ) {
                if (
                    event.key
                    ===
                    'ArrowDown'
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    moverFilaTeclado(
                        1
                    );
                    return;
                }
                if (
                    event.key
                    ===
                    'ArrowUp'
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    moverFilaTeclado(
                        -1
                    );
                    return;
                }
                if (
                    event.key
                    ===
                    'Enter'
                    ||
                    event.key
                    ===
                    ' '
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    toggleSeleccion(
                        filaTeclado
                    );
                    return;
                }
                if (
                    event.key
                    ===
                    '+'
                    ||
                    event.key
                    ===
                    '='
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    cambiarPago(
                        filaTeclado,
                        1
                    );
                    return;
                }
                if (
                    event.key
                    ===
                    '-'
                ) {
                    event.preventDefault();
                    event.stopPropagation();
                    cambiarPago(
                        filaTeclado,
                        -1
                    );
                    return;
                }
            }
            // ==============================================================
            // # ESC
            // ==============================================================
            if (
                event.key
                ===
                'Escape'
            ) {
                event.preventDefault();
                if (
                    listaSugerencias
                    &&
                    listaSugerencias
                        .classList
                        .contains(
                            'is-visible'
                        )
                ) {
                    cerrarSugerencias();
                    return;
                }
                if (
                    modoParcial
                ) {
                    cambiarModoParcial(
                        false
                    );
                    return;
                }
                if (
                    modalEstaAbierto()
                ) {
                    cerrarComanda();
                }
            }
        }
    );
    document.addEventListener(
        'click',
        function (event) {
            if (
                !event.target.closest(
                    '.salon-pos__field--buscador'
                )
            ) {
                cerrarSugerencias();
            }
        }
    );
    window.addEventListener(
        'pagehide',
        guardar
    );
    window.addEventListener(
        'beforeunload',
        guardar
    );
    integrarPedidosWebSalon();

    // ======================================================================
    // # INICIO
    // ======================================================================
    if (
        mesaActual
        &&
        document.querySelector(
            '.salon-pos__mesa[data-mesa="'
            +
            mesaActual
            +
            '"]'
        )
    ) {
        normalizarCuenta(
            mesaActual
        );
        tituloMesa.textContent =
            'Mesa '
            +
            mesaActual;
        estadoMesa.textContent =
            'MESA '
            +
            mesaActual;
        mensajeSeleccionar.hidden =
            true;
        mensajeSeleccionar
            .classList
            .add(
                'is-hidden'
            );
        areaComanda.hidden =
            false;
        render();
    } else {
        mesaActual =
            null;
        borrarMesaActualGuardada();
        actualizarMesas();
    }
    // Al entrar al Salón queda listo para escribir la mesa.
    enfocarMesaRapida();
})();

// ==========================================================================
// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO
// ==========================================================================

document.addEventListener('DOMContentLoaded', function () {
    const modal = document.getElementById('modal-bienvenida-menu');
    const botonCerrar = document.getElementById('btn-cerrar-bienvenida-menu');

    if (!modal || !botonCerrar) {
        return;
    }

    const fondo = modal.querySelector('[data-bienvenida-cerrar]');
    const claveSesion = 'bienvenidaBuffetMostradaV1';
    let yaMostrada = false;

    try {
        yaMostrada = sessionStorage.getItem(claveSesion) === '1';
    } catch (error) {
        yaMostrada = false;
    }

    function abrirBienvenida() {
        modal.classList.add('is-open');
        modal.setAttribute('aria-hidden', 'false');
        document.body.classList.add('bienvenida-menu-abierta');

        try {
            sessionStorage.setItem(claveSesion, '1');
        } catch (error) {
            // Si el navegador bloquea sessionStorage, el modal igual funciona.
        }

        window.setTimeout(function () {
            botonCerrar.focus();
        }, 180);
    }

    function cerrarBienvenida() {
        modal.classList.remove('is-open');
        modal.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('bienvenida-menu-abierta');
    }

    botonCerrar.addEventListener('click', cerrarBienvenida);

    if (fondo) {
        fondo.addEventListener('click', cerrarBienvenida);
    }

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && modal.classList.contains('is-open')) {
            cerrarBienvenida();
        }
    });

    if (!yaMostrada) {
        window.addEventListener('load', function () {
            // El loader termina primero y después aparece la tarjeta.
            window.setTimeout(abrirBienvenida, 900);
        }, { once: true });
    }
});


// ==========================================================================
// SISTEMA SM - CONFIGURACIÓN RÁPIDA + FIX FILTRO/COMANDA
// ==========================================================================

(function () {
    function normalizar(texto) {
        return String(texto || "")
            .toLowerCase()
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/\s+/g, " ")
            .trim();
    }

    function obtenerCsrfConfig() {
        var input = document.querySelector('#config-csrf-form input[name="csrfmiddlewaretoken"]');
        if (input) return input.value;

        var cookie = document.cookie.split(';').map(function (c) { return c.trim(); }).find(function (c) {
            return c.indexOf('csrftoken=') === 0;
        });

        return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : '';
    }

    function estadoConfig(mensaje, tipo) {
        var estado = document.getElementById('config-estado-guardado');
        if (!estado) return;

        estado.textContent = mensaje || '';
        estado.classList.toggle('is-error', tipo === 'error');

        if (mensaje && tipo !== 'error') {
            window.clearTimeout(estado.dataset.timer);
            estado.dataset.timer = window.setTimeout(function () {
                estado.textContent = '';
            }, 2200);
        }
    }

    window.guardarConfiguracion = async function guardarConfiguracion(elemento) {
        var panel = document.querySelector('.config-sistema');
        if (!panel || !elemento) return;

        var campo = elemento.dataset.configCampo;
        if (!campo) return;

        var url = panel.dataset.configUrl || '/dashboard/configuracion/actualizar/';
        var valor = elemento.type === 'checkbox' ? (elemento.checked ? 'true' : 'false') : elemento.value;

        if (campo === 'descuento_efectivo_porcentaje') {
            var numero = parseInt(valor || '0', 10);
            if (Number.isNaN(numero)) numero = 0;
            numero = Math.max(0, Math.min(numero, 100));
            elemento.value = numero;
            valor = String(numero);
        }

        if (campo === 'hora_cierre' && !valor) {
            estadoConfig('Ingresá una hora válida.', 'error');
            return;
        }

        var valorAnterior = elemento.type === 'checkbox' ? !elemento.checked : elemento.defaultValue;
        var datos = new FormData();
        datos.append('campo', campo);
        datos.append('valor', valor);

        elemento.disabled = true;
        estadoConfig('Guardando...');

        try {
            var response = await fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': obtenerCsrfConfig(),
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: datos
            });

            var data = await response.json().catch(function () {
                return {status: 'error', mensaje: 'Respuesta inválida del servidor.'};
            });

            if (!response.ok || data.status !== 'ok') {
                throw new Error(data.mensaje || 'No se pudo guardar la configuración.');
            }

            if (elemento.type !== 'checkbox') {
                elemento.defaultValue = elemento.value;
            }

            if (campo === 'buffet_habilitado') {
                var boton = document.getElementById('btn-estado-global');
                if (boton) {
                    boton.classList.toggle('is-danger', elemento.checked);
                    boton.classList.toggle('is-success', !elemento.checked);
                    boton.textContent = elemento.checked ? '🔴 Pausar pedidos' : '🟢 Activar pedidos';
                }
            }

            if (campo === 'salon_habilitado') {
                document.querySelectorAll('[href$="/salon/"], [href*="/salon/"]').forEach(function (link) {
                    link.hidden = !elemento.checked;
                });
            }

            estadoConfig('Guardado ✓');
        } catch (error) {
            console.error(error);
            estadoConfig(error.message, 'error');

            if (elemento.type === 'checkbox') {
                elemento.checked = valorAnterior;
            } else {
                elemento.value = valorAnterior;
            }
        } finally {
            elemento.disabled = false;
        }
    };

    function ocultarCabeceraComandaSM() {
        var modal = document.getElementById('salon-comanda-modal') || document;

        modal.querySelectorAll(
            '#comanda-header-nuevo, .comanda-header-nuevo, ' +
            '.salon-pos__lista-head, .salon-pos__lista-head--fix, ' +
            '.salon-pos__lista-head--real, .salon-pos__lista-head--columnas-fijas, ' +
            '.salon-pos__tabla thead, #salon-comanda-modal thead'
        ).forEach(function (el) {
            if (el && el.parentNode) {
                el.parentNode.removeChild(el);
            }
        });
    }

    function productoCoincidePuesto(producto, puestoActivo) {
        if (!puestoActivo || puestoActivo === 'todos') return true;

        var puestos = String(producto.dataset.puestos || '')
            .split(',')
            .map(function (x) { return String(x).trim(); })
            .filter(Boolean);

        if (puestos.indexOf(String(puestoActivo)) !== -1) return true;

        return normalizar(producto.textContent).indexOf(normalizar(puestoActivo)) !== -1;
    }

    function obtenerPuestoActivo() {
        var btn =
            document.querySelector('.menu-admin-filtro.is-active') ||
            document.querySelector('.menu-admin-filtro.active') ||
            document.querySelector('.btn-filtro-menu.is-active') ||
            document.querySelector('.btn-filtro-menu.active');

        if (!btn) return 'todos';
        return String(btn.dataset.puesto || btn.getAttribute('data-puesto') || btn.textContent || 'todos').trim();
    }

    function aplicarFiltroMenuSM() {
        var input =
            document.getElementById('buscador-menu-admin') ||
            document.querySelector('.menu-admin-buscador input') ||
            document.querySelector('#tab-menu input[type="search"]') ||
            document.querySelector('input[placeholder*="Buscar"]');

        var texto = normalizar(input ? input.value : '');
        var puestoActivo = obtenerPuestoActivo();
        var totalVisibles = 0;

        document.querySelectorAll('.categoria-menu, .menu-admin-categoria').forEach(function (categoria) {
            var visiblesCategoria = 0;

            categoria.querySelectorAll('.fila-producto-menu, .menu-admin-producto').forEach(function (producto) {
                var busqueda = normalizar(producto.dataset.busqueda || producto.getAttribute('data-busqueda') || producto.textContent);
                var visible = (!texto || busqueda.indexOf(texto) !== -1) && productoCoincidePuesto(producto, puestoActivo);

                producto.hidden = !visible;

                if (visible) {
                    producto.style.removeProperty('display');
                    visiblesCategoria += 1;
                    totalVisibles += 1;
                } else {
                    producto.style.setProperty('display', 'none', 'important');
                }
            });

            categoria.hidden = visiblesCategoria === 0;
            if (visiblesCategoria === 0) {
                categoria.style.setProperty('display', 'none', 'important');
            } else {
                categoria.style.removeProperty('display');
                if (texto && categoria.tagName && categoria.tagName.toLowerCase() === 'details') {
                    categoria.open = true;
                }
            }

            var cantidad = categoria.querySelector('.menu-admin-categoria__cantidad');
            if (cantidad) {
                cantidad.textContent = visiblesCategoria + ' producto' + (visiblesCategoria === 1 ? '' : 's');
            }
        });

        var sinResultados = document.getElementById('menu-admin-sin-resultados');
        if (sinResultados) {
            sinResultados.hidden = totalVisibles > 0;
            sinResultados.style.setProperty('display', totalVisibles > 0 ? 'none' : 'block', 'important');
        }
    }

    window.filtrarMenu = function (puesto, boton) {
        document.querySelectorAll('.menu-admin-filtro, .btn-filtro-menu').forEach(function (btn) {
            btn.classList.remove('is-active', 'active');
        });

        if (boton) {
            boton.classList.add('is-active', 'active');
            boton.dataset.puesto = puesto || 'todos';
        }

        aplicarFiltroMenuSM();
    };

    function iniciarSistemaSMFinal() {
        ocultarCabeceraComandaSM();
        aplicarFiltroMenuSM();

        document.querySelectorAll('.config-sistema [data-config-campo]').forEach(function (campo) {
            if (campo.dataset.configReady === '1') return;
            campo.dataset.configReady = '1';
            campo.addEventListener('change', function () {
                window.guardarConfiguracion(campo);
            });
        });

        var input =
            document.getElementById('buscador-menu-admin') ||
            document.querySelector('.menu-admin-buscador input') ||
            document.querySelector('#tab-menu input[type="search"]') ||
            document.querySelector('input[placeholder*="Buscar"]');

        if (input && input.dataset.filtroSistemaSMFinal !== '1') {
            input.dataset.filtroSistemaSMFinal = '1';
            input.addEventListener('input', aplicarFiltroMenuSM);
            input.addEventListener('keyup', aplicarFiltroMenuSM);
            input.addEventListener('search', aplicarFiltroMenuSM);
            input.addEventListener('change', aplicarFiltroMenuSM);
        }

        var modal = document.getElementById('salon-comanda-modal') || document.body;
        if (modal && modal.dataset.sinCabeceraComandaSMFinal !== '1') {
            modal.dataset.sinCabeceraComandaSMFinal = '1';
            new MutationObserver(function () {
                window.requestAnimationFrame(ocultarCabeceraComandaSM);
                window.setTimeout(ocultarCabeceraComandaSM, 80);
            }).observe(modal, {
                childList: true,
                subtree: true,
                characterData: true
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarSistemaSMFinal);
    } else {
        iniciarSistemaSMFinal();
    }

    window.addEventListener('load', iniciarSistemaSMFinal);
    [100, 300, 700, 1400, 2600].forEach(function (t) {
        window.setTimeout(iniciarSistemaSMFinal, t);
    });
})();



// ==========================================================================

(function () {
    function iniciarSwitchConfigRobusto() {
        document.querySelectorAll('.config-switch').forEach(function (switchVisual) {
            if (switchVisual.dataset.switchRobusto === '1') return;
            switchVisual.dataset.switchRobusto = '1';

            switchVisual.addEventListener('click', function (event) {
                var label = switchVisual.closest('label');
                var input = label ? label.querySelector('input[type="checkbox"][data-config-campo]') : null;

                if (!input) {
                    input = switchVisual.previousElementSibling;
                }

                if (!input || input.disabled || !input.dataset || !input.dataset.configCampo) {
                    return;
                }

                event.preventDefault();
                event.stopPropagation();

                input.checked = !input.checked;

                if (typeof window.guardarConfiguracion === 'function') {
                    window.guardarConfiguracion(input);
                } else {
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarSwitchConfigRobusto);
    } else {
        iniciarSwitchConfigRobusto();
    }

    window.addEventListener('load', iniciarSwitchConfigRobusto);
})();


// ==========================================================================
// SISTEMA SM V89 - REFRESCAR CUENTAS POR MESA
// ==========================================================================

(function () {
    function refrescarMesasCuandoCorresponde() {
        const tabMesas = document.getElementById('tab-mesas');
        if (!tabMesas) return;

        const visible = tabMesas.style.display !== 'none' && !tabMesas.hidden;

        if (visible && typeof window.renderizarMesas === 'function') {
            window.setTimeout(window.renderizarMesas, 80);
            window.setTimeout(window.renderizarMesas, 300);
        }
    }

    document.addEventListener('click', function (event) {
        const boton = event.target.closest('[onclick*="mesas"], #btn-tab-mesas');
        if (boton) {
            window.setTimeout(refrescarMesasCuandoCorresponde, 100);
            window.setTimeout(refrescarMesasCuandoCorresponde, 400);
        }
    });

    window.addEventListener('load', function () {
        window.setTimeout(refrescarMesasCuandoCorresponde, 300);
    });
})();


// ==========================================================================
// SISTEMA SM V91 - GRILLA SALÓN ROBUSTA + TICKET PARCIAL
// ==========================================================================

(function () {
    function refrescarGrillaSalon() {
        var wrap = document.querySelector('.salon-pos__tabla-wrap');
        var lista = document.getElementById('lista-comanda');
        var header = document.getElementById('salon-pos-grilla-header');

        if (!wrap || !lista) {
            return;
        }

        var hayProductos = lista.querySelectorAll('.salon-pos__fila-pos').length > 0;

        wrap.classList.toggle('has-products', hayProductos);
        wrap.classList.toggle('is-empty', !hayProductos);

        if (header) {
            header.style.setProperty('display', hayProductos ? 'grid' : 'none', 'important');
        }
    }

    function iniciarGrillaSalonV91() {
        refrescarGrillaSalon();

        var lista = document.getElementById('lista-comanda');
        if (lista && lista.dataset.grillaV91 !== '1') {
            lista.dataset.grillaV91 = '1';

            new MutationObserver(function () {
                window.requestAnimationFrame(refrescarGrillaSalon);
                window.setTimeout(refrescarGrillaSalon, 80);
            }).observe(lista, {
                childList: true,
                subtree: true,
                characterData: true
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarGrillaSalonV91);
    } else {
        iniciarGrillaSalonV91();
    }

    window.addEventListener('load', iniciarGrillaSalonV91);

    document.addEventListener('click', function () {
        window.setTimeout(refrescarGrillaSalon, 60);
        window.setTimeout(refrescarGrillaSalon, 180);
    });

    document.addEventListener('input', function () {
        window.setTimeout(refrescarGrillaSalon, 80);
    });
})();


// ==========================================================================
// SISTEMA SM V93 - CONFIGURACIÓN ROBUSTA
// Guarda switches de Configuración y recarga para reflejar el cambio real.
// ==========================================================================

(function () {
    function obtenerCsrfConfigV93() {
        var input = document.querySelector('#config-csrf-form input[name="csrfmiddlewaretoken"]');
        if (input && input.value) {
            return input.value;
        }

        var cookie = document.cookie.split(';').map(function (c) { return c.trim(); }).find(function (c) {
            return c.indexOf('csrftoken=') === 0;
        });

        return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : '';
    }

    function estadoConfigV93(mensaje, tipo) {
        var estado = document.getElementById('config-estado-guardado');
        if (!estado) return;

        estado.textContent = mensaje || '';
        estado.classList.toggle('is-error', tipo === 'error');

        if (mensaje && tipo !== 'error') {
            window.clearTimeout(estado.dataset.timer);
            estado.dataset.timer = window.setTimeout(function () {
                estado.textContent = '';
            }, 2600);
        }
    }

    window.guardarConfiguracion = async function guardarConfiguracion(elemento) {
        var panel = document.querySelector('.config-sistema');
        if (!panel || !elemento) return;

        var campo = elemento.dataset.configCampo;
        if (!campo) return;

        var url = panel.dataset.configUrl || '/dashboard/configuracion/actualizar/';
        var valor = elemento.type === 'checkbox' ? (elemento.checked ? 'true' : 'false') : elemento.value;
        var valorAnterior = elemento.type === 'checkbox' ? !elemento.checked : elemento.defaultValue;

        if (campo === 'descuento_efectivo_porcentaje') {
            var numero = parseInt(valor || '0', 10);
            if (Number.isNaN(numero)) numero = 0;
            numero = Math.max(0, Math.min(numero, 100));
            elemento.value = numero;
            valor = String(numero);
        }

        if (campo === 'hora_cierre' && !valor) {
            estadoConfigV93('Ingresá una hora válida.', 'error');
            return;
        }

        var datos = new FormData();
        datos.append('campo', campo);
        datos.append('valor', valor);

        elemento.disabled = true;
        estadoConfigV93('Guardando...');

        try {
            var response = await fetch(url, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'X-CSRFToken': obtenerCsrfConfigV93(),
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: datos
            });

            var data = await response.json().catch(function () {
                return {status: 'error', mensaje: 'Respuesta inválida del servidor.'};
            });

            if (!response.ok || data.status !== 'ok') {
                throw new Error(data.mensaje || 'No se pudo guardar la configuración.');
            }

            if (elemento.type !== 'checkbox') {
                elemento.defaultValue = elemento.value;
            }

            estadoConfigV93('Guardado ✓');

            // Recargamos para que el panel, menú público y banners tomen el estado real.
            window.setTimeout(function () {
                window.location.reload();
            }, 550);

        } catch (error) {
            console.error(error);
            estadoConfigV93(error.message || 'No se pudo guardar.', 'error');

            if (elemento.type === 'checkbox') {
                elemento.checked = valorAnterior;
            } else {
                elemento.value = valorAnterior;
            }

            window.alert(error.message || 'No se pudo guardar la configuración.');
        } finally {
            elemento.disabled = false;
        }
    };

    function inputDeSwitch(switchVisual) {
        if (!switchVisual) return null;

        var label = switchVisual.closest('label');
        var input = label ? label.querySelector('input[type="checkbox"][data-config-campo]') : null;

        if (!input) {
            input = switchVisual.previousElementSibling;
        }

        if (!input || !input.dataset || !input.dataset.configCampo) {
            return null;
        }

        return input;
    }

    function iniciarConfigV93() {
        var panel = document.querySelector('.config-sistema');
        if (!panel || panel.dataset.configV93 === '1') return;

        panel.dataset.configV93 = '1';

        // Click sobre la perilla visual: manejamos nosotros, antes del label.
        panel.addEventListener('click', function (event) {
            var switchVisual = event.target.closest('.config-switch');
            if (!switchVisual || !panel.contains(switchVisual)) return;

            var input = inputDeSwitch(switchVisual);
            if (!input || input.disabled) return;

            event.preventDefault();
            event.stopPropagation();
            if (typeof event.stopImmediatePropagation === 'function') {
                event.stopImmediatePropagation();
            }

            input.checked = !input.checked;
            window.guardarConfiguracion(input);
        }, true);

        // Cambios sobre input real / time / number.
        panel.querySelectorAll('[data-config-campo]').forEach(function (campo) {
            if (campo.dataset.configV93Ready === '1') return;
            campo.dataset.configV93Ready = '1';

            campo.addEventListener('change', function () {
                window.guardarConfiguracion(campo);
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarConfigV93);
    } else {
        iniciarConfigV93();
    }

    window.addEventListener('load', iniciarConfigV93);
})();


// ==========================================================================
// SISTEMA SM V97 - CONFIG REAL + POPUP MULTI IMAGEN
// ==========================================================================

(function () {
    function csrfV97() {
        var input = document.querySelector('#config-csrf-form input[name="csrfmiddlewaretoken"]');
        if (input && input.value) return input.value;

        var cookie = document.cookie.split(';').map(function (c) { return c.trim(); }).find(function (c) {
            return c.indexOf('csrftoken=') === 0;
        });

        return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : '';
    }

    function estadoV97(mensaje, tipo) {
        var estado = document.getElementById('config-estado-guardado');
        if (!estado) return;

        estado.textContent = mensaje || '';
        estado.classList.toggle('is-error', tipo === 'error');
    }

    async function guardarConfigV97(elemento) {
        var panel = document.querySelector('.config-sistema');
        if (!panel || !elemento || elemento.dataset.guardandoV97 === '1') return;

        var campo = elemento.dataset.configCampo;
        if (!campo) return;

        var url = panel.dataset.configUrl || '/dashboard/configuracion/actualizar/';
        var valor = elemento.type === 'checkbox' ? (elemento.checked ? 'true' : 'false') : elemento.value;
        var valorAnterior = elemento.type === 'checkbox' ? !elemento.checked : elemento.defaultValue;

        if (campo === 'descuento_efectivo_porcentaje') {
            var numero = parseInt(valor || '0', 10);
            if (Number.isNaN(numero)) numero = 0;
            numero = Math.max(0, Math.min(numero, 100));
            elemento.value = numero;
            valor = String(numero);
        }

        if (campo === 'hora_cierre' && !valor) {
            estadoV97('Ingresá una hora válida.', 'error');
            return;
        }

        var datos = new FormData();
        datos.append('campo', campo);
        datos.append('valor', valor);

        elemento.dataset.guardandoV97 = '1';
        elemento.disabled = true;
        estadoV97('Guardando...');

        try {
            var response = await fetch(url, {
                method: 'POST',
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {
                    'X-CSRFToken': csrfV97(),
                    'X-Requested-With': 'XMLHttpRequest',
                    'Cache-Control': 'no-cache'
                },
                body: datos
            });

            var data = await response.json().catch(function () {
                return {status: 'error', mensaje: 'Respuesta inválida del servidor.'};
            });

            if (!response.ok || data.status !== 'ok') {
                throw new Error(data.mensaje || 'No se pudo guardar la configuración.');
            }

            if (Object.prototype.hasOwnProperty.call(data, campo)) {
                if (elemento.type === 'checkbox') {
                    elemento.checked = Boolean(data[campo]);
                } else {
                    elemento.value = data[campo];
                    elemento.defaultValue = data[campo];
                }
            }

            estadoV97('Guardado ✓');

            window.setTimeout(function () {
                window.location.reload();
            }, 450);

        } catch (error) {
            console.error(error);
            if (elemento.type === 'checkbox') {
                elemento.checked = valorAnterior;
            } else {
                elemento.value = valorAnterior;
            }
            estadoV97(error.message || 'No se pudo guardar.', 'error');
            window.alert(error.message || 'No se pudo guardar la configuración.');
        } finally {
            elemento.disabled = false;
            delete elemento.dataset.guardandoV97;
        }
    }

    window.guardarConfiguracion = guardarConfigV97;

    function inputDesdeSwitchV97(switchVisual) {
        var label = switchVisual ? switchVisual.closest('label') : null;
        var input = label ? label.querySelector('input[type="checkbox"][data-config-campo]') : null;

        if (!input && switchVisual) {
            input = switchVisual.previousElementSibling;
        }

        return input && input.dataset && input.dataset.configCampo ? input : null;
    }

    document.addEventListener('click', function (event) {
        var panel = document.querySelector('.config-sistema');
        if (!panel) return;

        var switchVisual = event.target.closest('.config-switch');
        if (!switchVisual || !panel.contains(switchVisual)) return;

        var input = inputDesdeSwitchV97(switchVisual);
        if (!input || input.disabled) return;

        event.preventDefault();
        event.stopPropagation();
        if (event.stopImmediatePropagation) event.stopImmediatePropagation();

        input.checked = !input.checked;
        guardarConfigV97(input);
    }, true);

    document.addEventListener('change', function (event) {
        var campo = event.target.closest && event.target.closest('.config-sistema [data-config-campo]');
        if (!campo) return;

        event.stopPropagation();
        if (event.stopImmediatePropagation) event.stopImmediatePropagation();

        guardarConfigV97(campo);
    }, true);
})();

(function () {
    function iniciarPopupCarouselV97() {
        var modal = document.getElementById('modal-bienvenida-menu');
        if (!modal || modal.dataset.carouselV97 === '1') return;

        modal.dataset.carouselV97 = '1';

        var slides = Array.prototype.slice.call(modal.querySelectorAll('.bienvenida-popup-slide'));
        var dots = Array.prototype.slice.call(modal.querySelectorAll('.bienvenida-popup-dot'));
        var btnPrev = modal.querySelector('[data-popup-prev]');
        var btnNext = modal.querySelector('[data-popup-next]');
        var index = 0;

        function mostrar(n) {
            if (!slides.length) return;

            index = (n + slides.length) % slides.length;

            slides.forEach(function (slide, i) {
                slide.classList.toggle('is-active', i === index);
            });

            dots.forEach(function (dot, i) {
                dot.classList.toggle('is-active', i === index);
            });
        }

        if (btnPrev) {
            btnPrev.addEventListener('click', function () {
                mostrar(index - 1);
            });
        }

        if (btnNext) {
            btnNext.addEventListener('click', function () {
                mostrar(index + 1);
            });
        }

        dots.forEach(function (dot, i) {
            dot.addEventListener('click', function () {
                mostrar(i);
            });
        });

        if (slides.length > 1) {
            window.setInterval(function () {
                if (modal.classList.contains('is-open') || modal.getAttribute('aria-hidden') === 'false') {
                    mostrar(index + 1);
                }
            }, 4200);
        }

        mostrar(0);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarPopupCarouselV97);
    } else {
        iniciarPopupCarouselV97();
    }

    window.addEventListener('load', iniciarPopupCarouselV97);
})();

