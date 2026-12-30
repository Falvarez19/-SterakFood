// Generado por generar_bundle_publico.py; no editar directamente.
// R24: escape text for HTML context; never use it in executable JS attributes.
function sfEscapeText(value) {
    return String(value == null ? '' : value).replace(/&/g,'&amp;')
        .replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}
// ==========================================================================
// # MÓDULO 0: PANTALLA DE CARGA MODERNA SAN MARTÍN
// ==========================================================================

document.addEventListener('DOMContentLoaded', function() {
    // No esperar fotos ni recursos externos para permitir trabajar.
    const preloader = document.getElementById('pantalla-carga');
    if (preloader) preloader.remove();
    document.body.classList.remove('bloquear-scroll');
});
// ==========================================================================
// # MÓDULO 1: GESTIÓN DEL CARRITO DE COMPRAS Y SESIÓN
// ==========================================================================

document.addEventListener("DOMContentLoaded", function() {
    const badge = document.getElementById('badge-contador');
    if (badge && !document.getElementById('sf-r25-menu-root')) {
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
    const puesto = document.getElementById('sf-menu-visual-config')?.dataset.puesto || parametros.get('puesto') || '';
    fetch(`/carrito/agregar/${productoId}/?puesto=${encodeURIComponent(puesto||'')}`, {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}})
        .then(respuesta => respuesta.json())
        .then(datos => {
            if(datos.status === 'ok') {
                document.getElementById('badge-contador').innerText = datos.total_items;
                if (document.getElementById('carrito-sidebar').classList.contains('abierto')) {
                    cargarDetalleCarrito();
                }
            } else {
                Swal.fire({icon: 'warning', text: datos.mensaje || 'No se pudo agregar el producto.'});
            }
        }).catch(() => Swal.fire({icon: 'error', text: 'No se pudo consultar la carta. Reintentá.'}));
}
let focoAntesDelCarrito;
function abrirCarrito() {
    const carrito = document.getElementById('carrito-sidebar');
    if (!carrito || carrito.classList.contains('abierto')) return;
    focoAntesDelCarrito = document.activeElement;
    carrito.inert = false;
    carrito.classList.add('abierto');
    carrito.querySelector('.btn-cerrar')?.focus({preventScroll: true});
    document.getElementById('carrito-overlay').classList.add('activo');
    cargarDetalleCarrito();
}
function cerrarCarrito() {
    const carrito = document.getElementById('carrito-sidebar');
    if (!carrito || !carrito.classList.contains('abierto')) return;
    carrito.classList.remove('abierto');
    document.getElementById('carrito-overlay').classList.remove('activo');
    carrito.inert = true;
    focoAntesDelCarrito?.focus({preventScroll: true});
    focoAntesDelCarrito = null;
}
document.addEventListener('keydown', (event) => {
    const carrito = document.querySelector('#carrito-sidebar.abierto');
    if (!carrito || document.querySelector('#modal-entrega.activo')) return;
    if (event.key === 'Escape') cerrarCarrito();
    if (event.key !== 'Tab') return;
    const controls = [...carrito.querySelectorAll('button:not(:disabled), a[href]')].filter(control => control.offsetWidth);
    const first = controls[0];
    const last = controls.at(-1);
    const outside = !carrito.contains(document.activeElement);
    if (event.shiftKey ? outside || document.activeElement === first : outside || document.activeElement === last) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
    }
});
function cargarDetalleCarrito() {
    const carrito = document.getElementById('carrito-sidebar');
    if (!carrito) return;
    fetch(carrito.dataset.suiFotos === '1' ? '/carrito/ver/?fotos=1' : '/carrito/ver/')
        .then(res => res.json())
        .then(datos => {
            carrito.dataset.revision = datos.revision || '';
            const moneda = new Intl.NumberFormat('es-AR',{style:'currency',currency:'ARS',maximumFractionDigits:2});
            const contenedor = document.getElementById('carrito-items');
            contenedor.innerHTML = '';
            if (datos.items.length === 0) {
                contenedor.innerHTML = '<p style="text-align:center; color:var(--texto-mutado); margin-top:20px;">Tu carrito está vacío.</p>';
                document.getElementById('carrito-precio-total').innerText = '0.00';
                if (datos.seguimiento_url) {
                    const seguimiento = document.createElement('a');
                    seguimiento.href = datos.seguimiento_url;
                    seguimiento.textContent = 'Ver mi último pedido';
                    contenedor.append(seguimiento);
                }
            } else {
                datos.items.forEach(item => {
                    const fila=document.createElement('div');
                    fila.className='item-carrito';
                    const info=document.createElement('div'); info.className='item-info';
                    const titulo=document.createElement('h4'); titulo.textContent=String(item.nombre_base || item.nombre || '');
                    const unitario=document.createElement('small'); unitario.className='sui-muted';
                    unitario.textContent=moneda.format(item.precio || 0) + ' c/u';
                    const detalles=document.createElement('small'); detalles.className='sui-muted';
                    detalles.textContent=(item.opciones || []).join(' · ');
                    if (item.foto) {
                        const foto = document.createElement('img');
                        foto.className = 'sui-cart-foto';
                        const origen = new URL(item.foto, location.href);
                        if (origen.origin === location.origin) {
                            foto.src = origen.href;
                            foto.alt = '';
                            foto.loading = 'lazy';
                            foto.width = 48;
                            foto.height = 48;
                            fila.append(foto);
                        }
                    }
                    const cantidad=document.createElement('div'); cantidad.className='control-cantidad';
                    const boton=(texto,clase,accion)=>{
                        const b=document.createElement('button'); b.type='button'; b.className=clase;
                        b.textContent=texto; b.addEventListener('click',accion); return b;
                    };
                    const numero=document.createElement('span'); numero.className='cantidad-numero';
                    numero.textContent=String(item.cantidad);
                    cantidad.append(boton('-','btn-cantidad',()=>restarItem(item.llave)),numero,
                                    boton('+','btn-cantidad',()=>sumarItem(item.llave)));
                    info.append(titulo,unitario);
                    if (detalles.textContent) info.append(detalles);
                    info.append(cantidad);
                    const acciones=document.createElement('div'); acciones.className='item-acciones';
                    const precio=document.createElement('span'); precio.className='item-precio';
                    precio.textContent=moneda.format(item.subtotal);
                    acciones.append(precio,boton('🗑️ Quitar','btn-eliminar',()=>eliminarItem(item.llave)));
                    fila.append(info,acciones); contenedor.append(fila);
                });
                document.getElementById('carrito-precio-total').innerText = parseFloat(datos.total_general).toFixed(2);
            }
        });
}
function sumarItem(llave) {
    fetch(`/carrito/sumar/${encodeURIComponent(llave)}/`, {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}}).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') {
            document.getElementById('badge-contador').innerText = datos.total_items;
            cargarDetalleCarrito();
        }
    });
}
function restarItem(llave) {
    fetch(`/carrito/restar/${encodeURIComponent(llave)}/`, {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}}).then(res => res.json()).then(datos => {
        if(datos.status === 'ok') {
            document.getElementById('badge-contador').innerText = datos.total_items;
            cargarDetalleCarrito();
        }
    });
}
function eliminarItem(llave) {
    fetch(`/carrito/eliminar/${encodeURIComponent(llave)}/`, {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}}).then(res => res.json()).then(datos => {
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
            fetch('/carrito/limpiar/', {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}}).then(res => res.json()).then(datos => {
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
    cerrarCarrito();
    document.getElementById('modal-entrega').classList.add('activo');
    document.body.style.overflow = 'hidden';
    toggleFormularioMesa();
}
function cerrarModalEntrega() {
    document.getElementById('modal-entrega').classList.remove('activo');
    document.body.style.overflow = 'auto';
}
function toggleFormularioMesa() {
    const opcionMesa = document.querySelector('input[name="tipo_entrega"]:checked');
    const pagoEfectivo = document.querySelector('input[name="tipo_pago"]:checked');
    const enMesa = opcionMesa?.value === 'mesa';
    const aDomicilio = opcionMesa?.value === 'domicilio';
    const formMesa = document.getElementById('form-mesa');
    const formTelefono = document.getElementById('form-telefono');
    const telefono = document.getElementById('telefono_cliente');
    const direccion = document.getElementById('sf-address');
    if (formMesa) formMesa.hidden = !enMesa;
    if (formTelefono) formTelefono.hidden = enMesa;
    if (direccion) direccion.hidden = !aDomicilio;
    if (telefono) {
        telefono.disabled = enMesa;
        telefono.required = !enMesa;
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
    const envio = aDomicilio ? Number(document.getElementById('form-checkout')?.dataset.fee || 0) : 0;
    const importeEnvio = document.getElementById('sf-envio-importe');
    if (importeEnvio) { importeEnvio.hidden = !aDomicilio; importeEnvio.textContent = 'Envío: $' + envio.toFixed(2); }
    totalFinal += envio;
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
    const telefonoCliente = tipoEntrega === 'mesa' ? '' : (telefonoInput?.value.trim() || '');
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
    if (tipoEntrega !== 'mesa' && telefonoCliente === '') {
        Swal.fire({
            icon: 'warning',
            title: 'Teléfono requerido',
            text: 'Ingresá un teléfono de contacto para tu pedido.',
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
    const checkoutSubmit = document.getElementById('sf-entrega-submit');
    const checkoutError = document.getElementById('sf-entrega-error');
    if (checkoutSubmit?.disabled) return;
    if (checkoutSubmit) checkoutSubmit.disabled = true;
    if (checkoutError) checkoutError.hidden = true;

    // Reservar la pestaña durante el gesto del cliente. Si el navegador la bloquea,
    // el mismo enlace queda disponible en el seguimiento.
    const qr = document.getElementById('form-checkout')?.dataset;
    const whatsapp = tipoPago === 'efectivo' && !qr?.qrMesa ? window.open('about:blank', '_blank') : null;
    if (whatsapp) whatsapp.opener = null;
    Swal.fire({
        target: '#modal-entrega',
        title: 'Guardando tu pedido…',
        imageUrl: document.getElementById('sf-menu-visual-config')?.dataset.carga || '/static/img/wok-seguimiento.gif',
        imageWidth: 120,
        showConfirmButton: false,
        allowOutsideClick: false,
        allowEscapeKey: false,
        background: 'var(--card-bg)',
        color: 'var(--text-color)'
    });
    const formData = new FormData();
    formData.append('nombre_cliente', nombreCliente);
    if (telefonoCliente) formData.append('telefono_cliente', telefonoCliente);
    formData.append('tipo_entrega', tipoEntrega);
    formData.append('numero_mesa', numeroMesa);
    if (qr?.qrMesa) {
        formData.append('qr_mesa', qr.qrMesa);
        formData.append('qr_cuenta', qr.qrCuenta);
    }
    formData.append('tipo_pago', tipoPago);
    formData.append('revision', document.getElementById('carrito-sidebar')?.dataset.revision || '');
    if (tipoEntrega === 'domicilio') {
        formData.append('direccion', document.getElementById('sf-direccion').value.trim());
        formData.append('piso_depto', document.getElementById('sf-piso').value.trim());
    }
    fetch('/procesar/', {
        method: 'POST',
        body: formData,
        headers: {'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': csrfToken},
        signal: AbortSignal.timeout(25000)
    })
    .then(async respuesta => {
        const datos = await respuesta.json();
        if (!respuesta.ok || datos.status !== 'ok') throw new Error(datos.mensaje || 'Revisá el carrito y volvé a intentar.');
        if (datos.tipo_pago === 'efectivo' && datos.whatsapp_url && !datos.whatsapp_texto_largo && whatsapp) {
            whatsapp.location.replace(datos.whatsapp_url);
        } else {
            whatsapp?.close();
        }
        if (datos.tipo_pago === 'mercadopago' && datos.mp_id && datos.estado === 'pendiente') {
            window.location.assign('https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=' + encodeURIComponent(datos.mp_id));
            return;
        }
        window.location.assign(datos.seguimiento_url);
    })
    .catch(error => {
        whatsapp?.close();
        const mensaje = error instanceof TypeError || error.name === 'TimeoutError' || error instanceof SyntaxError
            ? 'Revisá tu conexión y volvé a confirmar para recuperar el mismo pedido.'
            : error.message;
        Swal.close();
        if (checkoutError) {
            checkoutError.textContent = 'No pudimos confirmar el pedido. ' + mensaje;
            checkoutError.hidden = false;
        }
    })
    .finally(() => { if (checkoutSubmit) checkoutSubmit.disabled = false; });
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
    precioElement.innerText = tarjeta.closest('.menu-principal-moderno')
        ? '$' + new Intl.NumberFormat('es-AR', {minimumFractionDigits:0, maximumFractionDigits:2}).format(precioActual)
        : '$' + precioActual.toFixed(2);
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
                    // #CARTA_CONSULTA · Mostrar opciones sin controles de selección.
                    const consulta = document.getElementById('sf-qr-tema-meta')?.dataset.pedidos === '0';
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
                                    (consulta ? 'Ver ' + (attr.clave === 'variante' ? 'variantes' :
                                        attr.clave === 'adicional' ? 'adicionales' : attr.nombre.toLowerCase())
                                        : 'Elegí ' + attr.nombre)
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
                                            if (consulta) {
                                                const texto = document.createElement('div');
                                                texto.className = 'sf-opcion-consulta';
                                                texto.textContent = opcion.trim();
                                                grupo.appendChild(texto);
                                                return;
                                            }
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
                            (consulta ? 'Ver opciones ' : 'Personalizar ')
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
                                        (consulta ? 'Ver opciones ' : 'Personalizar ')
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
        document.getElementById('sf-menu-visual-config')?.dataset.puesto
        ||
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
    fetch(urlFinal, {method:'POST',headers:{'X-CSRFToken':obtenerCsrfDashboard()}})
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
                    if (boton.closest('dialog[open]')) boton.closest('dialog').close();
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
                    if (boton.closest('dialog[open]')) boton.closest('dialog').close();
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
                if (boton.closest('dialog[open]')) boton.closest('dialog').close();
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
        let tabURL = new URLSearchParams(window.location.search).get('tab');
        let tabGuardada = tabURL && document.getElementById('tab-' + tabURL) ? tabURL : (localStorage.getItem('tabDashboardActiva') || 'inicio');
        abrirTab(tabGuardada, document.getElementById('btn-tab-' + tabGuardada));
    }
});
function cambiarEstadoAjax(event, elemento, requiereConfirmacion = false) {
    event.preventDefault();
    if (elemento.getAttribute('aria-disabled') === 'true') return;
    if (requiereConfirmacion) {
        Swal.fire({
            title: elemento.dataset.rechazar ? '¿Rechazar este pedido?' : '¿Seguro que querés cancelar?',
            text: elemento.dataset.rechazar ? 'El cliente verá que el pedido fue rechazado.' : 'El pedido se marcará como cancelado.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonColor: '#dc3545',
            cancelButtonColor: '#6c757d',
            confirmButtonText: elemento.dataset.rechazar ? 'Sí, rechazar pedido' : 'Sí, cancelar pedido',
            background: 'var(--card-bg)',
            color: 'var(--text-color)'
        }).then((result) => {
            if (result.isConfirmed) procesarCambioEstado(elemento);
        });
    } else {
        procesarCambioEstado(elemento);
    }
}

async function procesarCambioEstado(elemento) {
    if (elemento.getAttribute('aria-disabled') === 'true') return;
    const textoOriginal = elemento.innerHTML;
    elemento.textContent = 'Guardando…';
    elemento.setAttribute('aria-disabled', 'true');
    try {
        const respuesta = await fetch(elemento.href, {
            method: 'POST',
            headers: {'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': obtenerCsrfDashboard()}
        }).catch(() => { throw new Error('No se pudo contactar al servidor. Revisá la conexión.'); });
        const datos = await respuesta.json().catch(() => null);
        if (!respuesta.ok || datos?.status !== 'ok') {
            const mensajes = {
                403: 'La sesión venció. Volvé a ingresar al panel.',
                404: 'El pedido ya no está disponible. Actualizá el panel.'
            };
            throw new Error(mensajes[respuesta.status] || datos?.mensaje || 'El servidor no pudo actualizar el pedido.');
        }
        window.location.reload();
    } catch (error) {
        elemento.innerHTML = textoOriginal;
        elemento.removeAttribute('aria-disabled');
        Swal.fire({icon: 'error', title: 'No se pudo actualizar el pedido', text: error.message,
            background: 'var(--card-bg)', color: 'var(--text-color)'});
    }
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
    fetch(el.href, {method:'POST', headers:{'X-Requested-With':'XMLHttpRequest','X-CSRFToken':obtenerCsrfDashboard()}}).then(res=>{if(!res.ok)throw new Error('Operación no autorizada o inválida');return res;})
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
        if (el.getAttribute('role') === 'switch') el.setAttribute('aria-checked', String(Boolean(data.disponible)));
        const editor = fila?.querySelector('.menu-admin-btn--editar');
        if (editor) editor.dataset.disponible = data.disponible ? '1' : '0';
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
        fetch(el.href, {method:'POST', headers:{'X-Requested-With':'XMLHttpRequest','X-CSRFToken':obtenerCsrfDashboard()}}).then(res=>{if(!res.ok)throw new Error('Operación no autorizada o inválida');return res;})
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
    fetch(el.href, {method:'POST', headers:{'X-Requested-With':'XMLHttpRequest','X-CSRFToken':obtenerCsrfDashboard()}}).then(res=>{if(!res.ok)throw new Error('Operación no autorizada o inválida');return res;})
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
const btnInstalarNav = document.getElementById('btn-instalar-nav');
window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    if (btnInstalarNav) btnInstalarNav.style.display = 'block';
});
btnInstalarNav?.addEventListener('click', async () => {
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
    if (deferredPrompt) {
        deferredPrompt.prompt();
        deferredPrompt = null;
        btnInstalarNav.style.display = 'inline-flex';
    } else if (isIOS) {
        // Safari/iOS no ofrece beforeinstallprompt.
        alert("Para instalar la aplicación: tocá Compartir y elegí 'Agregar a pantalla de inicio'.");
    } else {
        // En algunos navegadores el evento de instalación no está disponible.
        alert("Si tu navegador permite instalar esta web, abrí su menú (⋮ o ⋯) y elegí 'Instalar app' o 'Agregar a pantalla de inicio'.");
    }
});
window.addEventListener('appinstalled', () => { if (btnInstalarNav) btnInstalarNav.textContent = 'App instalada'; });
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
    select.tabIndex = -1;

    const picker = document.createElement('div');
    picker.className = 'categoria-picker';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'categoria-picker__trigger';
    trigger.innerHTML = '<span>Elegí una categoría</span><b aria-hidden="true">⌄</b>';
    trigger.firstChild.id = select.id + '-valor';
    const etiqueta = select.getAttribute('aria-labelledby');
    if (etiqueta) trigger.setAttribute('aria-labelledby', etiqueta + ' ' + trigger.firstChild.id);
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-controls', select.id + '-lista');

    const panel = document.createElement('div');
    panel.className = 'categoria-picker__panel';
    panel.id = select.id + '-lista';
    panel.hidden = true;

    const search = document.createElement('input');
    search.type = 'search';
    search.className = 'categoria-picker__search';
    search.placeholder = 'Buscar categoría...';
    search.setAttribute('aria-label', 'Buscar categoría');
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
            cerrarSelectoresCategoria();
            trigger.focus();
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

        cerrarSelectoresCategoria();
        panel.hidden = !abrir;
        picker.classList.toggle('is-open', abrir);
        trigger.setAttribute('aria-expanded', String(abrir));

        if (abrir) {
            search.value = '';
            items.forEach(item => item.hidden = false);
            search.focus();
        }
    });

    picker.addEventListener('click', event => event.stopPropagation());
    picker.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || panel.hidden) return;
        event.preventDefault();
        event.stopPropagation();
        cerrarSelectoresCategoria();
        trigger.focus();
    });
    picker.addEventListener('focusout', event => {
        if (!picker.contains(event.relatedTarget)) cerrarSelectoresCategoria();
    });
    select.addEventListener('invalid', event => {
        event.preventDefault();
        if (panel.hidden) trigger.click();
    });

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
        picker.querySelector('.categoria-picker__trigger')?.setAttribute('aria-expanded', 'false');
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

function actualizarTotalesCategorias(form) {
    form.querySelectorAll('.producto-categorias-mostrador details').forEach(grupo => {
        const total = grupo.querySelectorAll('input:checked').length;
        grupo.querySelector('[data-categorias-total]').textContent = total ? total + ' seleccionadas' : '';
    });
}

function cargarCategoriasMostrador(form, datos) {
    const seleccionadas = new Set((datos || '').split(','));
    form.querySelectorAll('.producto-categorias-mostrador details').forEach(grupo => {
        grupo.open = false;
        grupo.querySelectorAll('input[type="checkbox"]').forEach(input => {
            const puesto = input.name.split('_').at(-1);
            input.checked = seleccionadas.has(puesto + ':' + input.value);
        });
    });
    actualizarTotalesCategorias(form);
}

function abrirEditorProducto(boton) {
    const modal = document.getElementById('modal-editor-producto');
    const form = document.getElementById('form-editor-producto');
    if (!modal || !form || !boton) return;

    form.action = boton.dataset.url || '';
    form.dataset.modo = 'editar';
    document.getElementById('editor-producto-titulo').textContent = 'Editar producto';
    const botonGuardarEditor = document.getElementById('btn-guardar-editor-producto');
    if (botonGuardarEditor) botonGuardarEditor.textContent = 'Guardar cambios';
    const seguir = document.getElementById('sf175c3-guardar-seguir'); if (seguir) seguir.hidden = true;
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

    cargarCategoriasMostrador(form, boton.dataset.categoriasMostrador);
    const inputImagen = document.getElementById('editor-imagen');
    if (inputImagen) inputImagen.value = '';
    actualizarPreviewEditorProducto(boton.dataset.imagen || '');
    actualizarAvisoCategoriaSalon();

    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.classList.add('menu-editor-abierto');

    const nombre = document.getElementById('editor-nombre');
    nombre.focus();
    nombre.select();
}

function cerrarEditorProducto() {
    const modal = document.getElementById('modal-editor-producto');
    if (!modal) return;
    cerrarSelectoresCategoria();
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('menu-editor-abierto');
}

// v161: actualizá solo los productos en el panel; la pestaña y la búsqueda permanecen intactas.
async function refrescarListadoMenuSinRecargar() {
    const listado = document.getElementById('menu-admin-categorias');
    if (!listado) return;
    const abiertos = new Set(Array.from(listado.querySelectorAll('details[open] .menu-admin-categoria__titulo'))
        .map(el => el.textContent.trim()));
    const menuURL = document.getElementById('sf-menu-admin-ventana') ? window.location.pathname + window.location.search : '/dashboard/?tab=menu';
    const respuesta = await fetch(menuURL, {
        credentials: 'same-origin', cache: 'no-store', headers: {'X-Requested-With': 'XMLHttpRequest'}
    });
    if (!respuesta.ok) throw new Error('No se pudo actualizar la lista visual de productos.');
    const documento = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
    const nuevo = documento.getElementById('menu-admin-categorias');
    if (!nuevo) throw new Error('No se pudo recuperar el menú; quizás venció tu sesión.');
    const scroll = {x: window.scrollX, y: window.scrollY};
    listado.replaceChildren(...Array.from(nuevo.children).map(el => document.importNode(el, true)));
    listado.querySelectorAll('details').forEach(details => {
        const titulo = details.querySelector('.menu-admin-categoria__titulo');
        details.open = !!(titulo && abiertos.has(titulo.textContent.trim()));
    });
    // Se vuelven a aplicar filtros y búsqueda, sin tocar inputs ni navegación.
    if (typeof aplicarFiltrosMenuAdmin === 'function') aplicarFiltrosMenuAdmin();
    if (typeof window.filtrarMenu === 'function') {
        const activo = document.querySelector('.menu-admin-filtro.is-active');
        if (activo) window.filtrarMenu(activo.dataset.puesto || 'todos', activo);
    }
    window.scrollTo(scroll.x, scroll.y);
}
function mensajeMenuGuardado(mensaje, icono) {
    if (window.Swal) Swal.fire({toast:true,position:'top-end',icon: icono || 'success',title:mensaje,
        timer:2600,showConfirmButton:false,background:'var(--card-bg)',color:'var(--text-color)'});
}
function abrirNuevoProducto() {
    const form = document.getElementById('form-editor-producto');
    const modal = document.getElementById('modal-editor-producto');
    const boton = document.querySelector('[data-url-nuevo]');
    if (!form || !modal || !boton) return;
    form.reset();
    cargarCategoriasMostrador(form);
    sincronizarSelectorCategoria(document.getElementById('editor-categoria'));
    form.action = boton.dataset.urlNuevo;
    form.dataset.modo = 'nuevo';
    document.getElementById('editor-producto-titulo').textContent = 'Agregar producto';
    const guardar = document.getElementById('btn-guardar-editor-producto');
    if (guardar) guardar.textContent = 'Guardar';
    const seguir = document.getElementById('sf175c3-guardar-seguir'); if (seguir) seguir.hidden = false;
    document.querySelectorAll('#editor-puntos-venta input[name="puntos_venta"]').forEach(el => {el.checked = false;});
    const imagen = document.getElementById('editor-imagen');
    if (imagen) imagen.value = '';
    actualizarPreviewEditorProducto('');
    actualizarAvisoCategoriaSalon();
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden','false');
    document.body.classList.add('menu-editor-abierto');
    document.getElementById('editor-nombre')?.focus();
}

function guardarEditorProducto(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const boton = document.getElementById('btn-guardar-editor-producto');
    const seguir = document.getElementById('sf175c3-guardar-seguir');
    const continuar = event.submitter === seguir;
    if (boton?.disabled) return;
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
        boton.innerHTML = 'Guardando...';
        if (seguir) seguir.disabled = true;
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
    .then(async (datos) => {
        localStorage.setItem('tabDashboardActiva', 'menu');
        let aviso = 'Producto guardado. Seguís en el mismo lugar.';
        try {
            await refrescarListadoMenuSinRecargar();
        } catch(error) {
            // El POST ya fue exitoso: no pedir reenvío ni informar falso fallo de guardado.
            aviso = 'Guardado. No se pudo actualizar la lista; revisala después.';
        }
        if (form.dataset.modo === 'nuevo' && continuar) {
            form.reset();
            cargarCategoriasMostrador(form);
            sincronizarSelectorCategoria(document.getElementById('editor-categoria'));
            document.getElementById('editor-imagen').value = '';
            actualizarPreviewEditorProducto('');
            actualizarAvisoCategoriaSalon();
            document.getElementById('editor-nombre').focus({preventScroll:true});
        } else { cerrarEditorProducto(); }
        mensajeMenuGuardado(aviso, 'success');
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
        if (seguir) seguir.disabled = false;
    });
}

document.addEventListener('DOMContentLoaded', function() {
    const preview = document.getElementById('sf175c3-image-preview');
    const archivo = document.querySelector('.sf175c3-product-page input[type=file][name=imagen]');
    if (preview && archivo) { let url; const original = preview.getAttribute('src'); archivo.addEventListener('change', () => { if (url) URL.revokeObjectURL(url); url = archivo.files?.[0] ? URL.createObjectURL(archivo.files[0]) : null; if (url || original) { preview.src = url || original; preview.hidden = false; } else { preview.removeAttribute('src'); preview.hidden = true; } }); window.addEventListener('pagehide', () => { if (url) URL.revokeObjectURL(url); }); }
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

    document.querySelectorAll('.producto-categorias-mostrador').forEach(grupo => {
        grupo.addEventListener('change', () => actualizarTotalesCategorias(grupo.closest('form')));
    });
    const formEditor = document.getElementById('form-editor-producto');
    if (formEditor) {
        formEditor.addEventListener('submit', guardarEditorProducto);
    }

    document.addEventListener('keydown', function(event) {
        if (event.key === 'Escape') {
            const modal = document.getElementById('modal-editor-producto');
            if (modal && modal.classList.contains('is-open')) {
                event.preventDefault();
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

// STERAK_R16_APARIENCIA: el tema se fija en el servidor, no en localStorage.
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
                                    <span>${sfEscapeText(p.nombre)}</span> <strong>x${p.cantidad}</strong>
                                </div>`;
                            });
                        } else { htmlProductos = '<span style="color: var(--texto-mutado); font-size: 0.85rem;">Sin productos vendidos.</span>'; }
                        htmlMostradores += `
                        <details class="panel-accordion" style="margin-bottom: 12px; border: 1px solid var(--borde); background: var(--bg-color); border-radius: 8px;">
                            <summary style="padding: 12px 15px; font-size: 1.05rem; border-left: 4px solid var(--dorado-sanmartin); background: transparent; cursor: pointer;">
                                <div style="display: flex; justify-content: space-between; width: 100%; align-items: center; padding-right: 10px;">
                                    <span style="font-weight: 800;">🏪 ${sfEscapeText(m.nombre)}</span>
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
async function confirmarCierreYLimpiar(boton, alTerminar) {
    if (!boton || boton.disabled) return;
    boton.disabled = true;
    const aviso = boton.hasAttribute('data-solo-local')
        ? 'Se archivarán las ventas finalizadas de esta computadora.'
        : 'Se archivarán las ventas finalizadas de todas las cajas.';
    try {
        const confirmado = typeof Swal !== 'undefined'
            ? (await Swal.fire({
                title: 'Borrar historial',
                text: aviso,
                icon: 'warning',
                showCancelButton: true,
                focusCancel: true,
                confirmButtonColor: 'var(--error)',
                confirmButtonText: '¿Seguro?',
                cancelButtonText: 'Cancelar',
                background: 'var(--card-bg)',
                color: 'var(--text-color)'
            })).isConfirmed
            : window.confirm('¿Seguro?\n' + aviso);
        if (!confirmado) return;
        try {
            await window.smSolicitarReinicioHistorial(boton.dataset.resetUrl);
        } catch (error) {
            const mensaje = error.message || 'No se pudo confirmar el cierre. Revisá el historial antes de reintentar.';
            if (typeof Swal !== 'undefined') await Swal.fire({title: 'No se confirmó el cierre', text: mensaje, icon: 'error'});
            else window.alert(mensaje);
            return;
        }
        if (alTerminar) alTerminar();
        else window.location.reload();
    } finally {
        boton.disabled = false;
    }
}
// ==========================================================================
// # MÓDULO 8: LÓGICA DE MESAS (AGRUPACIÓN MÁGICA Y SEGURA)
// ==========================================================================


function renderizarMesas() {
    const grid = document.getElementById('grid-mesas');
    if (!grid) return;

    let mesas = Object.create(null);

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
        if (!/^[0-9]{1,3}$/.test(mesa) || Number(mesa)<1 || Number(mesa)>200) return;
        const data = mesas[mesa];
        if (!Number.isFinite(data.total) || !data.pedidos.every(id=>/^[0-9]+$/.test(String(id)))) return;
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
                <div class="mesa-mozo">🧑‍🍳 ${sfEscapeText(mozoMesa)}</div>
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
                if (!fila) return Promise.reject(new Error('Pedido no encontrado; recargá el panel.'));
                const aTag = fila.querySelector('td:last-child a');
                if (!aTag) return Promise.reject(new Error('El pedido no admite esta operación.'));
                let baseHref = aTag.getAttribute('href');
                let parts = baseHref.split('/');
                parts[parts.length - 2] = 'entregado';
                const finalUrl = parts.join('/');
                return fetch(finalUrl, {method:'POST', headers:{'X-Requested-With':'XMLHttpRequest','X-CSRFToken':obtenerCsrfDashboard()}})
                    .then(res => {if(!res.ok) throw new Error('No se confirmó el pedido'); return res.json();})
                    .then(data => {
                        if(data.status !== 'ok') throw new Error('No se confirmó el pedido');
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
            }).catch(() => {
                Swal.fire({icon:'warning',title:'Cierre no confirmado completamente',
                    text:'Revisá los pedidos en el panel antes de reintentar. Algunos podrían haber sido confirmados.'});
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
    if (input && input.value) return input.value;
    const cookie = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return cookie ? decodeURIComponent(cookie[1]) : '';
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
        // El catálogo público no necesita observar mutaciones ni filtros del POS.
        if (document.body?.dataset.sfScope === 'publico') return;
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
// SISTEMA SM V107 - POPUP SECUENCIAL CON X
// X = siguiente imagen. En la última X, cierra el popup.
// ==========================================================================

(function () {
    function iniciarPopupSecuencialSM() {
        var modal = document.getElementById('modal-bienvenida-menu');

        if (!modal || modal.dataset.popupSecuencialV107 === '1') {
            return;
        }

        modal.dataset.popupSecuencialV107 = '1';

        var slides = Array.prototype.slice.call(
            modal.querySelectorAll('.bienvenida-popup-slide')
        );
        var dots = Array.prototype.slice.call(
            modal.querySelectorAll('.bienvenida-popup-dot')
        );
        var btnPrev = modal.querySelector('[data-popup-prev]');
        var btnNext = modal.querySelector('[data-popup-next]');
        var botonCerrar = document.getElementById('btn-cerrar-bienvenida-menu');
        var index = 0;

        function mostrar(n) {
            if (!slides.length) {
                return;
            }

            index = Math.max(0, Math.min(n, slides.length - 1));

            slides.forEach(function (slide, i) {
                slide.classList.toggle('is-active', i === index);
            });

            dots.forEach(function (dot, i) {
                dot.classList.toggle('is-active', i === index);
            });
        }

        function cerrarModal() {
            modal.classList.remove('is-open');
            modal.setAttribute('aria-hidden', 'true');
            document.body.classList.remove('bienvenida-menu-abierta');
        }

        if (btnPrev) {
            btnPrev.addEventListener('click', function (event) {
                event.preventDefault();
                mostrar(index - 1);
            });
        }

        if (btnNext) {
            btnNext.addEventListener('click', function (event) {
                event.preventDefault();

                if (index < slides.length - 1) {
                    mostrar(index + 1);
                } else {
                    mostrar(0);
                }
            });
        }

        dots.forEach(function (dot, i) {
            dot.addEventListener('click', function (event) {
                event.preventDefault();
                mostrar(i);
            });
        });

        if (botonCerrar) {
            botonCerrar.addEventListener('click', function (event) {
                // Frenamos el cierre viejo para que la X primero pase al siguiente popup.
                event.preventDefault();
                event.stopPropagation();
                if (event.stopImmediatePropagation) {
                    event.stopImmediatePropagation();
                }

                if (slides.length > 1 && index < slides.length - 1) {
                    mostrar(index + 1);
                    return;
                }

                cerrarModal();
            }, true);
        }

        // Siempre arranca en la primera imagen cuando se abre.
        var observer = new MutationObserver(function () {
            if (modal.classList.contains('is-open')) {
                mostrar(0);
            }
        });

        observer.observe(modal, {
            attributes: true,
            attributeFilter: ['class']
        });

        mostrar(0);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarPopupSecuencialSM);
    } else {
        iniciarPopupSecuencialSM();
    }

    window.addEventListener('load', iniciarPopupSecuencialSM);
})();

// ==========================================================================
// SISTEMA SM V97 - PRECIO RÁPIDO ROBUSTO
// ==========================================================================
(function () {
    function iniciarPrecioRapidoV97() {
        document.querySelectorAll('.menu-admin-precio-form').forEach(function (form) {
            if (form.dataset.precioRapidoV97 === '1') return;
            form.dataset.precioRapidoV97 = '1';

            form.addEventListener('submit', function (event) {
                if (typeof window.editarPrecioAjax === 'function') {
                    window.editarPrecioAjax(event, form);
                }
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarPrecioRapidoV97);
    } else {
        iniciarPrecioRapidoV97();
    }

    window.addEventListener('load', iniciarPrecioRapidoV97);
})();



// SAN MARTIN v108 - CUENTAS E IMPRESION
// ==========================================================================
// STERAKFOOD V100 - CUENTAS: NO SALTAR AL INICIO + ENTER AVANZA CAMPOS
// ==========================================================================

(function () {
    function abrirCuentasDesdeUrl() {
        var params = new URLSearchParams(window.location.search);
        var tab = params.get('tab');
        var hash = window.location.hash || '';

        if (tab !== 'cuentas' && hash.indexOf('cuenta-') === -1 && hash !== '#tab-cuentas') {
            return;
        }

        var btn = document.getElementById('btn-tab-cuentas');

        if (typeof abrirTab === 'function') {
            abrirTab('cuentas', btn);
        }

        if (hash.indexOf('cuenta-') !== -1) {
            var cuenta = document.querySelector(hash);
            if (cuenta) {
                cuenta.open = true;
                window.setTimeout(function () {
                    cuenta.scrollIntoView({
                        behavior: 'smooth',
                        block: 'center'
                    });
                }, 120);
            }
        }
    }

    function camposNavegables(form) {
        return Array.prototype.slice.call(
            form.querySelectorAll(
                'input:not([type="hidden"]):not([type="checkbox"]), select, textarea, button[type="submit"]'
            )
        ).filter(function (campo) {
            return (
                !campo.disabled
                &&
                campo.offsetParent !== null
            );
        });
    }

    function instalarEnterCuentas() {
        var panel = document.querySelector('.cuentas-panel');

        if (!panel || panel.dataset.enterCuentasV100 === '1') {
            return;
        }

        panel.dataset.enterCuentasV100 = '1';

        panel.addEventListener('keydown', function (event) {
            if (event.key !== 'Enter') {
                return;
            }

            var target = event.target;

            if (!target.matches('input, select, textarea')) {
                return;
            }

            // En textarea dejamos Shift+Enter para salto de línea si algún día se usa.
            if (target.tagName === 'TEXTAREA' && event.shiftKey) {
                return;
            }

            var form = target.closest('form');

            if (!form || !panel.contains(form)) {
                return;
            }

            var campos = camposNavegables(form);
            var index = campos.indexOf(target);

            if (index === -1) {
                return;
            }

            event.preventDefault();

            var siguiente = campos[index + 1];

            if (siguiente) {
                siguiente.focus();

                if (
                    siguiente.tagName === 'INPUT'
                    &&
                    siguiente.type !== 'file'
                    &&
                    typeof siguiente.select === 'function'
                ) {
                    siguiente.select();
                }

                return;
            }

            // Si ya estás en el último campo, recién ahí manda el formulario.
            var boton = form.querySelector('button[type="submit"]');
            if (boton) {
                boton.focus();
                boton.click();
            }
        });
    }

    function iniciarCuentasV100() {
        abrirCuentasDesdeUrl();
        instalarEnterCuentas();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarCuentasV100);
    } else {
        iniciarCuentasV100();
    }

    window.addEventListener('load', iniciarCuentasV100);
})();



// ==========================================================================
// STERAKFOOD V102 - BUSCADOR INMEDIATO DE CUENTAS
// Busca nombre, teléfono o nota; filtra estado y mantiene los acordeones.
// ==========================================================================
(function () {
    function iniciarBuscadorCuentasV102() {
        var panel = document.getElementById('tab-cuentas');
        if (!panel || panel.dataset.buscadorCuentasV102 === '1') return;
        panel.dataset.buscadorCuentasV102 = '1';

        var entrada = panel.querySelector('#cuentas-buscar');
        var estado = panel.querySelector('#cuentas-filtro-estado');
        var borrar = panel.querySelector('#cuentas-limpiar');
        var contador = panel.querySelector('#cuentas-resultados');
        var vacio = panel.querySelector('#cuentas-sin-resultados');
        if (!entrada || !estado) return;

        function normalizar(valor) {
            return String(valor || '').normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '')
                .toLocaleLowerCase('es')
                .trim();
        }

        // Leer el DOM cada vez: las tarjetas cambian por AJAX y no se recarga el panel.
        function filtrar() {
            var tarjetas = Array.prototype.slice.call(panel.querySelectorAll('.cuentas-lista .cuenta-card'));
            var catalogo = tarjetas.map(function (card) {
                return {
                    card: card,
                    texto: normalizar([
                        card.dataset.cuentaNombre,
                        card.dataset.cuentaTelefono,
                        card.dataset.cuentaNota
                    ].join(' ')),
                    estado: card.dataset.cuentaEstado || ''
                };
            });
            var palabras = normalizar(entrada.value).split(/\s+/).filter(Boolean);
            var tipo = estado.value;
            var visibles = 0;
            catalogo.forEach(function (item) {
                var coincideTexto = palabras.every(function (palabra) { return item.texto.includes(palabra); });
                var coincideEstado = tipo === 'todos' || item.estado === tipo;
                var mostrar = coincideTexto && coincideEstado;
                item.card.hidden = !mostrar;
                if (mostrar) visibles++;
            });
            if (contador) contador.textContent = visibles + ' de ' + catalogo.length;
            if (vacio) vacio.hidden = visibles !== 0 || catalogo.length === 0;
        }

        panel.addEventListener('sm-cuentas-actualizadas', filtrar);
        entrada.addEventListener('input', filtrar);
        estado.addEventListener('change', filtrar);
        if (borrar) borrar.addEventListener('click', function () {
            entrada.value = '';
            estado.value = 'todos';
            filtrar();
            entrada.focus();
        });

        filtrar();
    }

    // El Salón carga la sección Cuentas al abrirla; permitir iniciar el fragmento.
    window.sterakInitBuscadorCuentas = iniciarBuscadorCuentasV102;
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarBuscadorCuentasV102);
    } else {
        iniciarBuscadorCuentasV102();
    }
})();

// San Martín v161 - Mozos sin recargas: formulario y lista quedan abiertos.
(function(){
  function init(){
    var form = document.getElementById('salon-form-agregar-mozo');
    var bloque = document.getElementById('salon-gestion-mozos');
    if (!form || !bloque || bloque.dataset.iniciado === '1') return;
    bloque.dataset.iniciado = '1';
    var csrf = form.querySelector('input[name="csrfmiddlewaretoken"]');
    var lista = bloque.querySelector('.salon-pos__personal-lista');
    function avisar(texto, error) {
      if (window.Swal) window.Swal.fire({toast:true,position:'top-end',icon:error?'error':'success',
        title:texto,timer:2600,showConfirmButton:false,background:'var(--card-bg)',color:'var(--text-color)'});
      else if (error) window.alert(texto);
    }
    function numerar() {
      lista.querySelectorAll('.salon-pos__personal-chip').forEach(function(chip,indice){
        var numero=chip.querySelector('.salon-pos__personal-numero');
        if (numero) numero.textContent=String(indice+1);
      });
    }
    form.addEventListener('submit', async function(event){
      event.preventDefault();
      var boton=form.querySelector('button[type="submit"]');
      if (boton) boton.disabled=true;
      try {
        var res=await fetch(form.action,{method:'POST',credentials:'same-origin',
          headers:{'X-CSRFToken':csrf.value,'X-Requested-With':'XMLHttpRequest'},body:new FormData(form)});
        var d=await res.json().catch(function(){return {};});
        if(!res.ok||d.status!=='ok') throw Error(d.mensaje || 'No se pudo agregar el mozo.');
        lista.querySelectorAll('small').forEach(function(el){el.remove();});
        var chip=document.createElement('span');chip.className='salon-pos__personal-chip';
        var numero=document.createElement('b');numero.className='salon-pos__personal-numero';
        var etiqueta=document.createTextNode(' '+d.mozo.nombre+' ');
        var borrar=document.createElement('button');borrar.type='button';borrar.textContent='×';
        borrar.title='Eliminar mozo';borrar.dataset.salonBorrarMozo=d.mozo.eliminar_url;borrar.dataset.nombre=d.mozo.nombre;
        chip.append(numero,etiqueta,borrar);lista.appendChild(chip);numerar();
        form.reset();form.querySelector('input[name="nombre"]').focus({preventScroll:true});
        window.dispatchEvent(new CustomEvent('sm-mozos-modificados',{detail:{accion:'agregar',mozo:d.mozo}}));
        avisar('Mozo agregado: '+d.mozo.nombre);
      }catch(e){avisar(e.message||'Error al agregar mozo.',true);}
      finally{if(boton)boton.disabled=false;}
    });
    bloque.addEventListener('click', async function(event){
      var boton=event.target.closest('[data-salon-borrar-mozo]');
      if(!boton) return;
      if(!window.confirm('¿Eliminar a '+(boton.dataset.nombre||'este mozo')+'?')) return;
      boton.disabled=true;
      try {
        var res=await fetch(boton.dataset.salonBorrarMozo,{method:'POST',credentials:'same-origin',
          headers:{'X-CSRFToken':csrf.value,'X-Requested-With':'XMLHttpRequest'}});
        var d=await res.json().catch(function(){return {};});
        if(!res.ok||d.status!=='ok') throw Error(d.mensaje||'No se pudo eliminar el mozo.');
        var nombre=boton.dataset.nombre;
        var id=Number((boton.dataset.salonBorrarMozo.match(/\/(\d+)\/eliminar\/?$/)||[])[1]||0);
        boton.closest('.salon-pos__personal-chip').remove();numerar();
        window.dispatchEvent(new CustomEvent('sm-mozos-modificados',{detail:{accion:'eliminar',mozo:{id:id,nombre:nombre}}}));
        avisar('Mozo eliminado: '+nombre);
      }catch(e){boton.disabled=false;avisar(e.message||'Error al eliminar mozo.',true);}
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();

// SAN MARTIN v163 - Cuentas sin recargas y saldar deuda en una sola accion.
(function () {
    'use strict';
    function iniciar() {
        var panel = document.getElementById('tab-cuentas');
        if (!panel || panel.dataset.ajaxCuentasV163 === '1') return;
        panel.dataset.ajaxCuentasV163 = '1';
        var lista = panel.querySelector('.cuentas-lista');
        var aviso = panel.querySelector('#cuentas-ajax-mensaje');
        if (!lista) return;

        function informar(mensaje, error) {
            if (aviso) {
                aviso.hidden = false;
                aviso.textContent = mensaje;
                aviso.classList.toggle('is-error', Boolean(error));
            }
            if (window.Swal) {
                window.Swal.fire({
                    toast: true, position: 'top-end',
                    icon: error ? 'error' : 'success',
                    title: mensaje, timer: error ? 4300 : 2600,
                    showConfirmButton: false,
                    background: 'var(--card-bg)', color: 'var(--text-color)'
                });
            }
        }

        function moneda(valor) {
            var numero = Number(valor);
            return '$' + (Number.isFinite(numero) ? numero.toLocaleString('es-AR', {minimumFractionDigits:0,maximumFractionDigits:2,useGrouping:'always'}) : '0');
        }

        function actualizarDatos(data, form, eraNueva) {
            var totalDeuda = panel.querySelector('[data-cuentas-total-deuda]');
            var totalFavor = panel.querySelector('[data-cuentas-total-favor]');
            if (totalDeuda) totalDeuda.textContent = moneda(data.total_deuda);
            if (totalFavor) totalFavor.textContent = moneda(data.total_favor);
            var id = 'cuenta-' + String(data.cuenta_id);
            var vieja = document.getElementById(id);

            if (data.eliminada) {
                if (vieja) vieja.remove();
            } else if (data.html) {
                var contenedor = document.createElement('template');
                contenedor.innerHTML = data.html.trim();
                var tarjeta = contenedor.content.firstElementChild;
                if (!tarjeta || !tarjeta.matches('.cuenta-card')) {
                    throw new Error('El servidor devolvio una ficha incompleta.');
                }
                if (vieja) {
                    tarjeta.open = vieja.open;
                    vieja.replaceWith(tarjeta);
                } else {
                    // Crear una cuenta nueva sin mover ni cerrar las otras fichas.
                    var tarjetas = Array.from(lista.querySelectorAll('.cuenta-card'));
                    var siguiente = tarjetas.find(function (c) {
                        return c.dataset.cuentaNombre.localeCompare(tarjeta.dataset.cuentaNombre, 'es', {sensitivity:'base'}) > 0;
                    });
                    if (siguiente) lista.insertBefore(tarjeta, siguiente);
                    else lista.appendChild(tarjeta);
                }
            }

            var totalTarjetas = lista.querySelectorAll('.cuenta-card').length;
            var vacioGeneral = lista.querySelector('.cuentas-vacio');
            if (totalTarjetas && vacioGeneral) vacioGeneral.remove();
            if (!totalTarjetas && !vacioGeneral) {
                var vacio = document.createElement('div');
                vacio.className = 'cuentas-vacio';
                vacio.textContent = 'Todavía no hay cuentas. Creá una arriba para empezar.';
                lista.prepend(vacio);
            }
            panel.dispatchEvent(new CustomEvent('sm-cuentas-actualizadas'));
            if (eraNueva) {
                form.reset();
                var nombre = form.querySelector('input[name="nombre"]');
                if (nombre) nombre.focus({preventScroll:true});
            } else if (!data.eliminada && form.matches('.cuenta-mov-form')) {
                var tarjetaAbierta = document.getElementById(id);
                if (tarjetaAbierta) {
                    var monto = tarjetaAbierta.querySelector('.cuenta-mov-form [name="monto"]');
                    if (monto) monto.focus({preventScroll:true});
                }
            }
        }

        // La captura evita el onsubmit antiguo que forzaba navegar y confirmar 2 veces.
        panel.addEventListener('submit', async function (event) {
            var form = event.target;
            if (!panel.contains(form) || !form.matches('form[data-cuenta-ajax]')) return;
            event.preventDefault();
            event.stopPropagation();
            if (form.dataset.enviando === '1') return;

            var pregunta = form.dataset.confirm || '';
            if (form.matches('.cuenta-saldar-form')) {
                // Confirmar que se cobro realmente: saldar NO significa perdonar la deuda.
                pregunta += '\nEsto registra un PAGO en la cuenta; no elimina movimientos ni genera ingreso en caja.';
            }
            if (pregunta && !window.confirm(pregunta)) return;

            var boton = form.querySelector('button[type="submit"]');
            var eraNueva = form.classList.contains('cuentas-form-card');
            form.dataset.enviando = '1';
            if (boton) boton.disabled = true;
            try {
                var datosFormulario = new FormData(form);
                var token = datosFormulario.get('csrfmiddlewaretoken');
                if (!token) throw new Error('Falta el token de seguridad del formulario.');
                var respuesta = await fetch(form.action, {
                    method: 'POST', body: datosFormulario, credentials: 'same-origin',
                    headers: {'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': token}
                });
                var datos = await respuesta.json().catch(function () { return {}; });
                if (!respuesta.ok || datos.status !== 'ok') {
                    throw new Error(datos.mensaje || 'No se pudo guardar. Comproba la conexion o volve a iniciar sesion.');
                }
                actualizarDatos(datos, form, eraNueva);
                informar(datos.mensaje || 'Cuenta actualizada.', false);
            } catch (error) {
                informar(error.message || 'No se pudo actualizar la cuenta.', true);
            } finally {
                form.dataset.enviando = '';
                if (boton && boton.isConnected) boton.disabled = false;
            }
        }, true);
    }
    window.sterakInitAjaxCuentas = iniciar;
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
})();

// SterakFood v105 - Reimpresión desde Cuentas sin navegar fuera del panel
(function () {
    function obtenerTokenCSRF() {
        var campo = document.querySelector('.cuentas-form-card input[name="csrfmiddlewaretoken"]');
        if (campo && campo.value) return campo.value;
        var cookie = document.cookie.split(';').map(function (x) { return x.trim(); }).find(function (x) {return x.startsWith('csrftoken=');});
        return cookie ? decodeURIComponent(cookie.substring(10)) : '';
    }
    document.addEventListener('click', function (event) {
        var boton = event.target.closest('#tab-cuentas [data-cuenta-imprimir-url]');
        if (!boton || boton.disabled) return;
        event.preventDefault();
        var url = boton.getAttribute('data-cuenta-imprimir-url');
        boton.disabled = true;
        fetch(url, {method:'POST', headers:{'X-CSRFToken': obtenerTokenCSRF()}})
            .then(function (res) {
                return res.json().then(function (data) {
                    if (!res.ok || data.status !== 'ok') throw new Error(data.mensaje || 'No se pudo solicitar la impresión.');
                    return data;
                });
            }).then(function (data) {
                Swal.fire({toast:true,position:'top-end',icon:'success',title:data.mensaje || 'Ticket enviado a caja',timer:2500,showConfirmButton:false,background:'var(--card-bg)',color:'var(--text-color)'});
            }).catch(function (error) {
                Swal.fire({icon:'error',title:'No se pudo imprimir',text:error.message || 'Error de conexión.',background:'var(--card-bg)',color:'var(--text-color)'});
            }).finally(function () {boton.disabled=false;});
    });
})();


// ==========================================================================
// SAN MARTÍN V111 - EDITOR RÁPIDO DEL CATÁLOGO PRIVADO DE SALÓN
// ==========================================================================
(function () {
    'use strict';

    function iniciarEditorSalonV111() {
        var panel = document.getElementById('salon-editor-codigos');
        if (!panel || panel.dataset.editorSalonV111 === '1') return;
        panel.dataset.editorSalonV111 = '1';

        var inputBuscar = document.getElementById('salon-catalogo-buscar');
        var lista = document.getElementById('salon-catalogo-lista');
        var contador = document.getElementById('salon-catalogo-contador');
        var mensaje = document.getElementById('salon-catalogo-mensaje');
        var recargar = document.getElementById('salon-catalogo-recargar');
        var productos = [];
        var cargando = false;
        var cargado = false;
        var maxVisibles = 40;

        function normalizar(valor) {
            return String(valor || '').normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '')
                .toLocaleLowerCase('es').trim();
        }
        function escapar(valor) {
            return String(valor === undefined || valor === null ? '' : valor)
                .replace(/&/g, '&amp;').replace(/</g, '&lt;')
                .replace(/>/g, '&gt;').replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
        }
        function avisar(texto, error) {
            mensaje.textContent = texto || '';
            mensaje.classList.toggle('is-error', Boolean(error));
        }
        function tokenCsrf() {
            var campo = document.querySelector('#salon-csrf-form input[name="csrfmiddlewaretoken"]');
            if (campo && campo.value) return campo.value;
            var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
            return match ? decodeURIComponent(match[1]) : '';
        }
        function precioVisible(valor) {
            // Base de datos usa punto decimal. Se permite editar el importe.
            return String(valor === undefined || valor === null ? '0' : valor);
        }
        function renderizar() {
            lista.textContent = '';
            if (!cargado) return;

            var busqueda = normalizar(inputBuscar.value);
            var palabras = busqueda.split(/\s+/).filter(Boolean);
            var encontrados = productos.filter(function (producto) {
                var campo = normalizar(producto.codigo + ' ' + producto.nombre);
                return palabras.every(function (p) { return campo.indexOf(p) !== -1; });
            });
            contador.textContent = encontrados.length + ' de ' + productos.length + ' productos';
            if (!encontrados.length) {
                var p = document.createElement('p');
                p.className = 'salon-catalogo__vacio';
                p.textContent = productos.length ? 'No encontramos productos con ese código o nombre.' : 'No hay productos exclusivos de Salón. Usá el editor del menú público para cambiar esos precios.';
                lista.appendChild(p);
                return;
            }
            encontrados.slice(0, maxVisibles).forEach(function (producto) {
                var fila = document.createElement('article');
                fila.className = 'salon-catalogo__fila';
                fila.dataset.id = producto.id;
                fila.innerHTML =
                    '<div class="salon-catalogo__identidad">' +
                      '<span class="salon-catalogo__codigo">#' + escapar(producto.codigo) + '</span>' +
                      '<div class="salon-catalogo__nombre">' + escapar(producto.nombre) +
                      (!producto.disponible ? ' <small class="salon-catalogo__inactivo">Inactivo</small>' : '') +
                      '</div>' +
                    '</div>' +
                    '<label class="salon-catalogo__precio-label">Precio $' +
                      '<input class="salon-catalogo__precio" type="text" inputmode="decimal" aria-label="Precio de ' +
                      escapar(producto.nombre) + '" value="' + escapar(precioVisible(producto.precio)) + '">' +
                    '</label>' +
                    '<div class="salon-catalogo__acciones">' +
                      '<button type="button" class="salon-catalogo__guardar">Guardar</button>' +
                      '<button type="button" class="salon-catalogo__editar" aria-expanded="false">Editar</button>' +
                    '</div>' +
                    '<div class="salon-catalogo__extras" hidden>' +
                      '<label>Código<input type="text" class="salon-catalogo__codigo-input" inputmode="numeric" maxlength="20" value="' + escapar(producto.codigo) + '"></label>' +
                      '<label>Nombre<input type="text" class="salon-catalogo__nombre-input" maxlength="200" value="' + escapar(producto.nombre) + '"></label>' +
                      '<label class="salon-catalogo__disponibilidad"><input class="salon-catalogo__activo" type="checkbox"' +
                        (producto.disponible ? ' checked' : '') + '> Disponible en Salón POS</label>' +
                    '</div>';
                var inputPrecio = fila.querySelector('.salon-catalogo__precio');
                var botonGuardar = fila.querySelector('.salon-catalogo__guardar');
                var botonEditar = fila.querySelector('.salon-catalogo__editar');
                var extras = fila.querySelector('.salon-catalogo__extras');
                var inputCodigo = fila.querySelector('.salon-catalogo__codigo-input');
                var inputNombre = fila.querySelector('.salon-catalogo__nombre-input');
                var inputActivo = fila.querySelector('.salon-catalogo__activo');

                function guardar() {
                    if (botonGuardar.disabled) return;
                    var datos = {
                        codigo: inputCodigo.value.trim(),
                        nombre: inputNombre.value.trim(),
                        precio: inputPrecio.value.trim(),
                        disponible: inputActivo.checked
                    };
                    if (!datos.nombre || !datos.codigo || !datos.precio) {
                        avisar('Completá el código, el nombre y el precio.', true);
                        return;
                    }
                    botonGuardar.disabled = true;
                    botonEditar.disabled = true;
                    botonGuardar.textContent = 'Guardando...';
                    avisar('');
                    fetch(panel.dataset.editUrlTemplate.replace('999999', String(producto.id)), {
                        method: 'POST',
                        credentials: 'same-origin',
                        headers: {
                            'X-CSRFToken': tokenCsrf(),
                            'Content-Type': 'application/json',
                            'Accept': 'application/json'
                        },
                        body: JSON.stringify(datos)
                    }).then(function (res) {
                        return res.json().then(function (data) {
                            if (!res.ok || data.status !== 'ok') {
                                throw Error(data.mensaje || 'No se pudo guardar.');
                            }
                            return data;
                        });
                    }).then(function (data) {
                        var actualizado = data.producto;
                        producto.codigo = actualizado.codigo;
                        producto.nombre = actualizado.nombre;
                        producto.precio = actualizado.precio;
                        producto.disponible = actualizado.disponible;
                        fila.querySelector('.salon-catalogo__codigo').textContent = '#' + producto.codigo;
                        fila.querySelector('.salon-catalogo__nombre').textContent = producto.nombre;
                        inputPrecio.value = precioVisible(producto.precio);
                        extras.hidden = true;
                        botonEditar.setAttribute('aria-expanded', 'false');
                        botonEditar.textContent = 'Editar';
                        fila.classList.add('is-guardado');
                        setTimeout(function () { fila.classList.remove('is-guardado'); }, 1700);
                        avisar(data.mensaje || 'Cambios guardados.');

                        // Hace que el buscador del POS utilice el nuevo precio sin recargar.
                        window.dispatchEvent(new CustomEvent('salon-catalogo-actualizado', {
                            detail: actualizado
                        }));
                    }).catch(function (error) {
                        avisar(error.message || 'Error de conexión. Intentá otra vez.', true);
                    }).finally(function () {
                        botonGuardar.disabled = false;
                        botonEditar.disabled = false;
                        botonGuardar.textContent = 'Guardar';
                    });
                }

                botonGuardar.addEventListener('click', guardar);
                botonEditar.addEventListener('click', function () {
                    extras.hidden = !extras.hidden;
                    botonEditar.setAttribute('aria-expanded', String(!extras.hidden));
                    botonEditar.textContent = extras.hidden ? 'Editar' : 'Cerrar';
                    if (!extras.hidden) inputCodigo.focus();
                });
                [inputPrecio, inputCodigo, inputNombre].forEach(function (input) {
                    input.addEventListener('keydown', function (event) {
                        if (event.key === 'Enter') {
                            event.preventDefault();
                            guardar();
                        }
                    });
                });
                lista.appendChild(fila);
            });
            if (encontrados.length > maxVisibles) {
                var aviso = document.createElement('p');
                aviso.className = 'salon-catalogo__vacio';
                aviso.textContent = 'Mostrando los primeros ' + maxVisibles + ' resultados. Escribí más para encontrar otro artículo.';
                lista.appendChild(aviso);
            }
        }
        function cargar() {
            if (cargando) return;
            cargando = true;
            avisar('Cargando productos...');
            fetch(panel.dataset.listUrl, {credentials: 'same-origin', cache: 'no-store'})
                .then(function (res) {
                    return res.json().then(function (data) {
                        if (!res.ok || data.status !== 'ok') throw Error(data.mensaje || 'No se pudo cargar el catálogo.');
                        return data;
                    });
                })
                .then(function (data) {
                    productos = data.productos || [];
                    cargado = true;
                    avisar('');
                    renderizar();
                })
                .catch(function (error) { avisar(error.message, true); })
                .finally(function () { cargando = false; });
        }

        panel.addEventListener('toggle', function () {
            if (panel.open && !cargado) cargar();
        });
        inputBuscar.addEventListener('input', renderizar);
        recargar.addEventListener('click', cargar);
        if (panel.open) cargar();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarEditorSalonV111);
    } else {
        iniciarEditorSalonV111();
    }
})();


/* ==========================================================================
   SAN MARTIN V118 — WHEEL SCROLL EN COMANDA DEL SALON
   ========================================================================== */
(function () {
    function iniciarWheelComandaSalon() {
        var modal = document.getElementById('salon-comanda-modal');
        var lista = document.getElementById('lista-comanda');
        if (!modal || !lista || modal.dataset.wheelScrollInit === '1') return;
        modal.dataset.wheelScrollInit = '1';

        modal.addEventListener('wheel', function (event) {
            if (!lista || lista.hidden) return;
            if (lista.scrollHeight <= lista.clientHeight) return;

            var editable = event.target.closest('input, textarea, select');
            var estaEnLista = !!event.target.closest('#lista-comanda');
            if (estaEnLista) return;
            if (editable && !event.target.closest('.salon-pos__actionbar--pos')) return;

            lista.scrollTop += event.deltaY;
            event.preventDefault();
        }, { passive: false });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciarWheelComandaSalon);
    } else {
        iniciarWheelComandaSalon();
    }
})();

// SAN MARTIN V120 — Ventanas independientes para Mozos, Importar y Editar catálogo.
(function () {
    function iniciarModalesSalonV120() {
        var salon = document.getElementById('salon-pos') || document.getElementById('tab-config');
        if (!salon || salon.dataset.herramientasV120 === '1') return;
        salon.dataset.herramientasV120 = '1';
        var modalActual = null;
        var botonAnterior = null;
        function cerrar() {
            if (!modalActual) return;
            var bloque = modalActual.querySelector('details.salon-pos__tool');
            if (bloque) bloque.open = false;
            modalActual.hidden = true;
            modalActual.setAttribute('aria-hidden', 'true');
            modalActual = null;
            document.body.classList.remove('salon-tools-modal-open');
            if (botonAnterior && document.contains(botonAnterior)) botonAnterior.focus();
            botonAnterior = null;
        }
        function abrir(tipo, boton) {
            var modal = document.getElementById('salon-tool-dialog-' + tipo);
            if (!modal) return;
            cerrar();
            // Cerrar el desplegable al mostrar el editor; el usuario permanece en Mesas.
            var desplegable = document.getElementById('salon-menu-herramientas');
            if (desplegable) desplegable.open = false;
            modalActual = modal;
            botonAnterior = boton;
            if (tipo === 'producto') {
                var frame = modal.querySelector('iframe[data-src]');
                if (frame && !frame.hasAttribute('src')) frame.src = frame.dataset.src;
            }
            modal.hidden = false;
            modal.setAttribute('aria-hidden', 'false');
            document.body.classList.add('salon-tools-modal-open');
            var bloque = modal.querySelector('details.salon-pos__tool');
            if (bloque) bloque.open = true; // El editor AJAX escucha este 'toggle'.
            var foco = tipo === 'mozos'
                ? modal.querySelector('#salon-form-agregar-mozo input[name="nombre"]')
                : modal.querySelector('input[type="text"],input[type="search"],input[type="file"],.salon-pos__tool-cerrar');
            if (foco) {
                foco.focus({preventScroll: true});
                // <details> recién expandido puede requerir un frame para ser visible.
                window.requestAnimationFrame(function () {
                    if (modalActual !== modal || modal.hidden) return;
                    // No molestar si el usuario ya cambió el foco manualmente.
                    if (document.activeElement === foco ||
                        !modal.contains(document.activeElement)) {
                        foco.focus({preventScroll: true});
                        if (tipo === 'mozos' && foco.select) foco.select();
                    }
                });
            }
        }
        salon.addEventListener('click', function (event) {
            var abrirBoton = event.target.closest('[data-salon-tool-open]');
            if (abrirBoton) {
                event.preventDefault();
                abrir(abrirBoton.getAttribute('data-salon-tool-open'), abrirBoton);
                return;
            }
            if (event.target.closest('[data-salon-tool-close]')) {
                event.preventDefault();
                cerrar();
            }
        });
        document.addEventListener('keydown', function (event) {
            if (!modalActual) return;
            if (event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                cerrar();
                return;
            }
            if (event.key !== 'Tab') return;
            var selectores = 'button:not([disabled]):not([tabindex="-1"]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href]';
            var posibles = Array.prototype.slice.call(modalActual.querySelectorAll(selectores));
            var visibles = posibles.filter(function (el) { return el.getClientRects().length > 0; });
            if (!visibles.length) return;
            var primero = visibles[0], ultimo = visibles[visibles.length - 1];
            if (event.shiftKey && document.activeElement === primero) { event.preventDefault(); ultimo.focus(); }
            else if (!event.shiftKey && document.activeElement === ultimo) { event.preventDefault(); primero.focus(); }
        }, true);
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciarModalesSalonV120);
    else iniciarModalesSalonV120();
})();


// San Martín v131: sondeo FEDummy, SOLO homologación; sin factura ni credenciales.
(function () {
    function iniciarPruebaArca() {
        var formulario = document.getElementById('fiscal-probar-arca-form');
        var resultado = document.getElementById('fiscal-probar-arca-resultado');
        if (!formulario || !resultado) return;
        formulario.addEventListener('submit', async function (ev) {
            ev.preventDefault();
            var boton = formulario.querySelector('button[type="submit"]');
            boton.disabled = true;
            resultado.textContent = 'Consultando ARCA (homologación)...';
            resultado.className = 'fiscal-prep__estado';
            try {
                var datos = new FormData(formulario);
                var respuesta = await fetch(formulario.action, {
                    method: 'POST', body: datos, credentials: 'same-origin',
                    headers: {'Accept':'application/json'},
                });
                var cuerpo = await respuesta.json();
                if (!respuesta.ok || cuerpo.status === 'error') {
                    throw new Error(cuerpo.mensaje || 'La conexión falló.');
                }
                var estados = cuerpo.estados || {};
                resultado.classList.add(cuerpo.status === 'ok' ? 'fiscal-prep__estado--ok' : 'fiscal-prep__estado--aviso');
                resultado.textContent = (cuerpo.mensaje || 'Respuesta de homologación.') +
                    ' AppServer: ' + (estados.AppServer || '-') +
                    ' · DbServer: ' + (estados.DbServer || '-') +
                    ' · AuthServer: ' + (estados.AuthServer || '-') +
                    '. Esto NO confirma permisos para facturar.';
            } catch (error) {
                resultado.classList.add('fiscal-prep__estado--error');
                resultado.textContent = 'Prueba fallida: ' + (error.message || 'Error desconocido.');
            } finally {
                boton.disabled = false;
            }
        });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciarPruebaArca);
    else iniciarPruebaArca();
})();


// v157: un solo botón de reinicio con doble clic de confirmación, sin cuadro modal.
(function(){
    'use strict';
    function csrfToken(){
        var input=document.querySelector('input[name="csrfmiddlewaretoken"]');
        if(input&&input.value)return input.value;
        var m=document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m?decodeURIComponent(m[1]):'';
    }
    window.smSolicitarReinicioHistorial=async function(url){
        var token=csrfToken();
        if(!url||!token)throw new Error('Falta la dirección de cierre o el token de seguridad. Recargá el panel.');
        // Persistir la operación hasta recibir un acuse, incluso si se recarga.
        var clave='sf.cierre.ventas.r192';
        var operacion=localStorage.getItem(clave);
        if(!operacion){
            if(!window.crypto || !window.crypto.randomUUID)throw new Error('El navegador no admite identificadores seguros de cierre.');
            operacion=window.crypto.randomUUID();
            localStorage.setItem(clave,operacion);
        }
        var r=await fetch(url,{method:'POST',credentials:'same-origin',
            headers:{'Content-Type':'application/json','X-CSRFToken':token},
            body:JSON.stringify({confirmacion:'REINICIAR',operacion_id:operacion})
        });
        var d=await r.json();
        if(!r.ok||d.status!=='ok')throw new Error(d.mensaje||'Error al reiniciar');
        if(localStorage.getItem(clave)===operacion)localStorage.removeItem(clave);
        return d;
    };
    document.addEventListener('DOMContentLoaded',function(){
        var b=document.getElementById('sm-reiniciar-ventas-panel');
        if (b) b.addEventListener('click', () => confirmarCierreYLimpiar(b));
    });
})();

// v157: impresión. Render guarda opciones, el agente Windows las consulta por clave.
(function(){
    'use strict';
    function iniciar(){
        var root=document.getElementById('sm-impresoras-panel');
        if(!root)return;
        var form=document.getElementById('sm-impresoras-form');
        var msg=document.getElementById('sm-impresoras-mensaje');
        var estado=document.getElementById('sm-impresoras-estado');
        var vincular=document.getElementById('sm-impresoras-vincular');
        if (!form || !msg || !estado || !vincular) return;
        var btnAbrir=document.getElementById('sm-impresoras-abrir');
        var dialogo=document.getElementById('sm-impresoras-dialogo');
        var focoAnterior=null;
        function cerrarDialogo(){
            if(!dialogo||dialogo.hidden)return;
            dialogo.hidden=true;
            document.body.style.overflow='';
            if(focoAnterior&&focoAnterior.isConnected)focoAnterior.focus({preventScroll:true});
        }
        if(btnAbrir&&dialogo){
            btnAbrir.addEventListener('click',function(){
                focoAnterior=document.activeElement;
                dialogo.hidden=false;
                document.body.style.overflow='hidden';
                var primerCampo=form.querySelector('input');
                if(primerCampo)primerCampo.focus({preventScroll:true});
            });
            dialogo.querySelectorAll('[data-impresoras-cerrar]').forEach(function(btn){
                btn.addEventListener('click',cerrarDialogo);
            });
            document.addEventListener('keydown',function(ev){
                if(dialogo.hidden)return;
                if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();cerrarDialogo();return;}
                if(ev.key!=='Tab')return;
                var els=Array.from(dialogo.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),summary')).filter(function(el){return el.getClientRects().length>0&&el.tabIndex!==-1;});
                if(!els.length)return;
                if(ev.shiftKey&&document.activeElement===els[0]){ev.preventDefault();els[els.length-1].focus();}
                else if(!ev.shiftKey&&document.activeElement===els[els.length-1]){ev.preventDefault();els[0].focus();}
            },true);
        }
        function csrf(){
            var input=document.querySelector('input[name="csrfmiddlewaretoken"]');
            if(input&&input.value)return input.value;
            var m=document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
            return m?decodeURIComponent(m[1]):'';
        }
        function fill(d){
            ['caja_modo','caja_windows','caja_ip','cocina_modo','cocina_windows','ip_cocina','barra_modo','barra_windows','ip_barra','ancho_ticket'].forEach(function(k){if(form.elements[k]&&d[k]!=null)form.elements[k].value=d[k];}); if(window.SterakPrinter6F3)window.SterakPrinter6F3.refresh(form);
            estado.textContent=!d.vinculada?'Sin PC vinculada':d.ultima_conexion?'Última conexión: '+new Date(d.ultima_conexion).toLocaleString('es-AR'):'Clave generada · Aún no conectada';
        }
        function send(url,payload){
            return fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(payload||{})})
              .then(function(r){return r.json().then(function(d){if(!r.ok||d.status!=='ok')throw Error(d.mensaje||'No se pudo guardar');return d;});});
        }
        fetch(root.dataset.leer,{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
            if(d.status!=='ok')throw Error(d.mensaje||'Sin permiso');
            fill(d.configuracion);
        }).catch(function(e){estado.textContent='No se pudo leer: '+e.message;});
        form.addEventListener('submit',function(ev){
            ev.preventDefault();
            var data={};['caja_modo','caja_windows','caja_ip','cocina_modo','cocina_windows','ip_cocina','barra_modo','barra_windows','ip_barra','ancho_ticket'].forEach(function(k){data[k]=form.elements[k].value;});
            msg.textContent='Guardando...';
            send(root.dataset.guardar,data).then(function(d){fill(d.configuracion);msg.textContent='✓ Guardado. La ticketera vinculada tomará el cambio al consultar Render.';})
              .catch(function(e){msg.textContent='Error: '+e.message;});
        });
        vincular.addEventListener('click',function(){
            if(!window.confirm('¿Generar una nueva clave? Si la PC ya estaba vinculada, la clave anterior dejará de servir.'))return;
            vincular.disabled=true;msg.textContent='Preparando vinculación...';
            send(root.dataset.vincular,{}).then(function(d){
                var blob=new Blob([JSON.stringify(d.archivo,null,2)],{type:'application/json'});
                var url=URL.createObjectURL(blob);var a=document.createElement('a');
                a.href=url;a.download=d.nombre_archivo||'VINCULAR_IMPRESORA_SAN_MARTIN.json';
                document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);
                msg.textContent='Clave descargada. Copiala en datos_locales como impresoras_config.json. No la compartas.';
                estado.textContent='Esperando conexión desde la PC';
            }).catch(function(e){msg.textContent='Error: '+e.message;}).finally(function(){vincular.disabled=false;});
        });
    }
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',iniciar);else iniciar();
})();

// Alta de producto en iframe seguro del propio dominio, sin cerrar la mesa ni recargar.
window.addEventListener('message', function(event){
    var iframe=document.getElementById('salon-form-producto-iframe');
    if (!iframe || event.origin!==window.location.origin || event.source!==iframe.contentWindow) return;
    var datos=event.data||{};
    if (datos.tipo==='sm-producto-cerrar') {
        var cerrar=document.querySelector('#salon-tool-dialog-producto [data-salon-tool-close="producto"]');
        if (cerrar) cerrar.click();
        return;
    }
    if (datos.tipo!=='sm-producto-guardado' || !datos.producto) return;
    var p=datos.producto;
    window.dispatchEvent(new CustomEvent('salon-catalogo-actualizado', {detail:p}));
    var actualizar=document.getElementById('salon-catalogo-recargar');
    if (actualizar) actualizar.click();
});


/* =====================================================
   BUFFET · fiscal_comercial_5j.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
(function(){'use strict';
  async function pedirReceptor(){
    if(!window.Swal){alert('Falta el componente de confirmación fiscal.');return null;}
    const html='<div class="sf5j-form" style="text-align:left;display:grid;gap:10px">'
      +'<label>Receptor<select id="sf5j-cond" class="swal2-input" style="margin:4px 0;width:100%"><option value="consumidor_final">Consumidor Final</option><option value="responsable_inscripto">Responsable inscripto</option><option value="monotributo">Monotributista</option></select></label>'
      +'<label>DNI o CUIT (obligatorio para empresa)<input id="sf5j-doc" class="swal2-input" style="margin:4px 0;width:100%" placeholder="Sin guiones" autocomplete="off"></label>'
      +'<label>Nombre / razón social<input id="sf5j-nombre" class="swal2-input" style="margin:4px 0;width:100%" autocomplete="off" maxlength="150"></label>'
      +'<label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="sf5j-iva"> Confirmo que todos los ítems gravados llevan IVA 21 % (si emisor RI)</label>'
      +'</div>';
    const result=await Swal.fire({title:'Datos del comprobante',html,showCancelButton:true,
      confirmButtonText:'Continuar con ARCA',cancelButtonText:'Cancelar',
      background:'var(--card-bg)',color:'var(--text-color)',
      preConfirm:()=>({condicion_receptor:document.getElementById('sf5j-cond').value,
        numero_documento:document.getElementById('sf5j-doc').value.trim(),
        nombre_receptor:document.getElementById('sf5j-nombre').value.trim(),
        iva_21_confirmado:document.getElementById('sf5j-iva').checked})});
    return result.isConfirmed?result.value:null;
  }
  window.SterakFiscal5J={pedirReceptor};
})();


/* =====================================================
   BUFFET · para_llevar_pos.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood · "Para llevar" desde el MISMO catálogo y las opciones del menú público. */
(function () {
  'use strict';
  const panel = document.getElementById('pl-dialog');
  const abrir = document.getElementById('pl-abrir');
  if (!panel || !abrir) return;
  const foodtruck = panel.dataset.foodtruck === 'true';
  const $ = (id) => document.getElementById(id);
  const catalogo = $('pl-catalogo'), carrito = $('pl-carrito'), historial = $('pl-pedidos');
  const submit = $('pl-enviar'), aviso = $('pl-aviso'), totalElemento = $('pl-total');
  const configurador = $('pl-configurador'), grupos = $('pl-config-grupos');
  const pedidoCeliaco = $('pl-celiaco-pedido');
  const categorias = $('pl-categorias');
  const buscador = $('pl-buscar');
  const unidadesPedido = $('pl-cantidad');
  const pago = $('pl-pago');
  const limpiarBusqueda = $('pl-buscar-limpiar');
  const contadorBusqueda = $('pl-resultados');
  let categoriaActual = 'Todas';
  const vistaNueva = $('pl-contenido-nuevo'), vistaHistorial = $('pl-vista-historial');
  function cambiarVista(vista) {
    const historia = vista === 'historial';
    vistaNueva.hidden = historia;
    vistaHistorial.hidden = !historia;
    $('pl-tab-nuevo').classList.toggle('is-active', !historia);
    $('pl-tab-historial').classList.toggle('is-active', historia);
    $('pl-tab-nuevo').setAttribute('aria-pressed', String(!historia));
    $('pl-tab-historial').setAttribute('aria-pressed', String(historia));
    if (!historia) enfocarCarga();
  }
  const csrf = () => document.querySelector('#salon-csrf-form input[name=csrfmiddlewaretoken]')?.value || '';
  const NOMBRES = [
    ['variante', 'Variante'], ['guarnicion', 'Guarnición'],
    ['punto', 'Punto de cocción'], ['relleno', 'Relleno'],
    ['salsa', 'Salsa'], ['hielo', 'Hielo'], ['adicional', 'Adicionales']
  ];
  let productos = [], elegido = null, busy = false, focoAnterior = null, catalogoAbierto = true;
  const cart = new Map();
  let solicitud = null;
  const money = (v) => new Intl.NumberFormat('es-AR', {style: 'currency', currency: 'ARS'}).format(v || 0);
  // STERAKFOOD_PASO_3A_BUSQUEDA_RAPIDA_V1
  // Ignorar acentos ayuda a encontrar CAFE aunque el producto sea CAFÉ.
  const lower = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es-AR');
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text);
    if (cls) node.className = cls;
    return node;
  };
  function nuevaSolicitud() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
    if (window.crypto?.getRandomValues) {
      const b = new Uint8Array(16); window.crypto.getRandomValues(b);
      b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
      return [...b].map((v,i) => v.toString(16).padStart(2,'0') + ([3,5,7,9].includes(i) ? '-' : '')).join('');
    }
    throw new Error('Abrí el sistema desde HTTPS para crear pedidos con seguridad.');
  }
  function notify(txt, error=false) {
    aviso.textContent = txt;
    aviso.classList.toggle('is-error', error);
    aviso.classList.toggle('is-success', !error);
  }
  function costoExtra(opcion) {
    let total = 0;
    for (const m of String(opcion).matchAll(/\(([+-])(\d+(?:\.\d+)?)\)/g)) {
      total += (m[1] === '+' ? 1 : -1) * Number(m[2]);
    }
    return total;
  }
  function precioFinal(producto, opciones) {
    let n = Number(producto.precio);
    for (const [clave] of NOMBRES) {
      const valores = clave === 'adicional' ? (opciones[clave] || []) : [opciones[clave] || ''];
      valores.forEach(v => n += costoExtra(v));
    }
    return n;
  }
  function tieneOpciones(p) {
    return NOMBRES.some(([clave]) => (p.opciones?.[clave] || []).length);
  }
  // Mostradores: cantidad → código → detalle. El cobro requiere su propia acción.
  function enfocarCarga() {
    const campo = unidadesPedido || buscador;
    campo.focus();
    campo.select();
  }
  function cantidadValida() {
    if (!unidadesPedido) return 1;
    const valor = unidadesPedido.value.trim();
    if (/^[1-9][0-9]?$/.test(valor)) return Number(valor);
    notify('Ingresá una cantidad del 1 al 99.', true);
    enfocarCarga();
    return 0;
  }
  function renderCategorias() {
    const lista = ['Todas', ...new Set(productos.map(p => p.categoria || 'Menú'))];
    if (!lista.includes(categoriaActual)) categoriaActual = 'Todas';
    categorias.replaceChildren();
    lista.forEach(cat => {
      const boton = el('button', cat, 'pl-categoria' + (cat===categoriaActual ? ' is-active' : ''));
      boton.type='button'; boton.setAttribute('aria-pressed', String(cat===categoriaActual));
      boton.onclick=()=>{categoriaActual=cat;renderCategorias();renderCatalogo();};
      categorias.append(boton);
    });
  }
  function productosFiltrados() {
    const q = lower(buscador.value.trim());
    return productos.filter(p => (categoriaActual==='Todas' || (p.categoria||'Menú')===categoriaActual)
      && (!q || [p.nombre,p.codigo,p.categoria].some(x => lower(x).includes(q))));
  }
  function renderCatalogo() {
    const q = lower(buscador.value.trim());
    const lista = productosFiltrados();
    if (foodtruck && q) {
      lista.sort((a,b) => Number(lower(b.codigo) === q) - Number(lower(a.codigo) === q));
    }
    catalogo.replaceChildren();
    if (contadorBusqueda) contadorBusqueda.textContent = lista.length + (lista.length===1 ? ' resultado' : ' resultados')
      + ' · ' + productos.length + ' productos en el menú' + (lista.length > 200 ? ' · mostrando los primeros 200' : '');
    if (limpiarBusqueda) limpiarBusqueda.hidden = !buscador.value;
    if (!lista.length) {
      let mensaje = q ? 'No encontramos ese producto. Probá otro nombre.' : 'No hay productos en esta categoría.';
      if (!catalogoAbierto) mensaje = 'El mostrador está cerrado. Revisá su estado en la web.';
      else if (foodtruck && !productos.length) mensaje = 'Todavía no hay productos disponibles en el catálogo del Foodtruck.';
      catalogo.append(el('p', mensaje, 'pl-empty'));
      if (foodtruck && !productos.length) habilitarRecargaCatalogo();
      return;
    }
    for (const p of lista.slice(0,200)) {
      const btn = el('button',undefined,'pl-producto'); btn.type = 'button';
      if (p.imagen) {
        const foto = el('img'); foto.loading = 'lazy'; foto.decoding = 'async'; foto.width = 72; foto.height = 72; foto.src = p.imagen_miniatura || p.imagen; foto.alt = '';
        if (p.imagen_miniatura) foto.addEventListener('error', () => { foto.removeAttribute('srcset'); foto.src = p.imagen; }, {once:true});
        foto.className = 'pl-miniatura'; btn.append(foto);
      } else {
        btn.append(el('span','🍽️','pl-miniatura pl-miniatura-vacia'));
      }
      const info = el('span',undefined,'pl-producto-info');
      info.append(el('strong',p.nombre),el('small',`${p.categoria || 'Menú'} · ${tieneOpciones(p) ? 'Elegir variante' : 'Agregar directo'}`));
      if (foodtruck) info.prepend(el('span', p.codigo, 'pl-codigo'));
      btn.append(info);
      const accion=el('span',undefined,'pl-producto-accion');
      accion.append(el('span',money(Number(p.precio)),'pl-precio-producto'),el('span',tieneOpciones(p)?'Elegir ›':'+ Agregar','pl-boton-sumar'));
      btn.append(accion);
      btn.onclick = () => elegirProducto(p);
      catalogo.append(btn);
    }
  }
  function elegirProducto(p) {
    if (busy || !cantidadValida()) return;
    if (tieneOpciones(p)) return mostrarConfigurador(p);
    agregarItem(p, Object.fromEntries(NOMBRES.map(([clave]) => [clave, clave === 'adicional' ? [] : ''])));
  }
  function cerrarConfigurador() {
    configurador.hidden = true; elegido = null;
  }
  function opcionesElegidas() {
    const seleccion = {};
    let faltante = null;
    for (const [clave,label] of NOMBRES) {
      const disponibles = elegido.opciones?.[clave] || [];
      if (clave === 'adicional') {
        seleccion[clave] = [...grupos.querySelectorAll('input[data-tipo="adicional"]:checked')].map(e=>e.value);
      } else {
        const marcado = [...grupos.querySelectorAll('input[data-tipo="' + clave + '"]:checked')][0];
        seleccion[clave] = marcado?.value || '';
        if (disponibles.length && !marcado && !faltante) faltante = label;
      }
    }
    return {seleccion, faltante};
  }
  function actualizarPrecioConfiguracion() {
    if (!elegido) return;
    $('pl-config-precio').textContent = money(precioFinal(elegido,opcionesElegidas().seleccion));
  }
  function mostrarConfigurador(producto) {
    elegido = producto;
    $('pl-aviso-celiaco').checked = false;
    configurador.hidden = false;
    $('pl-config-titulo').textContent = 'Elegí cómo querés ' + producto.nombre;
    grupos.replaceChildren();
    for (const [clave, label] of NOMBRES) {
      const opciones = producto.opciones?.[clave] || [];
      if (!opciones.length) continue;
      const grupo = el('fieldset',undefined,'pl-opciones-grupo');
      grupo.append(el('legend',label + (clave==='adicional' ? ' (opcionales)' : ' *')));
      for (const opcion of opciones) {
        const fila = el('label',undefined,'pl-opcion');
        const control = el('input'); control.type = clave==='adicional' ? 'checkbox' : 'radio';
        control.name = 'pl-option-' + clave; control.dataset.tipo = clave; control.value = opcion;
        control.onchange = actualizarPrecioConfiguracion;
        fila.append(control,el('span',opcion));grupo.append(fila);
      }
      grupos.append(grupo);
    }
    actualizarPrecioConfiguracion();
    (foodtruck && grupos.querySelector('input') || $('pl-config-cancelar')).focus();
  }
  function agregarItem(producto, opciones, avisoCeliaco=false) {
    // Una misma milanesa puede salir normal y otra con alerta de celiaquía.
    const clave = JSON.stringify([producto.id, NOMBRES.map(([c])=>opciones[c] || (c==='adicional'?[]:'')), avisoCeliaco]);
    const item = cart.get(clave) || {producto, opciones, avisoCeliaco, cantidad:0};
    const cantidad = cantidadValida();
    if (!cantidad || busy) return;
    if (item.cantidad + cantidad > 99) return notify('Máximo 99 unidades por combinación.',true);
    item.cantidad += cantidad;
    cart.set(clave,item);
    cerrarConfigurador();
    renderCart();
    if (foodtruck) {
      unidadesPedido.value = '1';
      buscador.value = '';
      renderCatalogo();
      carrito.lastElementChild?.scrollIntoView({block:'nearest'});
      enfocarCarga();
    }
    notify(foodtruck ? cantidad + ' × ' + producto.nombre + ' · ' + totalElemento.textContent : '✓ Producto agregado al pedido.');
  }
  function detalles(item) {
    return NOMBRES.flatMap(([clave]) => clave==='adicional' ? (item.opciones[clave]||[]) : (item.opciones[clave] ? [item.opciones[clave]] : []));
  }
  // La casilla del pedido completo tiene prioridad; la selección individual se conserva.
  function tieneAlertaCeliaco(item) {
    return !!(pedidoCeliaco.checked || item.avisoCeliaco);
  }
  function marcarCeliaco(clave,item) {
    cart.delete(clave);
    item.avisoCeliaco = !item.avisoCeliaco;
    const nuevaClave=JSON.stringify([item.producto.id, NOMBRES.map(([c])=>item.opciones[c] || (c==='adicional'?[]:'')),item.avisoCeliaco]);
    const existente=cart.get(nuevaClave);
    if(existente) existente.cantidad=Math.min(99,existente.cantidad+item.cantidad);
    else cart.set(nuevaClave,item);
    renderCart();
  }
  function renderCart() {
    carrito.replaceChildren();let total=0, unidades=0;
    for (const [clave,item] of cart) {
      const unitario=precioFinal(item.producto,item.opciones),subtotal=unitario*item.cantidad;
      total += subtotal;unidades += item.cantidad;
      const fila=el('div',undefined,'pl-item');
      const info=el('div',undefined,'pl-item-info');info.append(el('strong',item.producto.nombre));
      if (foodtruck) info.prepend(el('span', item.producto.codigo, 'pl-codigo'));
      if (detalles(item).length) info.append(el('small',detalles(item).join(' · '),'pl-item-opciones'));
      const alertaBtn=el('button',item.avisoCeliaco?'⚠️ Celíaco: sí':'⚠️ Marcar celíaco','pl-alergia-item');
      alertaBtn.type='button';alertaBtn.setAttribute('aria-pressed',String(!!item.avisoCeliaco));
      alertaBtn.title='Avisar a cocina solamente para este plato';
      alertaBtn.onclick=()=>marcarCeliaco(clave,item);
      info.append(alertaBtn);
      if (tieneAlertaCeliaco(item)) info.append(el('strong','⚠️ Revisar preparación sin gluten','pl-celiaco-chip'));
      info.append(el('small',`${money(unitario)} c/u · ${money(subtotal)}`));
      const ctr=el('div',undefined,'pl-controles');
      const menos=el('button','−'),cantidad=el('span',item.cantidad),mas=el('button','+'),quitar=el('button','✕');
      [menos,mas,quitar].forEach(b=>b.type='button');
      [menos,mas,quitar].forEach((b, i) => b.setAttribute('aria-label', ['Restar ', 'Sumar ', 'Quitar '][i] + item.producto.nombre));
      menos.onclick=()=>{if(item.cantidad===1)cart.delete(clave);else item.cantidad--;renderCart();};
      mas.onclick=()=>{if(item.cantidad<99)item.cantidad++;renderCart();};
      quitar.onclick=()=>{cart.delete(clave);renderCart();};
      ctr.append(menos,cantidad,mas);fila.append(info,ctr,quitar);carrito.append(fila);
    }
    if (!cart.size) carrito.append(el('p','Todavía no hay productos. Elegí uno del menú de la izquierda.','pl-empty-cart'));
    $('pl-contador').textContent=unidades+' '+(unidades===1?'unidad':'unidades');
    const envio=panel.querySelector('input[name="pl-modalidad"]:checked')?.value==='domicilio' ? Number($('pl-envio-importe')?.dataset.fee || 0) : 0;
    if($('pl-envio-importe')) { $('pl-envio-importe').hidden=panel.querySelector('input[name="pl-modalidad"]:checked')?.value!=='domicilio'; $('pl-envio-importe').textContent='Envío: '+money(envio); }
    totalElemento.textContent=money(total+(cart.size?envio:0));submit.disabled=busy||cart.size===0;
  }
  async function api(url,payload) {
    const response=await fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(payload)});
    const data=await response.json().catch(()=>null);
    if (response.redirected || response.status === 403) throw new Error('Revisá el acceso a la caja antes de volver a guardar.');
    if (!response.ok || data?.status!=='ok') throw new Error(data?.mensaje||'No se pudo completar la operación.');
    return data;
  }
  function habilitarRecargaCatalogo() {
    const recargar = el('button', 'Volver a cargar catálogo', 'pl-categoria');
    recargar.type = 'button';
    recargar.addEventListener('click', () => {
      recargar.disabled = true;
      loadHistory();
    });
    catalogo.append(recargar);
  }
  async function loadHistory() {
    try {
      const response=await fetch(panel.dataset.listUrl,{credentials:'same-origin',cache:'no-store'});
      const data=await response.json();
      if (!response.ok || data.status!=='ok') throw new Error(data.mensaje||'No se pudo consultar pedidos.');
      productos=Array.isArray(data.catalogo)?data.catalogo:[];
      catalogoAbierto = data.catalogo_abierto !== false;
      renderCategorias();renderCatalogo();
      historial.replaceChildren();
      if (!Array.isArray(data.pedidos) || !data.pedidos.length) {historial.append(el('p','Todavía no hay pedidos.'));return;}
      data.pedidos.forEach(p=>{
        const card=el('article',undefined,'pl-pedido');
        card.dataset.estado = p.estado;
        const etiqueta = p.numero_mostrador ? `Pedido ${p.numero_mostrador}` : `#${p.id}`;
        card.append(el('h4',`${etiqueta} · ${p.cliente}`),el('small',`${p.hora} · ${p.estado} · ${panel.dataset.sinImpresora==='true'?'Para llevar':p.impreso?'Comanda impresa':'En cola de cocina'}`));
        if (p.aviso_celiaco) card.append(el('strong','⚠️ Contiene plato con aviso de celiaquía','pl-celiaco-chip'));
        if (!foodtruck) {
          card.append(el('strong',p.modalidad==='domicilio'?'Envío a domicilio':'Retira en el local'));
          if(p.direccion) card.append(el('small',p.direccion+(p.piso_depto?' · '+p.piso_depto:'')));
          if(p.telefono) card.append(el('small','Tel.: '+p.telefono));
        }
        if (p.notas) card.append(el('small',`Indicaciones: ${p.notas}`));
        card.append(el('div',money(Number(p.total))+(p.cobrado?` · ${p.pago}`:' · PENDIENTE'),'pl-pedido-total'));
        const actions=el('div',undefined,'pl-pedido-actions');
        if (foodtruck && panel.dataset.ticketTemplate && p.estado !== 'cancelado') {
          const form=el('form');
          form.method='post';
          form.action=panel.dataset.ticketTemplate.replace('999999',p.id);
          form.target='_blank';
          const token=el('input');
          token.type='hidden';
          token.name='csrfmiddlewaretoken';
          token.value=csrf();
          const ticket=el('button','Imprimir ticket','pl-pedido-ticket');
          ticket.type='submit';
          form.append(token,ticket);
          actions.append(form);
        }
        if (!p.cobrado && p.estado!=='cancelado') {
          const select=el('select');
          [['efectivo','Efectivo'],['debito','Débito'],['mercadopago','Mercado Pago']].forEach(([value,name])=>{const opt=el('option',name);opt.value=value;select.append(opt);});
          const btn=el('button','Registrar cobro');btn.type='button';
          btn.onclick=async()=>{if(!confirm(`¿Registrar el cobro del pedido #${p.id} por ${select.options[select.selectedIndex].text}?`))return;
            btn.disabled=true;try{await api(panel.dataset.chargeTemplate.replace('999999',p.id),{pago:select.value});notify('Cobro registrado.');await loadHistory();}
            catch(e){notify(e.message,true);btn.disabled=false;}};
          actions.append(select,btn);
        }
        if(p.estado==='preparacion'){
          const btn=el('button','✓ Listo');btn.type='button';
          btn.onclick=async()=>{btn.disabled=true;try{await api(panel.dataset.statusTemplate.replace('999999',p.id),{estado:'listo'});await loadHistory();}catch(e){notify(e.message,true);btn.disabled=false;}};
          actions.append(btn);
        }
        if (p.cobrado && p.estado !== 'cancelado' && panel.dataset.fiscalTemplate) {
          const fiscalBtn=el('button','Facturar * (ARCA)');fiscalBtn.type='button';
          fiscalBtn.onclick=async()=>{
            if (!window.SterakFiscal5J) return notify('Falta el módulo fiscal 5J.',true);
            const receptor=await window.SterakFiscal5J.pedirReceptor();
            if(!receptor) return;
            if(!confirm(`¿Confirmás solicitar un CAE de HOMOLOGACIÓN para el pedido #${p.id}?`)) return;
            fiscalBtn.disabled=true;
            try {
              const respuesta=await api(panel.dataset.fiscalTemplate.replace('999999',p.id),
                {...receptor,confirmacion:'FACTURAR_CON_ASTERISCO'});
              notify(`Factura ${respuesta.tipo} de HOMOLOGACIÓN autorizada. CAE ${respuesta.cae}.`);
              await loadHistory();
            }catch(e){notify(e.message+' Revisá el historial fiscal antes de reintentar.',true);fiscalBtn.disabled=false;}
          };
          actions.append(fiscalBtn);
        }
        if(p.estado==='listo'&&p.cobrado&&(p.impreso||panel.dataset.sinImpresora==='true')){
          const btn=el('button','Entregado');btn.type='button';
          btn.onclick=async()=>{btn.disabled=true;try{await api(panel.dataset.statusTemplate.replace('999999',p.id),{estado:'entregado'});await loadHistory();}catch(e){notify(e.message,true);btn.disabled=false;}};
          actions.append(btn);
        }
        card.append(actions);historial.append(card);
      });
    } catch(e) {
      historial.replaceChildren(el('p',e.message));
      if (!catalogo.querySelector('.pl-producto')) {
        catalogo.replaceChildren(el('p', 'No pudimos cargar el menú: ' + e.message));
        if (foodtruck) habilitarRecargaCatalogo();
      }
    }
  }
  function open(){
    focoAnterior=document.activeElement;
    panel.hidden=false;
    panel.setAttribute('aria-hidden','false');
    document.body.style.overflow='hidden';
    categoriaActual='Todas';
    buscador.value='';
    if (unidadesPedido) unidadesPedido.value='1';
    cambiarVista('nuevo');
    catalogo.replaceChildren(el('p','Cargando menú…'));
    renderCart();
    loadHistory();
  }
  $('pl-tab-nuevo').addEventListener('click',()=>cambiarVista('nuevo'));
  $('pl-tab-historial').addEventListener('click',()=>{cambiarVista('historial');loadHistory();});
  function close(){panel.hidden=true;panel.setAttribute('aria-hidden','true');document.body.style.overflow='';cerrarConfigurador();focoAnterior?.focus?.();}
  abrir.addEventListener('click',open);
  panel.querySelectorAll('[data-pl-close]').forEach(b=>b.addEventListener('click',close));
  document.addEventListener('keydown',e=>{if(!panel.hidden&&e.key==='Escape'){
    if (!configurador.hidden) { cerrarConfigurador(); if (foodtruck) buscador.focus(); }
    else if (document.activeElement===buscador && buscador.value) {buscador.value='';renderCatalogo();}
    else close();
  }});
  pedidoCeliaco.addEventListener('change', renderCart);
  panel.querySelectorAll('input[name="pl-modalidad"]').forEach(e=>e.addEventListener('change',renderCart));
  // Buscar sin sacar la mano del teclado. No interceptar teclas al cobrar
  // ni al escribir indicaciones para cocina.
  buscador.addEventListener('input', () => {
    if (buscador.value.trim() && categoriaActual !== 'Todas') {
      categoriaActual = 'Todas'; renderCategorias();
    }
    renderCatalogo();
  });
  if (limpiarBusqueda) limpiarBusqueda.addEventListener('click', (event) => {
    event.preventDefault(); buscador.value=''; renderCatalogo(); buscador.focus();
  });
  if (foodtruck) {
    unidadesPedido.addEventListener('keydown', event => {
      if (event.key !== 'Enter' || event.isComposing || event.repeat) return;
      event.preventDefault();
      if (cantidadValida()) buscador.focus();
    });
    pago.addEventListener('keydown', event => {
      if (event.key !== 'Enter' || event.isComposing || event.repeat || !cart.size) return;
      event.preventDefault();
      submit.focus();
    });
    catalogo.addEventListener('keydown', event => {
      const actual = event.target.closest('.pl-producto');
      if (!actual) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        (event.key === 'ArrowDown' ? actual.nextElementSibling : actual.previousElementSibling || buscador)?.focus();
      }
      if (event.key === 'Enter' && event.repeat) event.preventDefault();
    });
    grupos.addEventListener('keydown', event => {
      if (event.key !== 'Enter' || event.isComposing || event.repeat) return;
      event.preventDefault();
      if (event.target.matches('input[type=radio]')) event.target.click();
      const pendiente = [...grupos.querySelectorAll('fieldset')].find(g => g.querySelector('input[type=radio]') && !g.querySelector(':checked'));
      (pendiente?.querySelector('input') || $('pl-config-agregar')).focus();
    });
  }
  buscador.addEventListener('keydown', event => {
    if (event.isComposing || !configurador.hidden || busy) return;
    const botones = catalogo.querySelectorAll('button.pl-producto');
    if (foodtruck && event.key === 'ArrowDown') {
      event.preventDefault();
      botones[0]?.focus();
      return;
    }
    if (event.key !== 'Enter' || event.repeat) return;
    event.preventDefault();
    const consulta = lower(buscador.value.trim());
    if (!consulta) {
      if (foodtruck && cart.size) pago.focus();
      return;
    }
    const coincidencias = productosFiltrados();
    if (!foodtruck) {
      if (coincidencias.length === 1) botones[0]?.click();
      return;
    }
    // Priorizar el código exacto, incluso si hay otros códigos que lo contienen.
    const exactos = coincidencias.filter(p => lower(p.codigo) === consulta);
    const elegibles = exactos.length ? exactos : coincidencias;
    if (elegibles.length === 1) {
      elegirProducto(elegibles[0]);
    } else if (elegibles.length > 1) {
      notify('Hay varias coincidencias. Elegí un producto con las flechas y Enter.');
      botones[0]?.focus();
    } else notify('No encontramos ese producto en este mostrador.', true);
  });
  document.addEventListener('keydown', (event) => {
    if (panel.hidden || vistaNueva.hidden || !configurador.hidden) return;
    if (event.key !== '/' && !(event.ctrlKey && event.key.toLowerCase() === 'k')) return;
    const activo = document.activeElement;
    if (activo && activo.matches('input, textarea, select, [contenteditable="true"]')) return;
    event.preventDefault(); buscador.focus(); buscador.select();
  });
  $('pl-actualizar').addEventListener('click',loadHistory);
  $('pl-config-cancelar').addEventListener('click',()=>{cerrarConfigurador(); if(foodtruck) buscador.focus();});
  $('pl-config-agregar').addEventListener('click',()=>{
    if(!elegido)return;
    const {seleccion,faltante}=opcionesElegidas();
    if(faltante)return notify('Elegí: '+faltante+' para '+elegido.nombre+'.',true);
    if(precioFinal(elegido,seleccion)<=0)return notify('El precio del producto no es válido.',true);
    agregarItem(elegido,seleccion,$('pl-aviso-celiaco').checked);
  });
  submit.addEventListener('keydown', event => { if (event.repeat && event.key === 'Enter') event.preventDefault(); });
  submit.addEventListener('click',async()=>{
    if(busy||!cart.size)return;
    if(!foodtruck&&!panel.querySelector('input[name="pl-modalidad"]:checked'))return notify('Elegí si retira o recibe a domicilio.',true);
    busy=true;submit.disabled=true;notify(foodtruck?'Guardando pedido…':'Guardando pedido y preparando comanda…');
    const modalidad=foodtruck ? 'retiro' : panel.querySelector('input[name="pl-modalidad"]:checked')?.value || 'retiro';
    const data={cliente:$('pl-cliente').value,telefono:$('pl-telefono')?.value || '',
      modalidad,direccion:$('pl-direccion')?.value || '',piso_depto:$('pl-piso')?.value || '',recordar_cliente:!!$('pl-recordar')?.checked,
      notas:$('pl-notas').value,pago:$('pl-pago').value,
      items:[...cart.values()].map(i=>({producto_id:i.producto.id,cantidad:i.cantidad,
        opciones:i.opciones,aviso_celiaco:tieneAlertaCeliaco(i)}))};
    try {
      solicitud ||= nuevaSolicitud();
      data.solicitud_id = solicitud;
      const result=await api(panel.dataset.createUrl,data);
      solicitud = null;
      const mensaje = foodtruck ? 'Podés imprimir el ticket desde el historial.' : 'Enviado a la cola de cocina.';
      notify(`Pedido ${result.numero_mostrador ?? '#' + result.pedido_id} guardado. ${result.duplicado?'Sin duplicar.':mensaje}`);
      cart.clear();$('pl-cliente').value='';if ($('pl-telefono')) $('pl-telefono').value='';if (!foodtruck) window.sfR25ResetPosDelivery?.();$('pl-notas').value='';$('pl-pago').value='pendiente';pedidoCeliaco.checked=false;
      renderCart();cambiarVista('historial');
      if (foodtruck) $('pl-tab-nuevo').focus();
      if (foodtruck) window.dispatchEvent(new Event('foodtruck-pedido-guardado'));
      await loadHistory();
    } catch(e){notify(e.message+' Podés reintentar sin duplicar el pedido.',true);}
    finally{busy=false;renderCart();}
  });
  // Después de editar un producto en el panel, refrescamos nombres, opciones y precios desde DB.
  window.addEventListener('salon-catalogo-actualizado',()=>{if(!panel.hidden)loadHistory();});
})();


/* =====================================================
   BUFFET · salon_cuentas_modal.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood · Cuentas corrientes dentro de Salón POS, sin iframe ni pestaña externa. */
(function () {
  'use strict';
  const abrir = document.getElementById('salon-abrir-cuentas');
  const modal = document.getElementById('salon-cuentas-dialog');
  const contenido = document.getElementById('sc-dialog-content');
  if (!abrir || !modal || !contenido) return;
  const cerrarBtn = modal.querySelector('.sc-dialog__close');
  let focoPrevio = null;
  let peticion = null;
  let secuencia = 0;

  function cerrar() {
    if (modal.hidden) return;
    modal.hidden = true;
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (peticion) { peticion.abort(); peticion = null; }
    secuencia++;
    if (focoPrevio && focoPrevio.isConnected) focoPrevio.focus();
  }

  function estado(mensaje, error) {
    contenido.replaceChildren();
    const aviso = document.createElement('div');
    aviso.className = 'sc-dialog__status' + (error ? ' is-error' : '');
    aviso.setAttribute('role', error ? 'alert' : 'status');
    aviso.textContent = mensaje;
    contenido.appendChild(aviso);
    if (error) {
      const intentar = document.createElement('button');
      intentar.type = 'button';
      intentar.className = 'sc-dialog__retry';
      intentar.textContent = 'Reintentar';
      intentar.addEventListener('click', cargar);
      contenido.appendChild(intentar);
    }
  }

  async function cargar() {
    if (peticion) peticion.abort();
    const actual = ++secuencia;
    peticion = new AbortController();
    const controlador = peticion;
    estado('Cargando cuentas corrientes…', false);
    try {
      const respuesta = await fetch(contenido.dataset.src, {
        method: 'GET',
        credentials: 'same-origin',
        headers: {'X-Requested-With': 'XMLHttpRequest'},
        signal: controlador.signal,
        cache: 'no-store'
      });
      if (respuesta.redirected || respuesta.status === 401 || respuesta.status === 403) {
        throw new Error('Tu sesión venció. Volvé a iniciar sesión desde el panel.');
      }
      if (!respuesta.ok) throw new Error('No se pudieron cargar las cuentas (HTTP ' + respuesta.status + ').');
      const documento = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
      const panel = documento.getElementById('tab-cuentas');
      if (!panel) throw new Error('No se recibió la sección de Cuentas. Revisá tu sesión.');
      if (actual !== secuencia || modal.hidden) return;
      contenido.replaceChildren(panel);
      panel.style.display = 'block';
      if (typeof window.sterakInitBuscadorCuentas === 'function') window.sterakInitBuscadorCuentas();
      if (typeof window.sterakInitAjaxCuentas === 'function') window.sterakInitAjaxCuentas();
    } catch (error) {
      if (error.name !== 'AbortError' && actual === secuencia && !modal.hidden) {
        estado(error.message || 'No se pudieron cargar las cuentas.', true);
      }
    } finally {
      if (peticion === controlador) peticion = null;
    }
  }

  function mostrar() {
    if (!modal.hidden) return;
    focoPrevio = document.activeElement;
    modal.hidden = false;
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    cerrarBtn.focus();
    cargar(); // obtener siempre saldos recientes, no cargar cuentas durante el inicio del Salón
  }

  abrir.addEventListener('click', mostrar);
  modal.querySelectorAll('[data-sc-cerrar]').forEach(function (elemento) {
    elemento.addEventListener('click', cerrar);
  });
  document.addEventListener('keydown', function (event) {
    if (modal.hidden) return;
    if (event.key === 'Escape') { event.preventDefault(); cerrar(); return; }
    if (event.key !== 'Tab') return;
    const visibles = Array.from(modal.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled])'))
      .filter(function (elemento) { return elemento.getClientRects().length > 0 && elemento.tabIndex !== -1; });
    if (!visibles.length) return;
    if (event.shiftKey && document.activeElement === visibles[0]) { event.preventDefault(); visibles[visibles.length-1].focus(); }
    else if (!event.shiftKey && document.activeElement === visibles[visibles.length-1]) { event.preventDefault(); visibles[0].focus(); }
  });
})();


/* =====================================================
   BUFFET · salon_profesional.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood | Paso 2A — Filtros y estado del Salón.
   Este módulo SOLO consulta los botones que actualiza script.js.
   No interpreta importes, no guarda cuentas, no imprime ni realiza cobros.
   Se carga después del script.js original: sus listeners de mesa permanecen intactos.
*/
(function () {
  'use strict';

  var salon = document.getElementById('salon-pos');
  var grillas = document.getElementById('sf-salon-grillas');
  var grilla = document.getElementById('grilla-mesas');
  if (!salon || !grillas) return;

  var filtros = Array.prototype.slice.call(salon.querySelectorAll('[data-sf-filtro-mesa]'));
  var total = document.getElementById('sf-salon-total-mesas');
  var ocupadas = document.getElementById('sf-salon-mesas-ocupadas');
  var libres = document.getElementById('sf-salon-mesas-libres');
  var visibles = document.getElementById('sf-salon-mesas-visibles');
  var sinResultados = document.getElementById('sf-salon-sin-resultados');
  var filtroActual = 'todas';
  var redibujoPendiente = false;

  function estaOcupada(mesa) {
    // script.js agrega estas clases cuando la cuenta tiene productos.
    return mesa.matches('.is-ocupada, .mesa-ocupada, .sf12-desktop');
  }

  function actualizarVista() {
    redibujoPendiente = false;
    var mesas = grillas.querySelectorAll('button[data-mesa]');
    var totalOcupadas = 0;
    var totalVisibles = 0;
    var totalConfiguradas = 0;
    Array.prototype.forEach.call(mesas, function (mesa) {
      var ocupada = estaOcupada(mesa);
      var habilitada = mesa.dataset.sfFueraConfiguracion !== '1' || ocupada;
      if (habilitada) totalConfiguradas += 1;
      if (habilitada && ocupada) totalOcupadas += 1;
      var conNombre = mesa.dataset.sfNombreMesa === '1';
      var mostrar = habilitada && (filtroActual === 'todas' ||
        (filtroActual === 'cuenta' && conNombre) ||
        (filtroActual === 'ocupadas' && ocupada) ||
        (filtroActual === 'libres' && !ocupada));
      // hidden no modifica los eventos ni el contenido de ninguna mesa.
      mesa.hidden = !mostrar;
      if (mostrar) {
        totalVisibles += 1;
      }
    });
    grilla.hidden = totalVisibles === 0;
    ajustarGrilla(totalVisibles);
    if (total) total.textContent = String(totalConfiguradas);
    if (ocupadas) ocupadas.textContent = String(totalOcupadas);
    if (libres) libres.textContent = String(totalConfiguradas - totalOcupadas);
    if (visibles) visibles.textContent = 'Mostrando ' + totalVisibles + ' de ' + totalConfiguradas + ' mesas';
    if (sinResultados) sinResultados.hidden = totalVisibles !== 0;
  }

  // Ajusta la densidad al espacio útil. El mínimo legible permite scroll real
  // en pantallas pequeñas o configuraciones extraordinariamente grandes.
  function ajustarGrilla(cantidad) {
    if (!cantidad || grilla.classList.contains('sf-salon-plano')) return;
    var ancho = grilla.clientWidth;
    var alto = Math.max(0, window.innerHeight - grilla.getBoundingClientRect().top - window.scrollY - 36);
    if (!ancho) return;
    var minimo = salon.dataset.tamanoNumeradas === 'grande' ? 126 : salon.dataset.tamanoNumeradas === 'mediano' ? 96 : 78;
    var maxColumnas = Math.max(1, Math.floor((ancho + 5) / (minimo + 5)));
    var columnas = Math.min(cantidad, maxColumnas, Math.max(1, Math.floor(ancho / (minimo + 20))));
    var filas = Math.ceil(cantidad / columnas);
    while (columnas < Math.min(cantidad, maxColumnas) && filas * 52 + (filas - 1) * 5 > alto) {
      columnas += 1;
      filas = Math.ceil(cantidad / columnas);
    }
    var altura = Math.max(52, Math.min(84, Math.floor((alto - (filas - 1) * 5) / filas)));
    grilla.style.setProperty('--sf-mesas-columnas', columnas);
    grilla.style.setProperty('--sf-mesas-alto', altura + 'px');
  }

  function programarVista() {
    // script.js actualiza varias clases y contenidos en la misma operación.
    // Un solo render evita cálculos redundantes y conserva la velocidad del POS.
    if (redibujoPendiente) return;
    redibujoPendiente = true;
    window.requestAnimationFrame(actualizarVista);
  }

  filtros.forEach(function (boton) {
    boton.addEventListener('click', function () {
      filtroActual = boton.getAttribute('data-sf-filtro-mesa') || 'todas';
      filtros.forEach(function (otro) {
        otro.setAttribute('aria-pressed', otro === boton ? 'true' : 'false');
      });
      programarVista();
    });
  });

  // Detecta actualizaciones provenientes del POS o de nuevos pedidos online.
  // No observa el atributo hidden para evitar bucles con nuestro filtrado.
  if (window.MutationObserver) {
    var observador = new MutationObserver(programarVista);
    observador.observe(grillas, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ['class']
    });
  }
  document.addEventListener('sf:salon-layout-actualizado', programarVista);
  window.addEventListener('resize', programarVista);
  if (window.ResizeObserver) {
    var anchoAnterior = 0;
    new ResizeObserver(function () {
      if (grilla.clientWidth !== anchoAnterior) {
        anchoAnterior = grilla.clientWidth;
        programarVista();
      }
    }).observe(grilla);
  }
  actualizarVista();
})();


/* =====================================================
   BUFFET · mesas_remotas_6f12.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 6F.12A - mostrar mesas espejo de Desktop en Web SIN copiarlas
   al estado localStorage del POS. Bloquear clicks en mesas del espejo. */
(function () {
  'use strict';
  var salon = document.getElementById('salon-pos');
  if (!salon || (salon.hasAttribute('data-backup-url') && salon.getAttribute('data-sf12-web-shared') !== '1')) return; // solo web; Desktop nunca
  var header = salon.querySelector('.salon-pos__header');
  if (!header) return;
  var aviso = document.createElement('div');
  aviso.className = 'sf12-mensaje';
  aviso.setAttribute('role', 'status');
  aviso.textContent = 'Consultando mesas de Desktop…';
  header.appendChild(aviso);
  var remotas = Object.create(null);
  var storageKey = 'sistemasm_salon_cuentas_v2';
  var modalAbierto = false;

  function abiertaEnWeb(numero) {
    try {
      var c = JSON.parse(localStorage.getItem(storageKey) || '{}')[numero];
      return !!(c && Array.isArray(c.items) && c.items.some(function (i) { return Number(i.cantidad) > 0; }));
    } catch (_) { return false; }
  }

  function dinero(n) {
    var a = Number(n);
    if (!Number.isFinite(a)) return String(n);
    return '$' + a.toLocaleString('es-AR', {maximumFractionDigits: 2});
  }

  function detalle(numero) {
    if (modalAbierto || !remotas[numero]) return;
    var datos = remotas[numero];
    var mesa = datos.mesa;
    var lineas = [
      'Equipo: ' + datos.etiqueta,
      'Conexión: ' + (datos.conectada ? 'En línea' : 'Sin conexión / estado anterior'),
      'Última actualización: ' + datos.actualizado,
      'Mozo: ' + (mesa.mozo || 'Sin asignar'),
      ''
    ];
    (mesa.items || []).forEach(function (item) {
      lineas.push(String(item.cantidad) + 'x ' + String(item.nombre) + ' — ' + dinero(Number(item.cantidad) * Number(item.precio)));
    });
    lineas.push('', 'TOTAL DE REFERENCIA: ' + dinero(mesa.total),
      '', 'SOLO CONSULTA: cobrala o modificala desde Desktop.');
    if (abiertaEnWeb(numero)) lineas.unshift('ATENCIÓN: esta mesa también tiene datos locales en Web. No operes ambas versiones a la vez.', '');
    if (window.Swal && window.Swal.fire) {
      modalAbierto = true;
      window.Swal.fire({title: 'Mesa ' + numero + ' · Desktop', text: lineas.join('\n'),
        confirmButtonText: 'Cerrar', width: '480px',
        background: 'var(--card-bg)', color: 'var(--text-color)'}).finally(function () {modalAbierto = false;});
    } else window.alert(lineas.join('\n'));
  }

  function marcar() {
    Array.prototype.forEach.call(salon.querySelectorAll('button[data-mesa]'), function (boton) {
      var numero = String(boton.getAttribute('data-mesa'));
      var info = remotas[numero];
      boton.classList.toggle('sf12-desktop', !!info);
      boton.classList.toggle('sf12-conflicto', !!info && abiertaEnWeb(numero));
      if (info) {
        boton.setAttribute('data-sf12-etiqueta', (info.conectada ? 'DESKTOP' : 'DESKTOP SIN CONEXIÓN') + ' · ' + dinero(info.mesa.total));
        boton.setAttribute('title', 'Mesa ocupada en Desktop: solo consulta; abrir para ver detalle');
      } else if (boton.hasAttribute('data-sf12-etiqueta')) {
        boton.removeAttribute('data-sf12-etiqueta');
        boton.removeAttribute('title');
      }
    });
  }

  function actualizar(data) {
    if (!data || data.status !== 'ok' || !Array.isArray(data.dispositivos)) throw Error('Datos de sincronización inválidos');
    var entradas = Object.create(null), repetidas = 0, stale = 0;
    data.dispositivos.forEach(function (d) {
      if (!d || !d.mesas) return;
      Object.keys(d.mesas).forEach(function (numero) {
        var mesa = d.mesas[numero];
        if (!mesa || !Array.isArray(mesa.items) || mesa.items.length === 0) return;
        if (entradas[numero]) {repetidas++; return;}
        entradas[numero] = {mesa: mesa, etiqueta: d.etiqueta || 'PC', conectado: !!d.conectada,
          conectada: !!d.conectada, actualizado: d.actualizado || '?'};
        if (!d.conectada) stale++;
      });
    });
    remotas = entradas;
    marcar();
    var cantidad = Object.keys(entradas).length;
    var conflictosWeb = Object.keys(entradas).filter(abiertaEnWeb).length;
    aviso.textContent = cantidad ? 'Desktop: ' + cantidad + ' mesa(s) · solo consulta' +
      (stale ? ' · ' + stale + ' sin conexión' : '') +
      (conflictosWeb || repetidas ? ' · ATENCIÓN: ' + (conflictosWeb + repetidas) + ' conflicto(s)' : '')
      : 'Desktop: sin mesas abiertas sincronizadas';
    aviso.classList.toggle('sf12-alerta', !!(conflictosWeb || repetidas || stale));
  }

  function consultar() {
    if (document.hidden) return;
    fetch('/salon/api/mesas-desktop-6f12/', {credentials:'same-origin', cache:'no-store'})
      .then(function (res) {return res.json().catch(function(){return {};}).then(function(d) {
        if (!res.ok) throw Error(d.error || 'HTTP ' + res.status);
        return d;
      });})
      .then(actualizar)
      .catch(function(error) {aviso.textContent = 'Desktop: sincronización no disponible (' + error.message + ')';
        aviso.classList.add('sf12-alerta');});
  }

  salon.addEventListener('click', function (e) {
    var boton = e.target.closest && e.target.closest('button[data-mesa]');
    if (!boton) return;
    var numero = String(boton.getAttribute('data-mesa'));
    if (!remotas[numero]) return;
    e.preventDefault(); e.stopImmediatePropagation();
    detalle(numero);
  }, true);

  var rapida = document.getElementById('input-mesa-rapida');
  if (rapida) rapida.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter') return;
    var numero = String(Number(rapida.value));
    if (!remotas[numero]) return;
    e.preventDefault(); e.stopImmediatePropagation();
    detalle(numero);
  }, true);
  var observer;
  if (window.MutationObserver) {
    var grid = document.getElementById('sf-salon-grillas');
    if (grid) {
      observer = new MutationObserver(function() { marcar(); });
      observer.observe(grid, {childList:true, subtree:true});
    }
  }
  consultar();
  setInterval(consultar, 15000);
})();


/* =====================================================
   BUFFET · dashboard_navegacion.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/*
 * STERAKFOOD / Dashboard: navegación de secciones.
 *
 * Por qué existe: los accesos administrativos antes ocupaban la misma barra que
 * Salón, Pedidos y Cuentas. Este módulo mantiene los IDs históricos y la función
 * global abrirTab(), pero aísla la navegación del script del menú público.
 * No hace llamadas al servidor ni interviene en ventas, pagos o pedidos.
 */
(function () {
    'use strict';

    var nav = document.getElementById('sf-panel-nav');
    if (!nav) return;

    var panel = document.querySelector('.sf-dash-panel');
    var more = document.getElementById('sf-panel-nav-more');
    var toggle = document.getElementById('sf-panel-nav-toggle');
    var menu = document.getElementById('sf-panel-nav-menu');
    var STORAGE_KEY = 'tabDashboardActiva';  // Compatibilidad con enlaces de Salón.

    function cerrarMenu(devolverFoco) {
        if (!menu || !toggle) return;
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
        if (devolverFoco) toggle.focus();
    }

    function abrirMenu() {
        menu.hidden = false;
        toggle.setAttribute('aria-expanded', 'true');
        ajustarMenu();
    }

    function ajustarMenu() {
        if (menu.hidden) return;
        menu.style.marginLeft = '0';
        var rect = menu.getBoundingClientRect();
        var ajuste = Math.max(0, 8 - rect.left) - Math.max(0, rect.right - window.innerWidth + 8);
        menu.style.marginLeft = ajuste + 'px';
    }
    window.addEventListener('resize', ajustarMenu);

    function existeTab(nombre) {
        var tab = document.getElementById('tab-' + nombre);
        return Boolean(tab && panel.contains(tab));
    }

    // Es público porque los enlaces y acciones existentes llaman a abrirTab().
    // Si un parámetro ?tab= está mal, no escondemos todas las secciones.
    window.sterakPanelNavAbrir = function (nombre) {
        if (!existeTab(nombre)) return false;

        panel.querySelectorAll('.tab-content').forEach(function (tab) {
            tab.style.display = tab.id === 'tab-' + nombre ? 'block' : 'none';
        });
        nav.querySelectorAll('.panel-tab-btn, .sf-panel-nav__subitem').forEach(function (item) {
            var activa = item.id === 'btn-tab-' + (nombre === 'cuentas' ? 'caja' : nombre);
            item.classList.toggle('active', activa);
            if (item.tagName === 'BUTTON') item.setAttribute('aria-current', activa ? 'page' : 'false');
        });

        var actual = document.getElementById('btn-tab-' + nombre);
        toggle?.classList.toggle('is-section-active', Boolean(actual && menu.contains(actual)));
        cerrarMenu(menu?.contains(document.activeElement));
        try { window.localStorage.setItem(STORAGE_KEY, nombre); }
        catch (error) { /* Navegar debe seguir funcionando con almacenamiento bloqueado. */ }
        return true;
    };

    if (toggle && menu && more) {
        toggle.addEventListener('click', function () {
            if (menu.hidden) abrirMenu();
            else cerrarMenu(false);
        });

        menu.addEventListener('click', function (event) {
            if (event.target.closest('a[href]')) cerrarMenu(false);
        });

        document.addEventListener('click', function (event) {
            if (!more.contains(event.target)) cerrarMenu(false);
        });
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && !menu.hidden) cerrarMenu(true);
        });

        // Prioridades: enlace ?tab= (desde Salón) > pestaña recordada > Inicio.
    }
    var urlTab = new URLSearchParams(window.location.search).get('tab');
    var recordada = null;
    try { recordada = window.localStorage.getItem(STORAGE_KEY); }
    catch (error) { /* Navegación normal sin almacenamiento. */ }
    var inicial = existeTab(urlTab) ? urlTab : (existeTab(recordada) ? recordada : 'inicio');
    // Reutilizamos el nombre usado por los accesos existentes sin modificar
    // el script global de la web pública (miles de líneas con otras funciones).
    // Solo se reemplaza en la página del Dashboard.
    window.abrirTab = window.sterakPanelNavAbrir;
    window.sterakPanelNavAbrir(inicial);
})();


/* =====================================================
   BUFFET · herramientas_6f4.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 6F.8 — Configuración directa, sin pestañas ni botones repetidos.
 * Reubica los nodos EXISTENTES: sus eventos, datos, CSRF y guardado se conservan.
 * No crea formularios alternativos ni cambia endpoints.
 */
(function () {
  'use strict';
  function iniciar() {
    const tab = document.getElementById('tab-config');
    if (!tab || tab.dataset.sf68Listo === '1') return;
    const central = document.getElementById('sm-herramientas-central');
    const grid = central && central.querySelector('.sm-herramientas-central__grid');
    const config = document.getElementById('sm-ajustes-sistema');
    const operaciones = tab.querySelector('.sm-herramientas-operaciones');
    const impresoras = document.getElementById('sm-impresoras-panel');
    const ayuda = config && config.querySelector('.config-ayuda-v2');
    const cabecera = central && central.querySelector('.sm-herramientas-central__titulo');
    if (!central || !grid || !config || !operaciones || !impresoras || !ayuda || !cabecera) return;
    const acciones = Array.from(grid.children);
    const grupos = Array.from(config.children).filter(el => el.classList.contains('config-grupo'));
    if (acciones.length !== 9 || grupos.length !== 5 ||
        !acciones[0].matches('[data-salon-tool-open="catalogo"]') ||
        !acciones[1].matches('[data-salon-tool-open="mozos"]') ||
        !acciones[2].matches('[data-salon-tool-open="importar"]')) {
      console.warn('SterakFood 6F8: estructura desconocida. No se altera Configuración.');
      return;
    }
    const titulo = cabecera.querySelector('h2');
    if (titulo) titulo.textContent = 'Configuración';
    const descripcion = cabecera.querySelector('p');
    if (descripcion) descripcion.textContent = 'Los ajustes de tu restaurante, sin pasos de más.';
    const kicker = cabecera.querySelector('.categoria-kicker');
    if (kicker) kicker.textContent = 'STERAKFOOD';

    // Un solo recorrido de lectura. No hay una barra con cinco pestañas que
    // luego obligue a presionar otros botones para acceder a las funciones.
    let contenedor = config.querySelector('.sf65-paneles');
    const navAnterior = config.querySelector('.sf65-nav');
    if (navAnterior) navAnterior.remove();
    if (!contenedor) {
      contenedor = document.createElement('div');
      config.prepend(contenedor);
    }
    contenedor.className = 'sf68-grupos';
    contenedor.replaceChildren();
    const headerSistema = config.querySelector('.config-sistema__header');
    if (headerSistema) headerSistema.hidden = true;
    const estadoGuardado = document.getElementById('config-estado-guardado');
    if (estadoGuardado) {
      let estado = config.querySelector('.sf65-estado');
      if (!estado) { estado = document.createElement('div'); estado.className = 'sf65-estado'; }
      estado.appendChild(estadoGuardado);
      contenedor.before(estado);
    }
    function grupo(id, nombre, descripcion, plegado) {
      const sección = document.createElement(plegado ? 'details' : 'section');
      sección.className = 'sf68-grupo';
      sección.id = id;
      if (plegado) {
        const summary = document.createElement('summary');
        summary.className = 'sf68-encabezado';
        summary.textContent = nombre + ' · ' + descripcion;
        sección.appendChild(summary);
      } else {
        const head = document.createElement('div'); head.className = 'sf68-encabezado';
        const h = document.createElement('h3'); h.textContent = nombre;
        const p = document.createElement('p'); p.textContent = descripcion;
        head.append(h, p);
        sección.appendChild(head);
      }
      contenedor.appendChild(sección);
      return sección;
    }
    function accesos(destino, items) {
      const fila = document.createElement('div'); fila.className = 'sf68-accesos';
      items.filter(Boolean).forEach(el => fila.appendChild(el));
      if (fila.children.length) destino.appendChild(fila);
    }
    const operacion = grupo('sf68-operacion', 'Operación', 'Pedidos, caja, mesas y precios', false);
    accesos(operacion, [acciones[0], acciones[6]]);
    operacion.append(grupos[0], grupos[4]);
    const aviso = document.createElement('details'); aviso.className = 'sf68-ayuda';
    const avisoTexto = document.createElement('summary'); avisoTexto.textContent = 'Pedidos web sin Internet';
    aviso.append(avisoTexto, grupos[1], ayuda); operacion.appendChild(aviso);

    const menu = grupo('sf68-menu', 'Menú y apariencia', 'Productos QR, promociones y marca', false);
    accesos(menu, [acciones[4], acciones[7]]);
    menu.append(grupos[2], grupos[3]);

    const impresion = grupo('sf68-impresoras', 'Impresoras', 'Caja, cocina y barra', false);
    impresion.appendChild(impresoras); // Único acceso a la configuración existente.

    const avanzado = grupo('sf68-avanzado', 'Avanzado', 'Respaldos, importación y fiscal', true);
    const backup = operaciones.querySelector('a[href*="backup"]');
    accesos(avanzado, [acciones[2], acciones[5], backup]);
    if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') {
      const sync = document.createElement('a');
      sync.href = '/desktop/sync-6e/';
      sync.className = 'sf68-link-extra';
      sync.textContent = 'Sincronización offline';
      avanzado.appendChild(sync);
    }
    // El control de cierre de caja se encuentra en Salón: no se duplica aquí.
    grid.hidden = true;
    operaciones.hidden = true;
    tab.dataset.sf68Listo = '1';
    tab.classList.add('sf64-herramientas','sf65-ajustes','sf68-ajustes');
    // Compatibilidad con enlaces anteriores: abrir sección específica sin tabs.
    function abrirHash() {
      const id = location.hash;
      const target = id === '#sm-impresoras-panel' || id === '#sf65-impresion' ? impresion :
                     id === '#sf65-avanzado' ? avanzado : null;
      if (target === avanzado) avanzado.open = true;
      if (target && tab.offsetParent !== null) target.scrollIntoView({block:'nearest'});
    }
    window.addEventListener('hashchange', abrirHash);
    abrirHash();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
}());


/* =====================================================
   BUFFET · impresoras_6f3.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 6F3. Detecta colas de Windows SOLO en el equipo que abre el navegador.
 * La web de Render no puede consultar el hardware del servidor.
 * Sin agente local, se pueden escribir nombres Windows o IP manualmente.
 */
(function () {
  'use strict';
  const MODOS = ['caja', 'cocina', 'barra'];
  const URL = 'http://127.0.0.1:8765/desktop/operaciones/impresoras/detectadas/';
  function actualizar(form) {
    MODOS.forEach((sector) => {
      const modo = form.elements[sector + '_modo'];
      if (!modo) return;
      form.querySelectorAll('[data-sf6f3-sector="' + sector + '"]').forEach((el) => {
        el.hidden = el.dataset.sf6f3Mostrar !== modo.value;
      });
    });
  }
  function detectadas(form, impresoras) {
    MODOS.forEach((sector) => {
      const select = form.querySelector('[data-sf6f3-select="' + sector + '"]');
      if (!select) return;
      const input = form.elements[sector + '_windows'];
      const actual = input ? input.value : '';
      select.replaceChildren();
      const vacio = new Option(impresoras.length ? 'Seleccionar impresora instalada…' : 'No se encontraron impresoras', '');
      select.add(vacio);
      let encontrado = false;
      impresoras.forEach((p) => {
        const nombre = String(p.nombre || '').slice(0, 120);
        if (!nombre) return;
        const texto = nombre + ' · ' + (p.conexion || 'Windows');
        const opcion = new Option(texto, nombre);
        select.add(opcion);
        if (nombre === actual) encontrado = true;
      });
      if (actual && !encontrado) select.add(new Option(actual + ' (configurada)', actual));
      if (actual) select.value = actual;
      select.onchange = () => { if (input && select.value) input.value = select.value; };
    });
  }
  window.SterakPrinter6F3 = {refresh: actualizar};
  function init() {
    document.querySelectorAll('#sm-impresoras-form, #op-impresoras-form, #sf6f3-desktop-form').forEach((form) => {
      MODOS.forEach((s) => form.elements[s + '_modo']?.addEventListener('change', () => actualizar(form)));
      actualizar(form);
      const btn = form.querySelector('[data-sf6f3-buscar]');
      const aviso = form.querySelector('[data-sf6f3-estado]');
      if (!btn) return;
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        if (aviso) aviso.textContent = 'Buscando impresoras instaladas en esta PC…';
        try {
          const resp = await fetch(URL, {method: 'GET', mode: 'cors', credentials: (location.hostname === '127.0.0.1' || location.hostname === 'localhost') ? 'same-origin' : 'omit', cache: 'no-store'});
          const info = await resp.json();
          if (!resp.ok || !info.ok) throw new Error(info.mensaje || 'No se pudo consultar Windows.');
          detectadas(form, Array.isArray(info.impresoras) ? info.impresoras : []);
          if (aviso) aviso.textContent = (info.impresoras || []).length + ' impresoras instaladas encontradas. ' + (info.advertencia || '');
        } catch (err) {
          if (aviso) aviso.textContent = 'No se pudo conectar con Desktop en esta PC. Abrilo o ingresá el nombre / IP manualmente.';
        } finally { btn.disabled = false; }
      });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();


/* =====================================================
   BUFFET · impresoras_6f6.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 6F.6 — Vista de impresión compacta, sin alterar el guardado ni la API.
 * Conserva los elementos con name y data-sf6f3-* para compatibilidad 6F.3.
 */
(function () {
  'use strict';
  const SECTORES = [
    ['caja', 'Caja', 'Ticket para el cliente'],
    ['cocina', 'Cocina', 'Comanda sin precios'],
    ['barra', 'Barra', 'Opcional'],
  ];
  function element(tag, cls, contenido) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (contenido) node.textContent = contenido;
    return node;
  }
  function cambiarEtiqueta(label, text) {
    if (!label) return;
    for (const node of label.childNodes) {
      if (node.nodeType === 3 && node.textContent.trim()) {
        node.textContent = text;
        return;
      }
    }
  }
  function preparar(form) {
    if (!form || form.dataset.sf66Ready === '1') return;
    // No crear un formulario nuevo: reubicamos los controles que ya guarda Django.
    if (!SECTORES.every(([sector]) => form.elements[sector + '_modo'])) return;
    form.dataset.sf66Ready = '1';
    form.classList.add('sf66-ready');
    const tools = form.querySelector('.sf6f3-tools');
    if (tools) {
      tools.classList.add('sf66-tools');
      const button = tools.querySelector('[data-sf6f3-buscar]');
      if (button) button.textContent = 'Detectar impresoras de Windows';
      const output = tools.querySelector('[data-sf6f3-estado]');
      if (output) output.textContent = 'USB, red o Wi-Fi instaladas en esta computadora';
    }
    const general = form.elements.ancho_ticket?.closest('label');
    let ultimaTarjeta = null;
    SECTORES.forEach(([sector, nombre, descripcion]) => {
      const modo = form.elements[sector + '_modo'];
      const modoLabel = modo?.closest('label');
      if (!modoLabel) return;
      const labels = Array.from(form.querySelectorAll('[data-sf6f3-sector="' + sector + '"]'));
      const card = element('section', 'sf66-card');
      card.dataset.sf66Sector = sector;
      const titulo = element('div', 'sf66-card-title');
      titulo.append(element('strong', '', nombre), element('small', '', descripcion));
      const body = element('div', 'sf66-card-body');
      const target = element('div', 'sf66-card-target');
      cambiarEtiqueta(modoLabel, 'Conexión');
      modo.querySelectorAll('option').forEach((opt) => {
        if (opt.value === 'windows') opt.textContent = 'Impresora de Windows';
        if (opt.value === 'tcp') opt.textContent = 'Conectar por IP';
        if (opt.value === 'off') opt.textContent = 'Sin impresora';
      });
      body.append(modoLabel, target);
      labels.forEach((label) => {
        if (label.dataset.sf6f3Mostrar === 'tcp') cambiarEtiqueta(label, 'Dirección IP · puerto 9100');
        else if (label.querySelector('select')) cambiarEtiqueta(label, 'Elegí la impresora');
        else cambiarEtiqueta(label, 'Nombre exacto de Windows');
        target.append(label);
      });
      const manual = labels.find((el) => Boolean(el.querySelector('input[name="' + sector + '_windows"]')));
      if (manual) {
        manual.classList.add('sf66-manual');
        const toggle = element('button', 'sf66-manual-toggle', '¿No aparece? Escribir nombre');
        toggle.type = 'button';
        toggle.setAttribute('aria-expanded', 'false');
        toggle.addEventListener('click', () => {
          const expanded = toggle.getAttribute('aria-expanded') !== 'true';
          toggle.setAttribute('aria-expanded', String(expanded));
          toggle.textContent = expanded ? 'Ocultar nombre manual' : '¿No aparece? Escribir nombre';
          refrescar(form);
          if (expanded) manual.querySelector('input')?.focus();
        });
        target.append(toggle);
      }
      const hint = element('p', 'sf66-off-hint', 'No se enviarán trabajos a este destino.');
      target.append(hint);
      card.append(titulo, body);
      if (ultimaTarjeta) ultimaTarjeta.after(card);
      else if (tools) tools.after(card);
      else form.prepend(card);
      ultimaTarjeta = card;
      modo.addEventListener('change', () => refrescar(form));
    });
    if (general) {
      general.classList.add('sf66-general');
      cambiarEtiqueta(general, 'Ancho del ticket');
    }
    // Formulario web: el agente SM antiguo queda invisible, pero su elemento
    // permanece en DOM porque el JS heredado sigue registrando su listener.
    const modal = form.closest('#sm-impresoras-dialogo');
    if (modal) {
      const subtitle = modal.querySelector('.sm-impresoras__cabecera p');
      if (subtitle) subtitle.textContent = 'Caja, cocina y barra. Elegí cómo se conecta cada impresora.';
    }
    refrescar(form);
  }
  function refrescar(form) {
    if (!form || form.dataset.sf66Ready !== '1') return;
    SECTORES.forEach(([sector]) => {
      const modo = form.elements[sector + '_modo'];
      const card = form.querySelector('[data-sf66-sector="' + sector + '"]');
      if (!modo || !card) return;
      card.dataset.sf66Mode = modo.value;
      const manual = card.querySelector('.sf66-manual');
      const btn = card.querySelector('.sf66-manual-toggle');
      card.querySelectorAll('[data-sf6f3-sector]').forEach((label) => {
        let visible = label.dataset.sf6f3Mostrar === modo.value;
        if (label === manual) visible = visible && btn?.getAttribute('aria-expanded') === 'true';
        label.hidden = !visible;
        label.style.display = visible ? '' : 'none';
        label.querySelectorAll('input,select').forEach((input) => {
          // Solo afecta a los campos visuales. No deshabilitamos inputs,
          // para conservar sus valores al cambiar de método de conexión.
          input.setAttribute('aria-hidden', visible ? 'false' : 'true');
          input.tabIndex = visible ? 0 : -1;
        });
      });
      if (btn) btn.hidden = modo.value !== 'windows';
      const hint = card.querySelector('.sf66-off-hint');
      if (hint) hint.hidden = modo.value !== 'off';
    });
    // El detector de Windows no aporta nada si todos usan IP o están apagados.
    const tools = form.querySelector('.sf66-tools');
    if (tools) tools.hidden = !SECTORES.some(([sector]) => form.elements[sector + '_modo']?.value === 'windows');
  }
  function init() {
    ['sm-impresoras-form', 'sf6f3-desktop-form'].forEach((id) => preparar(document.getElementById(id)));
    // 6F.3 llama refresh() después de cargar valores desde la API web.
    if (window.SterakPrinter6F3 && !window.SterakPrinter6F3.sf66Wrapped) {
      const anterior = window.SterakPrinter6F3.refresh;
      window.SterakPrinter6F3.refresh = function(form) {
        if (typeof anterior === 'function') anterior(form);
        refrescar(form);
      };
      window.SterakPrinter6F3.sf66Wrapped = true;
    }
  }
  window.SterakPrinter6F6 = {refresh:refrescar};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();


/* Modal de impresoras: recurso compartido modal_impresoras.js. */


/* =====================================================
   BUFFET · configuracion_operativa_4a.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* Ajustes operativos por restaurante: mesas, mozos e impresoras.
   Utiliza rutas y validaciones existentes. NO accede a ventas ni tickets. */
(function () {
  'use strict';
  const raiz = document.getElementById('sf-operacion');
  if (!raiz) return;
  const csrf = document.querySelector('#sf-op-csrf input[name="csrfmiddlewaretoken"]')?.value || '';
  const cabeceras = {'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest'};
  const mensaje = (id, texto, error) => {
    const el = document.getElementById(id);
    if (el) { el.textContent = texto || ''; el.dataset.error = error ? '1' : '0'; }
  };
  const leer = async (res) => {
    // Un error en servidor nunca debe producir que desaparezcan los datos locales.
    const info = await res.json().catch(() => ({}));
    if (!res.ok || info.status !== 'ok') throw new Error(info.mensaje || 'No se pudo completar la operación.');
    return info;
  };

  const lista = document.getElementById('op-mozos-lista');
  const actualizarTotal = () => {
    document.getElementById('op-mozos-total').textContent = lista.querySelectorAll('li[data-mozo-id]').length + ' registrados';
  };
  document.getElementById('op-mozos-form')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const nombre = form.elements.nombre.value.trim();
    if (nombre.length < 2) return mensaje('op-mozos-estado', 'Escribí el nombre completo.', true);
    const btn = form.querySelector('button[type="submit"]');btn.disabled = true;
    try {
      const fd = new FormData(); fd.set('nombre', nombre);
      const r = await leer(await fetch(raiz.dataset.mozosAgregar, {method:'POST', credentials:'same-origin', headers:cabeceras, body:fd}));
      const item = document.createElement('li'); item.dataset.mozoId = String(r.mozo.id);
      const texto = document.createElement('span'); const id = document.createElement('b');id.textContent = r.mozo.id + '. ';texto.append(id,document.createTextNode(r.mozo.nombre));
      const borrar = document.createElement('button');borrar.type='button';borrar.className='sf-op__btn sf-op__btn--discreto';borrar.dataset.mozoEliminar=r.mozo.id;borrar.textContent='Quitar';
      item.append(texto,borrar);lista.append(item);form.reset();actualizarTotal();
      mensaje('op-mozos-estado', 'Mozo agregado. Aparecerá en Salón al volver a abrirlo.',false);
      form.elements.nombre.focus();
    } catch(e) {mensaje('op-mozos-estado',e.message,true);}
    finally {btn.disabled=false;}
  });
  lista.addEventListener('click', async (event) => {
    const btn=event.target.closest('button[data-mozo-eliminar]');if(!btn)return;
    const id=btn.dataset.mozoEliminar;
    if(!window.confirm('¿Quitar este mozo de la lista?'))return;
    btn.disabled=true;
    try {
      const url=raiz.dataset.mozosEliminarPatron.replace('999999',encodeURIComponent(id));
      await leer(await fetch(url,{method:'POST',credentials:'same-origin',headers:cabeceras}));
      btn.closest('li').remove();actualizarTotal();mensaje('op-mozos-estado','Mozo quitado.',false);
    }catch(e){btn.disabled=false;mensaje('op-mozos-estado',e.message,true);}
  });

  const impresoras = document.getElementById('op-impresoras-form');
  if (!impresoras) return; // 6F8: se usa la configuración unificada de impresoras del panel.
  async function cargarImpresoras(){
    try {
      const info = await leer(await fetch(raiz.dataset.impresorasGet,{credentials:'same-origin'}));
      const c=info.configuracion;
      for(const campo of ['caja_modo','caja_windows','caja_ip','cocina_modo','cocina_windows','ip_cocina','barra_modo','barra_windows','ip_barra','ancho_ticket']){
        if(impresoras.elements[campo]) impresoras.elements[campo].value = c[campo] ?? '';
      }
      if(window.SterakPrinter6F3)window.SterakPrinter6F3.refresh(impresoras);
      document.getElementById('op-impresoras-conexion').textContent = c.vinculada?'PC vinculada':'Sin vincular';
    }catch(e){mensaje('op-impresoras-estado',e.message,true);document.getElementById('op-impresoras-conexion').textContent='Sin datos';}
  }
  impresoras.addEventListener('submit',async(event)=>{
    event.preventDefault(); const btn=impresoras.querySelector('button[type="submit"]');btn.disabled=true;
    try{
      const c={};for(const k of ['caja_modo','caja_windows','caja_ip','cocina_modo','cocina_windows','ip_cocina','barra_modo','barra_windows','ip_barra','ancho_ticket'])c[k]=impresoras.elements[k].value.trim();
      const info=await leer(await fetch(raiz.dataset.impresorasPost,{method:'POST',credentials:'same-origin',headers:{...cabeceras,'Content-Type':'application/json'},body:JSON.stringify(c)}));
      mensaje('op-impresoras-estado',info.mensaje||'Guardado.',false);
    }catch(e){mensaje('op-impresoras-estado',e.message,true);}finally{btn.disabled=false;}
  });
  document.getElementById('op-descargar-vinculo').addEventListener('click',async(event)=>{
    const btn=event.currentTarget;
    if(!window.confirm('¿Generar una nueva vinculación? La anterior dejará de funcionar.'))return;
    btn.disabled=true;
    try{
      const info=await leer(await fetch(raiz.dataset.impresorasVincular,{method:'POST',credentials:'same-origin',headers:cabeceras}));
      const texto=JSON.stringify(info.archivo,null,2);
      const blob=new Blob([texto],{type:'application/json'});
      const url=URL.createObjectURL(blob);
      const a=document.createElement('a');a.href=url;a.download=info.nombre_archivo||'VINCULAR_IMPRESORA_STERAKFOOD.json';document.body.append(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
      mensaje('op-impresoras-estado','Vinculación descargada. Guardá el archivo fuera del repositorio.',false);
      document.getElementById('op-impresoras-conexion').textContent='Nueva vinculación creada';
    }catch(e){mensaje('op-impresoras-estado',e.message,true);}finally{btn.disabled=false;}
  });
  cargarImpresoras();
})();


/* =====================================================
   BUFFET · fiscal_historial_5j.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
(function(){'use strict';
  document.querySelectorAll('form.sf5j-recuperar').forEach(form=>form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(!window.confirm('¿Consultar el comprobante en ARCA SIN reenviar ni emitir?'))return;
    const boton=form.querySelector('button'); boton.disabled=true;
    try {
      const csrf=form.querySelector('[name=csrfmiddlewaretoken]').value;
      const r=await fetch(form.action,{method:'POST',headers:{'X-CSRFToken':csrf},credentials:'same-origin'});
      const d=await r.json();
      alert(d.mensaje||d.estado||'Consulta completada.');
      if(r.ok)window.location.reload();
    }catch(_){alert('No se pudo consultar ARCA. No se reenvió el comprobante.');}
    finally {boton.disabled=false;}
  }));
})();


/* =====================================================
   BUFFET · impresoras_unificadas.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* R15: este modulo pertenece a la pagina independiente de impresoras.
   Se carga desde script/impresoras_unificadas.js y NO en el POS general. */


/* =====================================================
   BUFFET · marca_rapida.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const name = get('sf-nombre');
  const primary = get('sf-principal');
  const secondary = get('sf-secundario');
  const accent = get('sf-acento');
  const preview = get('sf-preview');
  const title = get('sf-preview-nombre');
  if (!name || !primary || !secondary || !accent || !preview || !title) return;

  function refresh() {
    preview.style.setProperty('--sf-principal', primary.value);
    preview.style.setProperty('--sf-secundario', secondary.value);
    preview.style.setProperty('--sf-acento', accent.value);
    title.textContent = name.value.trim() || 'Mi restaurante';
  }
  [name, primary, secondary, accent].forEach(input => input.addEventListener('input', refresh));
  document.querySelectorAll('[data-sf-palette]').forEach(button => {
    button.addEventListener('click', () => {
      const values = (button.getAttribute('data-sf-palette') || '').split(',');
      if (values.length !== 3) return;
      [primary.value, secondary.value, accent.value] = values;
      refresh();
    });
  });
  const fileInput = get('sf-logo-archivo');
  const image = get('sf-preview-logo');
  let temporaryUrl;
  fileInput?.addEventListener('change', () => {
    const file = fileInput.files?.[0];
    if (!file || !image) return;
    if (temporaryUrl) URL.revokeObjectURL(temporaryUrl);
    temporaryUrl = URL.createObjectURL(file);
    image.src = temporaryUrl;
  });
  window.addEventListener('beforeunload', () => {
    if (temporaryUrl) URL.revokeObjectURL(temporaryUrl);
  });
  refresh();
})();


/* =====================================================
   BUFFET · marca_panel_5f.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 5F: pestañas de Mi negocio sin alterar los campos o el POST. */
(() => {
  'use strict';
  const root = document.querySelector('.sf-brand--5f');
  if (!root) return;
  const form = root.querySelector('#sf-marca-form');
  const tabs = [...root.querySelectorAll('.sf-brand__5f-tab[role="tab"]')];
  const sections = [...root.querySelectorAll('.sf-brand__settings > .sf-brand__section[data-sf5f-section]')];
  const preview = root.querySelector('#sf5f-preview');
  const toggle = root.querySelector('.sf-brand__5f-preview-toggle');
  if (!form || tabs.length < 3 || tabs.length !== sections.length || !preview) return;

  function showTab(tab, focusTab = false) {
    const target = tab.dataset.sf5fTarget;
    if (!sections.some(section => section.dataset.sf5fSection === target)) return;
    tabs.forEach(button => {
      const active = button === tab;
      button.setAttribute('aria-selected', active ? 'true' : 'false');
      button.tabIndex = active ? 0 : -1;
    });
    sections.forEach(section => {
      section.hidden = section.dataset.sf5fSection !== target;
    });
    if (focusTab) tab.focus();
  }

  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => showTab(tab));
    tab.addEventListener('keydown', event => {
      const key = event.key;
      let next = i;
      if (key === 'ArrowRight') next = (i + 1) % tabs.length;
      else if (key === 'ArrowLeft') next = (i + tabs.length - 1) % tabs.length;
      else if (key === 'Home') next = 0;
      else if (key === 'End') next = tabs.length - 1;
      else return;
      event.preventDefault();
      showTab(tabs[next], true);
    });
  });

  // Si falla la validación nativa, hacer visible el campo requerido antes de que el navegador lo enfoque.
  form.addEventListener('invalid', event => {
    const section = event.target.closest('.sf-brand__section[data-sf5f-section]');
    if (!section) return;
    const match = tabs.find(tab => tab.dataset.sf5fTarget === section.dataset.sf5fSection);
    if (match) showTab(match);
  }, true);

  if (toggle) {
    toggle.addEventListener('click', () => {
      const opened = preview.classList.toggle('sf-brand__5f-preview-open');
      toggle.setAttribute('aria-expanded', String(opened));
    });
  }
  root.classList.add('sf-brand--5f-ready');
  showTab(tabs[0]);
})();


/* =====================================================
   BUFFET · marca_visual_6a.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* Vista previa en tiempo real: no guarda datos sin pulsar Guardar. */
(() => {
 'use strict';
 const form=document.getElementById('sf-marca-form');
 const preview=document.getElementById('sf6a-preview');
 if(!form||!preview)return;
 const fonts={original:'inherit',moderna:'"Trebuchet MS", "Segoe UI", Arial, sans-serif',clasica:'Georgia,serif',elegante:'"Palatino Linotype",Georgia,serif',cursiva:'"Segoe Script","Brush Script MT",cursive',suave:'"Segoe UI",sans-serif'};
 let bgUrl=null,heroUrl=null;
 const field=(name)=>form.elements.namedItem(name);
 const setVar=(name,value)=>preview.style.setProperty(name,value);
 const render=()=>{
   const font=field('menu_fuente')?.value||'original';
   setVar('--sf6a-font',fonts[font]||'inherit');
   for(const [name,variable] of [['menu_titulo_px','--sf6a-title'],['menu_producto_px','--sf6a-product'],['menu_descripcion_px','--sf6a-description'],['menu_precio_px','--sf6a-price'],['menu_borde_px','--sf6a-radius']]){
     const val=field(name)?.value;
     if(val)setVar(variable,`${val}px`);
   }
   const color=field('menu_color_boton')?.value||'#ff6600';setVar('--sf6a-button',color);
   const btn=field('menu_boton_estilo')?.value;
   const radius=btn==='redondo'?'999px':btn==='recto'?'3px':(field('menu_borde_px')?.value||12)+'px';
   setVar('--sf6a-button-radius',radius);
   setVar('--sf6a-shadow',field('menu_sombra_tarjetas')?.checked?'0 8px 24px rgba(0,0,0,.25)':'none');
   const overlay=Number(field('menu_oscurecer')?.value||0)/100;setVar('--sf6a-overlay',Math.min(.85,Math.max(0,overlay)));
   preview.style.backgroundColor=field('menu_color_fondo')?.value||'#121212';
   for(const input of form.querySelectorAll('[data-sf6a-output]')){
     const output=document.getElementById(input.dataset.sf6aOutput);
     if(output)output.textContent=input.value+(input.name==='menu_oscurecer'?'%':' px');
   }
 };
 for(const e of form.querySelectorAll('[name^="menu_"]'))e.addEventListener('input',render);
 const currentBackground=preview.dataset.sf6aBackground;
 if(currentBackground)preview.style.backgroundImage=`url("${currentBackground}")`;
 const background=field('archivo_fondo_menu');
 const media=field('archivo_portada_menu');
 const hero=document.getElementById('sf6a-image-preview');
 function urlFromFile(input,oldUrl){if(oldUrl)URL.revokeObjectURL(oldUrl);const f=input?.files?.[0];return f?URL.createObjectURL(f):null;}
 background?.addEventListener('change',()=>{bgUrl=urlFromFile(background,bgUrl);if(bgUrl){preview.style.backgroundImage=`url("${bgUrl}")`;}render();});
 media?.addEventListener('change',()=>{heroUrl=urlFromFile(media,heroUrl);if(hero&&heroUrl)hero.src=heroUrl;render();});
 window.addEventListener('beforeunload',()=>{if(bgUrl)URL.revokeObjectURL(bgUrl);if(heroUrl)URL.revokeObjectURL(heroUrl);});
 render();
})();


/* =====================================================
   BUFFET · arca_diagnostico_4f.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 4F — Diagnóstico fiscal únicamente de lectura. */
(function () {
  'use strict';
  const form = document.querySelector('#sf-arca-diagnostico-form');
  const boton = document.querySelector('#sf-arca-diagnostico-boton');
  const resumen = document.querySelector('#sf-arca-diagnostico-resumen');
  const filas = document.querySelectorAll('[data-arca-paso]');
  if (!form || !boton || !resumen) return;
  const nombres = {ok: 'Correcto', aviso: 'Revisar', pendiente: 'Pendiente', error: 'Error'};
  form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    boton.disabled = true;
    resumen.textContent = 'Comprobando conexión con ARCA…';
    resumen.dataset.estado = 'pendiente';
    filas.forEach((fila) => {
      fila.querySelector('[data-estado]').textContent = 'Comprobando…';
      fila.querySelector('[data-detalle]').textContent = '';
    });
    try {
      const res = await fetch(form.action, {
        method: 'POST', body: new FormData(form),
        credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'}
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'No se pudo completar el diagnóstico.');
      filas.forEach((fila) => {
        const paso = data.pasos[fila.dataset.arcaPaso];
        if (!paso) return;
        fila.querySelector('[data-estado]').textContent = nombres[paso.estado] || 'Sin estado';
        fila.querySelector('[data-estado]').dataset.estado = paso.estado;
        fila.querySelector('[data-detalle]').textContent = paso.detalle;
      });
      resumen.textContent = data.mensaje + ' Entorno: ' + data.entorno + '.';
      resumen.dataset.estado = data.resultado;
    } catch (err) {
      resumen.textContent = err && err.message ? err.message : 'No se pudo completar la consulta.';
      resumen.dataset.estado = 'error';
    } finally {
      boton.disabled = false;
    }
  });
})();


/* =====================================================
   BUFFET · arca_panel_5e.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 5E - Presentacion compacta del panel ARCA.
 * Mejora progresiva sin modificar los formularios, sus destinos o permisos.
 * Sin AJAX fiscal: el backend sigue siendo la unica fuente de verdad.
 */
(function () {
  'use strict';
  function start() {
    var root = document.querySelector('main.sf-arca--5e');
    if (!root || root.dataset.panel5eInicializado === '1') return;
    var layout = root.querySelector('.sf-arca__layout');
    var datos = layout && layout.querySelector(':scope > section.sf-arca__section');
    var estado = layout && layout.querySelector(':scope > aside.sf-arca__section');
    var compat = root.querySelector('.sf-arca__section[aria-labelledby="sf-arca-5c-titulo"]');
    var pruebas = root.querySelector('.sf-arca__section[aria-labelledby="sf-arca-5d-titulo"]');
    var certificados = root.querySelector('.sf-arca__selfservice');
    var diagnostico = estado && estado.querySelector('.sf-arca__diag');
    if (!layout || !datos || !estado || !compat || !pruebas || !certificados || !diagnostico) return;

    var tabs = [
      { id: 'resumen', label: 'Resumen' },
      { id: 'datos', label: 'Datos fiscales' },
      { id: 'certificados', label: 'Certificados' },
      { id: 'diagnostico', label: 'Diagnóstico' },
      { id: 'pruebas', label: 'Pruebas' }
    ];
    var tabBar = document.createElement('nav');
    tabBar.className = 'sf-arca5e__tabs';
    tabBar.setAttribute('role', 'tablist');
    tabBar.setAttribute('aria-label', 'Secciones de configuración fiscal');
    var container = document.createElement('div');
    container.className = 'sf-arca5e__contenedor';
    var panels = {};
    var buttons = {};
    var storeKey = 'sterak-arca-5e-tab';

    tabs.forEach(function (tab) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'sf-arca5e__tab';
      btn.textContent = tab.label;
      btn.setAttribute('role', 'tab');
      btn.setAttribute('id', 'sf-arca5e-tab-' + tab.id);
      btn.setAttribute('aria-controls', 'sf-arca5e-panel-' + tab.id);
      btn.setAttribute('aria-selected', 'false');
      btn.tabIndex = -1;
      tabBar.appendChild(btn);
      buttons[tab.id] = btn;
      var panel = document.createElement('div');
      panel.className = 'sf-arca5e__panel';
      panel.id = 'sf-arca5e-panel-' + tab.id;
      panel.setAttribute('role', 'tabpanel');
      panel.setAttribute('aria-labelledby', btn.id);
      panel.hidden = true;
      container.appendChild(panel);
      panels[tab.id] = panel;
      btn.addEventListener('click', function () { activate(tab.id, true); });
      btn.addEventListener('keydown', function (ev) {
        var current = tabs.findIndex(function (x) { return x.id === tab.id; });
        var next = current;
        if (ev.key === 'ArrowRight') next = (current + 1) % tabs.length;
        else if (ev.key === 'ArrowLeft') next = (current + tabs.length - 1) % tabs.length;
        else if (ev.key === 'Home') next = 0;
        else if (ev.key === 'End') next = tabs.length - 1;
        else return;
        ev.preventDefault();
        activate(tabs[next].id, true);
        buttons[tabs[next].id].focus();
      });
    });

    // Mover nodos originales preserva los valores de formularios, CSRF y enlaces.
    estado.querySelector('.sf-arca__diag').remove();
    panels.resumen.appendChild(estado);
    panels.resumen.appendChild(compat);
    panels.datos.appendChild(datos);
    panels.certificados.appendChild(certificados);
    var diagnosticoTarjeta = document.createElement('section');
    diagnosticoTarjeta.className = 'sf-arca__section sf-arca5e__diag-card';
    diagnosticoTarjeta.appendChild(diagnostico);
    panels.diagnostico.appendChild(diagnosticoTarjeta);
    panels.pruebas.appendChild(pruebas);

    // Avisar que la simulacion es independiente de la condicion fiscal del emisor.
    if (root.dataset.condicionIva !== 'monotributo') {
      var aviso = document.createElement('p');
      aviso.className = 'sf-arca5e__aviso-pruebas';
      aviso.textContent = 'La simulación de Factura C es una herramienta de prueba. No corresponde al régimen fiscal actualmente seleccionado y nunca habilita emitir.';
      panels.pruebas.insertBefore(aviso, pruebas);
    }
    // En el resumen, atajos verdaderos a las otras secciones.
    var shortcut = document.createElement('div');
    shortcut.className = 'sf-arca5e__atajos';
    [
      ['datos', 'Editar datos fiscales'],
      ['certificados', 'Cargar certificado'],
      ['diagnostico', 'Comprobar ARCA']
    ].forEach(function (item) {
      var a = document.createElement('button');
      a.type = 'button';
      a.textContent = item[1];
      a.addEventListener('click', function () { activate(item[0], true); buttons[item[0]].focus(); });
      shortcut.appendChild(a);
    });
    panels.resumen.insertBefore(shortcut, estado);

    // Restaurar la misma pestana tras los POST tradicionales de Django.
    tabs.forEach(function (tab) {
      panels[tab.id].querySelectorAll('form').forEach(function (form) {
        form.addEventListener('submit', function () {
          try { window.sessionStorage.setItem(storeKey, tab.id); } catch (_ignored) {}
        });
      });
    });

    function activate(id, save) {
      if (!panels[id]) id = 'resumen';
      tabs.forEach(function (tab) {
        var selected = tab.id === id;
        panels[tab.id].hidden = !selected;
        buttons[tab.id].setAttribute('aria-selected', String(selected));
        buttons[tab.id].tabIndex = selected ? 0 : -1;
      });
      if (save) {
        try { window.sessionStorage.setItem(storeKey, id); } catch (_ignored) {}
      }
    }
    layout.replaceWith(tabBar, container);
    root.dataset.panel5eInicializado = '1';
    var last = 'resumen';
    try { last = window.sessionStorage.getItem(storeKey) || last; } catch (_ignored) {}
    activate(last, false);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();


/* =====================================================
   BUFFET · arca_pruebas_compactas_5h1.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* SterakFood 5H.1: solo presentacion. No cambia action, method, tokens CSRF ni comportamiento fiscal. */
(function () {
  'use strict';
  function start() {
    var root = document.querySelector('main.sf-arca--5e');
    if (!root || root.dataset.pruebas5h1 === '1') return;
    var section = root.querySelector('.sf-arca__section[aria-labelledby="sf-arca-5d-titulo"]');
    if (!section) return;
    var simTitle = section.querySelector(':scope > #sf-arca-5d-titulo');
    var intro = section.querySelector(':scope > p.sf-arca__hint');
    var simForm = section.querySelector(':scope > form');
    var simHelp = section.querySelector(':scope > #sf-arca-5d-ayuda');
    var simWarn = section.querySelector(':scope > p.sf-arca__warning');
    var preflight = section.querySelector(':scope > .sf-arca__entorno:not(.sf5h-box)');
    var cae = section.querySelector(':scope > .sf5h-box');
    if (!simTitle || !intro || !simForm || !simHelp || !simWarn || !preflight || !cae) return;
    if (!preflight.querySelector('form') || !cae.querySelector('a[href]')) return;

    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text) node.textContent = text;
      return node;
    }
    function details(card, nodes, title) {
      var disclosure = el('details', 'sf5h1-disclosure');
      var summary = el('summary', '', title || 'Ver detalles');
      disclosure.appendChild(summary);
      var content = el('div', 'sf5h1-disclosure__body');
      nodes.forEach(function (node) { if (node) content.appendChild(node); });
      disclosure.appendChild(content);
      card.appendChild(disclosure);
    }
    function status(card, text) {
      card.insertBefore(el('p', 'sf5h1-status', text), card.firstChild.nextSibling);
    }

    var heading = el('div', 'sf5h1-heading');
    heading.appendChild(simTitle);
    simTitle.textContent = 'Pruebas de Factura C';
    heading.appendChild(el('span', 'sf5h1-heading__badge', 'Sin emisión comercial'));

    var grid = el('div', 'sf5h1-grid');
    var sim = el('section', 'sf5h1-card sf5h1-card--sim');
    sim.setAttribute('aria-label', 'Simulación sin emitir');
    sim.appendChild(el('h3', '', 'Simulación de importes'));
    sim.appendChild(el('p', 'sf5h1-status', 'Ficticia · no solicita CAE'));
    simForm.classList.add('sf5h1-simular-form');
    sim.appendChild(simForm);
    details(sim, [intro, simHelp, simWarn], 'Ver límites de la simulación');

    preflight.classList.add('sf5h1-card', 'sf5h1-card--consulta');
    var preIntro = preflight.querySelector(':scope > p.sf-arca__hint');
    var preExtra = preflight.querySelectorAll(':scope > p.sf-arca__hint');
    var preTitle = preflight.querySelector(':scope > h3');
    if (preTitle) preTitle.textContent = 'Consultar autorización';
    if (preIntro) {
      preIntro.insertAdjacentElement('afterend', el('p', 'sf5h1-status', 'Solo lectura · sin CAE'));
    }
    details(preflight, Array.prototype.slice.call(preExtra), 'Requisitos para consultar');

    cae.classList.add('sf5h1-card', 'sf5h1-card--cae');
    var caeTitle = cae.querySelector(':scope > h3');
    if (caeTitle) caeTitle.textContent = 'CAE de homologación';
    var caeHint = cae.querySelector(':scope > p.sf-arca__hint');
    var caeForm = cae.querySelector(':scope > form');
    var caeMsg = cae.querySelector(':scope > p.sf5h-hint');
    if (caeTitle) caeTitle.insertAdjacentElement('afterend', el('p', 'sf5h1-status sf5h1-status--cuidado', 'Prueba con CAE · consume numeración de homologación'));
    if (caeForm) caeForm.classList.add('sf5h1-cae-form');
    // Nunca ocultar los consentimientos explícitos ni la advertencia de reenvío ante incertidumbre.
    if (caeHint) details(cae, [caeHint], 'Condiciones del CAE de prueba');
    if (caeMsg) caeMsg.classList.add('sf5h1-incierto');

    grid.appendChild(sim);
    grid.appendChild(preflight);
    grid.appendChild(cae);
    section.appendChild(heading);
    section.appendChild(grid);
    section.classList.add('sf5h1-pruebas');
    root.dataset.pruebas5h1 = '1';
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();


/* =====================================================
   BUFFET · menu_visual_6a.js · seccion de script.js
   Mantenido en su propio IIFE; sin alterar handlers.
   ===================================================== */
/* Solo menú público: foto o GIF de portada elegido desde Mi negocio. */
(() => {
 'use strict';
 const script=document.getElementById('sf-menu-visual-config');
 if(!script)return;
 document.body.classList.add('sf6a-menu');
 const portada=script?.getAttribute('data-portada');
 const logo=script?.getAttribute('data-logo');
 if (!portada) return;
 const img=document.querySelector('.hero-foto-principal, .hero-foto-side img:not(.hero-logo-flotante), .portada-menu img, .hero-image img, img.hero-foto, img.hero-imagen');
 if(img){img.src=portada;img.decoding='async';}
 const logoImg=document.querySelector('.hero-logo-flotante');
 if(logoImg && logo)logoImg.src=logo;
})();

/* Editor de mesas y distribución de Salón. */
(function () {
  'use strict';
  function iniciar() {
    const obtener = id => document.getElementById(id);
    const seccion = obtener('editor-salon');
    if (!seccion) return;

    const mapa = obtener('sf-plano-config-mapa');
    const modo = obtener('sf-plano-modo');
    const selector = obtener('sf-plano-mesa');
    const forma = obtener('sf-plano-forma');
    const alias = obtener('sf-plano-alias');
    const numeroVisible = obtener('sf-plano-numero-visible');
    const ancho = obtener('sf-plano-ancho');
    const alto = obtener('sf-plano-alto');
    const sillas = obtener('sf-plano-sillas');
    const tema = obtener('sf-menu-tema');
    const tamanoNumeradas = obtener('sf-plano-tamano-numeradas');
    const ejemploNumeradas = obtener('sf-plano-ejemplo-numeradas');
    const ejemploNombradas = obtener('sf-plano-ejemplo-nombradas');
    function vistaTamanos() {
      ejemploNumeradas.dataset.tamano = tamanoNumeradas.value;
      ejemploNombradas.dataset.tamano = tamanoNumeradas.value;
    }
    tamanoNumeradas.addEventListener('change', vistaTamanos);
    const form = obtener('sf-plano-visibles');
    const rangos = obtener('sf-plano-rangos');
    const aplicar = form.querySelector('button');
    const ocultar = obtener('sf-plano-ocultar');
    const verOcultas = obtener('sf-plano-ver-ocultas');
    const panelOcultas = obtener('sf-plano-panel-ocultas');
    const listaOcultas = obtener('sf-plano-lista-ocultas');
    const restaurar = obtener('sf-plano-restaurar');
    const restaurarTodas = obtener('sf-plano-restaurar-todas');
    const guardar = obtener('sf-plano-guardar');
    const reorganizar = obtener('sf-plano-reorganizar');
    const estado = obtener('sf-plano-estado');
    const reintentar = obtener('sf-plano-reintentar');
    const csrf = document.querySelector('#sf-op-csrf [name="csrfmiddlewaretoken"]').value;
    const tarjetas = new Map();
    const opciones = new Map();

    let version = 0;
    let posiciones = {};
    let seleccion = [];
    let ocultas = [];
    let activa = 1;
    let editable = false;
    let escritorio = false;
    let gesto = null;

    const limitar = (n, min, max) => Math.max(min, Math.min(max, n));
    const planoVisual = () => modo.value === 'plano';
    const consecutivas = cantidad => Array.from({length: cantidad}, (_, i) => i + 1);

    function informar(texto, error = false) {
      estado.textContent = texto;
      estado.dataset.error = error ? '1' : '0';
    }

    function habilitar(habilitada) {
      editable = habilitada;
      for (const control of [modo, selector, forma, alias, numeroVisible, ancho, alto, sillas, tamanoNumeradas, rangos, aplicar, guardar, reorganizar]) {
        control.disabled = !habilitada;
      }
      ocultar.disabled = !habilitada || seleccion.length <= 1;
      habilitarRestauracion();
      mapa.inert = !habilitada;
    }

    function ubicacion(indice) {
      const filas = Math.max(2, Math.ceil(seleccion.length / 10));
      return {
        x: Math.round(5 + (indice % 10) * 9.4),
        y: Math.round(5 + Math.floor(indice / 10) * 85 / (filas - 1)),
      };
    }

    function leerRangos() {
      const numeros = new Set();
      for (const rango of rangos.value.split(/[,;]/)) {
        const coincidencia = rango.trim().match(/^([0-9]{1,3})(?:\s*[-–—]\s*([0-9]{1,3}))?$/);
        if (!coincidencia) throw Error('Usá números o rangos separados por comas. Ejemplo: 30-43, 50, 88-99.');
        const desde = Number(coincidencia[1]);
        const hasta = Number(coincidencia[2] || desde);
        if (desde < 1 || hasta > 200 || desde > hasta) throw Error('Ingresá rangos ascendentes entre 1 y 200.');
        for (let numero = desde; numero <= hasta; numero++) numeros.add(numero);
      }
      return numeros;
    }

    function escribirRangos() {
      const numeros = seleccion.slice().sort((a, b) => a - b);
      const grupos = [];
      let desde = numeros[0];
      let hasta = desde;
      for (const numero of numeros.slice(1)) {
        if (numero !== hasta + 1) {
          grupos.push(desde === hasta ? String(desde) : desde + '-' + hasta);
          desde = numero;
        }
        hasta = numero;
      }
      grupos.push(desde === hasta ? String(desde) : desde + '-' + hasta);
      rangos.value = grupos.join(', ');
    }

    function nombre(numero, mesa = {}) {
      return mesa.etiqueta?.trim() || 'Mesa ' + (mesa.numero_visible || numero);
    }

    function mostrarOcultas(visible) {
      panelOcultas.hidden = !visible;
      verOcultas.setAttribute('aria-expanded', String(visible));
      verOcultas.textContent = visible ? 'Cerrar mesas ocultas' : 'Mostrar mesas ocultas';
    }

    function habilitarRestauracion() {
      verOcultas.disabled = !editable || ocultas.length === 0;
      for (const control of [listaOcultas, restaurar, restaurarTodas]) {
        control.disabled = verOcultas.disabled;
      }
    }

    function actualizarOcultas() {
      const visibles = new Set(seleccion);
      ocultas = consecutivas(200).filter(numero => !visibles.has(numero));
      habilitarRestauracion();
      if (!ocultas.length) mostrarOcultas(false);
      if (panelOcultas.hidden) return;
      const anterior = listaOcultas.value;
      listaOcultas.replaceChildren(...ocultas.map(numero => {
        const texto = nombre(numero, posiciones[numero]);
        return new Option(texto === 'Mesa ' + numero ? texto : 'ID ' + numero + ' · ' + texto, numero);
      }));
      if (ocultas.includes(Number(anterior))) listaOcultas.value = anterior;
    }

    function restaurarOcultas(numeros) {
      if (!editable || !numeros.length) return;
      const anterior = new Set(seleccion);
      seleccion.push(...numeros.filter(numero => !anterior.has(numero)));
      activa = numeros[0];
      escribirRangos();
      pintar();
      informar(numeros.length === 1 ? 'Mesa ' + activa + ' en la selección. Guardá para mostrarla.'
        : 'Todas las mesas están en la selección. Guardá para mostrarlas.');
      if (panelOcultas.hidden) selector.focus();
    }

    verOcultas.addEventListener('click', () => {
      mostrarOcultas(panelOcultas.hidden);
      if (!panelOcultas.hidden) {
        actualizarOcultas();
        listaOcultas.focus();
      }
    });
    restaurar.addEventListener('click', () => {
      const numero = Number(listaOcultas.value);
      if (ocultas.includes(numero)) restaurarOcultas([numero]);
    });
    restaurarTodas.addEventListener('click', () => restaurarOcultas(ocultas));

    function pintarMesa(numero) {
      const mesa = posiciones[numero];
      const tarjeta = tarjetas.get(numero);
      const titulo = nombre(numero, mesa);
      tarjeta.dataset.sfForma = mesa.forma;
      tarjeta.dataset.sfSillas = String(mesa.sillas);
      tarjeta.style.setProperty('--sf-plano-x', mesa.x + '%');
      tarjeta.style.setProperty('--sf-plano-y', mesa.y + '%');
      tarjeta.style.setProperty('--sf-ancho-mesa', mesa.ancho + 'px');
      tarjeta.style.setProperty('--sf-alto-mesa', mesa.alto + 'px');
      tarjeta.textContent = titulo;
      tarjeta.title = 'Mesa operativa ' + numero + ' · ' + titulo;
      tarjeta.setAttribute('aria-label', 'Editar ' + titulo + ' (ID ' + numero + ')');
      opciones.get(numero).textContent = 'ID ' + numero + ' · ' + titulo;
    }

    function seleccionar(numero) {
      activa = numero;
      const mesa = posiciones[numero];
      selector.value = String(numero);
      forma.value = mesa.forma;
      alias.value = mesa.etiqueta;
      numeroVisible.value = mesa.numero_visible;
      ancho.value = mesa.ancho;
      alto.value = mesa.alto;
      sillas.value = mesa.sillas;
      tarjetas.forEach((tarjeta, n) => tarjeta.classList.toggle('is-selected', n === numero));
    }

    function actualizarVista() {
      mapa.dataset.sfModoEditor = modo.value;
      seccion.querySelectorAll('[data-sf-solo-plano]').forEach(el => { el.hidden = !planoVisual(); });
    }

    function pintar() {
      tarjetas.clear();
      opciones.clear();
      selector.replaceChildren();
      mapa.replaceChildren();
      mapa.style.setProperty('--sf-layout-altura', Math.max(360, Math.ceil(seleccion.length / 10) * 100 + 90) + 'px');
      seleccion.forEach((numero, indice) => {
        posiciones[numero] = {
          ...ubicacion(indice), forma: 'redonda', ancho: 68, alto: 60,
          sillas: 4, etiqueta: '', numero_visible: numero, ...posiciones[numero],
        };
        const opcion = document.createElement('option');
        opcion.value = String(numero);
        opciones.set(numero, opcion);
        selector.append(opcion);

        const tarjeta = document.createElement('button');
        tarjeta.type = 'button';
        tarjeta.className = 'sf-plano-config__mesa';
        tarjeta.dataset.sfPlanoNum = String(numero);
        tarjetas.set(numero, tarjeta);
        mapa.append(tarjeta);
        pintarMesa(numero);
      });
      seleccionar(tarjetas.has(activa) ? activa : seleccion[0]);
      ocultar.disabled = !editable || seleccion.length <= 1;
      actualizarOcultas();
    }

    function aplicarSeleccion() {
      const numeros = leerRangos();
      seleccion = seleccion.filter(numero => numeros.delete(numero));
      seleccion.push(...numeros);
      escribirRangos();
      pintar();
    }

    form.addEventListener('submit', event => {
      event.preventDefault();
      if (!editable) return;
      try {
        aplicarSeleccion();
        informar(seleccion.length + ' mesas visibles. Guardá la distribución para aplicarla al Salón.');
      } catch (error) {
        informar(error.message, true);
        rangos.focus();
      }
    });

    ocultar.addEventListener('click', () => {
      const numero = activa;
      seleccion = seleccion.filter(n => n !== numero);
      escribirRangos();
      pintar();
      informar('Mesa ' + numero + ' quitada de la selección. Guardá para aplicar el cambio.');
      if (ocultar.disabled) selector.focus();
    });

    function reordenar(origen, destino) {
      const indice = seleccion.indexOf(destino);
      if (origen === destino || indice === -1) return;
      seleccion.splice(seleccion.indexOf(origen), 1);
      seleccion.splice(indice, 0, origen);
      pintar();
      tarjetas.get(origen).focus({preventScroll: true});
      informar('Mesa ' + origen + ' movida. Guardá para aplicar el cambio.');
    }

    function moverEnPlano(numero, x, y) {
      posiciones[numero].x = limitar(Math.round(x), 0, 90);
      posiciones[numero].y = limitar(Math.round(y), 0, 90);
      pintarMesa(numero);
    }

    mapa.addEventListener('pointerdown', event => {
      const tarjeta = event.target.closest('[data-sf-plano-num]');
      if (!editable || !tarjeta || event.button !== 0 || !event.isPrimary) return;
      const numero = Number(tarjeta.dataset.sfPlanoNum);
      seleccionar(numero);
      const {x, y} = posiciones[numero];
      gesto = {tarjeta, numero, puntero: event.pointerId, inicioX: event.clientX,
        inicioY: event.clientY, x, y, movido: false, destino: null};
      tarjeta.setPointerCapture(event.pointerId);
    });

    mapa.addEventListener('pointermove', event => {
      if (gesto?.puntero !== event.pointerId) return;
      const dx = event.clientX - gesto.inicioX;
      const dy = event.clientY - gesto.inicioY;
      if (!gesto.movido && Math.hypot(dx, dy) < 6) return;
      gesto.movido = true;
      if (planoVisual()) {
        moverEnPlano(gesto.numero, gesto.x + 100 * dx / mapa.clientWidth, gesto.y + 100 * dy / mapa.clientHeight);
      } else {
        const destino = document.elementFromPoint(event.clientX, event.clientY)?.closest('[data-sf-plano-num]');
        gesto.destino?.classList.remove('is-destino');
        gesto.destino = destino && destino !== gesto.tarjeta && mapa.contains(destino) ? destino : null;
        gesto.destino?.classList.add('is-destino');
      }
    });

    function terminarGesto(event) {
      if (gesto?.puntero !== event.pointerId) return;
      const {numero, movido, destino, x, y} = gesto;
      gesto = null;
      destino?.classList.remove('is-destino');
      if (!movido) return;
      if (event.type === 'pointerup') {
        if (destino) reordenar(numero, Number(destino.dataset.sfPlanoNum));
        else if (planoVisual()) informar('Mesa ' + numero + ' movida. Guardá para aplicar el cambio.');
      } else if (planoVisual()) {
        moverEnPlano(numero, x, y);
      }
    }
    mapa.addEventListener('pointerup', terminarGesto);
    mapa.addEventListener('pointercancel', terminarGesto);
    mapa.addEventListener('lostpointercapture', terminarGesto);

    mapa.addEventListener('click', event => {
      const tarjeta = event.target.closest('[data-sf-plano-num]');
      if (editable && tarjeta) seleccionar(Number(tarjeta.dataset.sfPlanoNum));
    });

    mapa.addEventListener('keydown', event => {
      const numero = Number(event.target.dataset.sfPlanoNum);
      const paso = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
      if (!editable || !tarjetas.has(numero) || !paso) return;
      event.preventDefault();
      seleccionar(numero);
      const [dx, dy] = paso;
      if (planoVisual()) {
        const {x, y} = posiciones[numero];
        moverEnPlano(numero, x + 2 * dx, y + 2 * dy);
        informar('Mesa ' + numero + ' movida. Guardá para aplicar el cambio.');
      } else {
        const columnas = getComputedStyle(mapa).gridTemplateColumns.split(' ').length;
        reordenar(numero, seleccion[seleccion.indexOf(numero) + dx + columnas * dy]);
      }
    });

    selector.addEventListener('change', () => seleccionar(Number(selector.value)));
    modo.addEventListener('change', actualizarVista);
    for (const [control, campo, transformar] of [
      [forma, 'forma', String], [alias, 'etiqueta', String], [numeroVisible, 'numero_visible', Number],
      [ancho, 'ancho', Number], [alto, 'alto', Number], [sillas, 'sillas', Number],
    ]) {
      control.addEventListener('input', () => {
        if (!control.checkValidity() || (control !== alias && !control.value)) return;
        posiciones[activa][campo] = transformar(control.value);
        pintarMesa(activa);
      });
    }

    reorganizar.addEventListener('click', () => {
      if (!editable || !numeroVisible.reportValidity()) return;
      try {
        aplicarSeleccion();
        seleccion.sort((a, b) => {
          const mesaA = posiciones[a];
          const mesaB = posiciones[b];
          const grupoA = Number(Boolean(mesaA.etiqueta?.trim()));
          const grupoB = Number(Boolean(mesaB.etiqueta?.trim()));
          return grupoA - grupoB || mesaA.numero_visible - mesaB.numero_visible || a - b;
        });
        if (planoVisual()) {
          seleccion.forEach((numero, indice) => Object.assign(posiciones[numero], ubicacion(indice)));
        }
        pintar();
        informar('Mesas ordenadas por número o código. Guardá la distribución para aplicar el cambio.');
      } catch (error) {
        informar(error.message, true);
        rangos.focus();
      }
    });

    guardar.addEventListener('click', async () => {
      if (!editable || !numeroVisible.reportValidity()) return;
      try {
        aplicarSeleccion();
        habilitar(false);
        informar('Guardando distribución…');
        const datos = {
          ...posiciones,
          __config__: {cantidad: seleccion.length, visibles: seleccion, tema_menu: tema.value, modo: modo.value},
        };
        const respuesta = await fetch(seccion.dataset.layoutUrl, {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
          body: JSON.stringify({version, modo: modo.value, mesas: datos,
            tamano_numeradas: tamanoNumeradas.value, tamano_nombradas: tamanoNumeradas.value}),
        });
        const resultado = await respuesta.json().catch(() => ({}));
        if (!respuesta.ok || resultado.status !== 'ok') throw Error(resultado.mensaje || 'No se pudo guardar el Salón.');
        version = resultado.version;
        posiciones = resultado.mesas;
        pintar();
        informar(escritorio && resultado.sincronizacion !== 'neon'
          ? 'Distribución guardada en esta PC.' : 'Distribución guardada. Volvé al Salón para verla.');
      } catch (error) {
        informar(error.message, true);
      } finally {
        habilitar(true);
      }
    });

    async function cargar() {
      habilitar(false);
      reintentar.hidden = true;
      informar('Cargando distribución…');
      try {
        const respuesta = await fetch(seccion.dataset.layoutUrl, {credentials: 'same-origin', cache: 'no-store'});
        if (!respuesta.ok) throw Error('No se pudo leer la distribución.');
        const resultado = await respuesta.json();
        if (resultado.status !== 'ok' || !resultado.mesas) throw Error('Distribución incompatible.');
        posiciones = resultado.mesas;
        version = resultado.version;
        escritorio = resultado.sincronizacion === 'offline';
        const meta = posiciones.__config__ || {};
        seleccion = Array.isArray(meta.visibles) ? meta.visibles.slice()
          : consecutivas(limitar(Number(meta.cantidad || form.dataset.cantidadInicial) || 100, 1, 200));
        modo.value = resultado.modo === 'plano' ? 'plano' : 'cuadros';
        tema.value = meta.tema_menu === 'crema' ? 'crema' : 'oscuro';
        tamanoNumeradas.value = resultado.tamano_numeradas || 'automatico';
        vistaTamanos();
        escribirRangos();
        actualizarVista();
        pintar();
        habilitar(true);
        informar('');
      } catch (error) {
        informar(error.message, true);
        reintentar.hidden = false;
      }
    }

    reintentar.addEventListener('click', cargar);
    cargar();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();


/* BUFFET · estado de enlace real, GET sin cobros/POST. */
(function () {
  'use strict';
  function iniciar() {
    const raiz=document.getElementById('salon-pos'), indicador=document.getElementById('sf-estado-enlace');
    if (!raiz || !indicador || !raiz.dataset.enlaceUrl) return;
    let ocupado=false;
    let proximaConsulta=0;
    function mostrarEstado(estado, detalle) {
      indicador.dataset.estado=estado;
      indicador.textContent=estado==='ok'?'✓':estado==='pendiente'?'…':'×';
      indicador.title=detalle;
      indicador.setAttribute('aria-label',detalle);
      proximaConsulta=Date.now()+(estado==='offline'?5000:estado==='pendiente'?15000:45000);
    }
    function comprobar(forzar=false) {
      if (ocupado || document.hidden || (!forzar && Date.now()<proximaConsulta)) return;
      ocupado=true;
      fetch(raiz.dataset.enlaceUrl,{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(20000)})
        .then(r => r.ok ? r.json() : Promise.reject(Error('No se pudo leer enlace')))
        .then(d => {
          const estado=d.status==='ok'?'ok':d.status==='pendiente'?'pendiente':'offline';
          const detalle=(d.mensaje || 'Conexión no disponible') +
            (d.cobros_directos ? ' · Cobros online' : '');
          mostrarEstado(estado,detalle);
        })
        .catch(() => mostrarEstado('offline','Sin conexión. Reconectando automáticamente.'))
        .finally(() => {ocupado=false;});
    }
    comprobar(true); window.setInterval(comprobar,5000);
    window.addEventListener('offline',()=>mostrarEstado('offline','Sin conexión. Reconectando automáticamente.'));
    window.addEventListener('online',()=>comprobar(true));
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)comprobar(true);});
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',iniciar);
  else iniciar();
})();

/* BUFFET · activar/desactivar cobros online de esta PC sin CMD. */
(function () {
  'use strict';
  function iniciar() {
    const raiz=document.getElementById('sf-cobros-pc');
    if (!raiz) return;
    const url=raiz.dataset.cobrosUrl;
    const texto=document.getElementById('sf-cobros-pc-estado');
    const encender=document.getElementById('sf-cobros-pc-activar');
    const apagar=document.getElementById('sf-cobros-pc-apagar');
    function estado(v, error) {texto.textContent=v;texto.dataset.error=error?'1':'0';}
    fetch(url,{credentials:'same-origin',cache:'no-store'})
      .then(r=>r.json()).then(d=>{
        estado(d.status==='ok'?('Esta PC: '+(d.activo?'cobros activados':'cobros desactivados')+
          (d.requiere_reinicio?' · Reiniciá Desktop':'')):d.mensaje, d.status!=='ok');
      }).catch(()=>estado('No se pudo consultar la configuración local.',true));
    async function cambiar(valor) {
      const pregunta=valor?'¿Habilitar cobros ONLINE en esta computadora? Neon debe estar sincronizado.':'¿Deshabilitar cobros ONLINE en esta computadora?';
      if(!window.confirm(pregunta))return;
      encender.disabled=true;apagar.disabled=true;
      const csrf=document.querySelector('#sf-op-csrf input[name="csrfmiddlewaretoken"]')?.value || '';
      try {
        const r=await fetch(url,{method:'POST',credentials:'same-origin',
          headers:{'Content-Type':'application/json','X-CSRFToken':csrf},
          body:JSON.stringify({activar:valor,confirmacion:'COBROS ONLINE'})});
        const d=await r.json().catch(()=>({}));
        if(!r.ok||d.status!=='ok')throw Error(d.mensaje||'No se pudo actualizar.');
        estado(d.mensaje||'Guardado. Cerrá y reiniciá Desktop.',false);
      }catch(e){estado(e.message,true);}finally{encender.disabled=false;apagar.disabled=false;}
    }
    encender.addEventListener('click',()=>cambiar(true));
    apagar.addEventListener('click',()=>cambiar(false));
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',iniciar);
  else iniciar();
})();

/* STERAK_MENU_QR_20261201 — presentación pública, reutiliza el carrito actual */
(function(){
 'use strict';
 function iniciar(){
   const meta=document.getElementById('sf-qr-tema-meta');
   const principal=document.querySelector('.menu-principal-moderno');
   if(!meta||!principal)return;
   document.body.classList.add('sf-menu-qr-premium');
   // R16: el menú respeta el tema elegido por el propietario.
   const secciones=Array.from(principal.querySelectorAll('.seccion-categoria'));
   const nav=principal.querySelector('.sf-qr-categorias');
   const buscar=principal.querySelector('.sf-qr-buscador input');
   if(!nav||!buscar)return;
   secciones.forEach((s,i)=>{
     if(!s.id)s.id='sf-qr-cat-'+i;
     const titulo=s.querySelector('.seccion-titulo,h2');
     if(!titulo)return;
     const b=document.createElement('button');b.type='button';b.textContent=titulo.textContent.trim().replace(/^[^\wÁÉÍÓÚÜÑáéíóúüñ]+/,'');
     b.addEventListener('click',()=>{
       const t=s.querySelector('.categoria-toggle');
       if(t&&!t.classList.contains('is-open'))t.click();
       const sf25NoMotion = principal.dataset.r254Motion==='0' || document.body.dataset.sfMenuMotion==='0' || window.matchMedia('(prefers-reduced-motion: reduce)').matches; // R25B4: also original
       s.scrollIntoView({behavior:sf25NoMotion?'instant':'smooth',block:'start'});  // R25A_MENU_DISENO
       nav.querySelectorAll('button').forEach(x=>x.classList.toggle('is-active',x===b));
     });
     if(!nav.children.length)b.classList.add('is-active');
     nav.appendChild(b);
   });
   buscar.addEventListener('input',()=>{
     const texto=buscar.value.trim().toLocaleLowerCase('es');
     principal.querySelectorAll('.tarjeta-producto').forEach(t=>{
       const coincide=t.textContent.toLocaleLowerCase('es').includes(texto);
       t.hidden=!coincide;
       if(texto&&coincide){
         const g=t.closest('.menu-grid-colapsada');if(g)g.classList.add('is-open');
       }
     });
   });
   if ('IntersectionObserver' in window) {
     const observer = new IntersectionObserver((entries) => {
       const visible = entries.filter(entry => entry.isIntersecting).sort((a,b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
       if (!visible) return;
       const at = secciones.indexOf(visible.target);
       [...nav.children].forEach((button,index) => {
         button.classList.toggle('is-active', index === at);
         if (index === at) button.setAttribute('aria-current', 'true');
         else button.removeAttribute('aria-current');
       });
     }, {rootMargin:'-110px 0px -42% 0px'});
     secciones.forEach(section => observer.observe(section));
   }
   if(meta.dataset.pedidos==='1'){
     const pie=document.createElement('div');pie.className='sf-qr-pedido-fijo';pie.hidden=true;
     const btn=document.createElement('button');btn.type='button';btn.className='sf-qr-pedido-fijo__abrir';
     btn.textContent='Ver pedido';btn.addEventListener('click',()=>{if(typeof window.abrirCarrito==='function')window.abrirCarrito();});
     pie.appendChild(btn);document.body.appendChild(pie);
     const badge=document.getElementById('badge-contador');
     if(badge){const actualizar=()=>{const cantidad=Number(badge.textContent.trim());pie.hidden=!cantidad;badge.closest('button').hidden=!cantidad;};
       actualizar();new MutationObserver(actualizar).observe(badge,{childList:true,characterData:true,subtree:true});}
   }
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',iniciar);else iniciar();
})();

/* STERAK_MENU_QR_20261201_END */

/* STERAK_ADMIN_FLOTANTE_20261201_START
   Abre páginas EXISTENTES de Configuración y Mi negocio dentro del Salón.
   Las operaciones de guardar siguen pasando por sus formularios Django originales.
   NO intercepta enlaces de impresoras: ya existe el modal 6F11.
*/
(function () {
  'use strict';
  // El propio contenido del iframe no abre un segundo modal dentro del primero.
  if (window.self !== window.top) return;
  const ATTR = 'data-sf-admin-modal';
  let overlay = null;
  let iframe = null;
  let opener = null;
  let oldOverflow = '';
  let currentKind = '';
  let transition = false;
  let loginPending = false;
  let cancelLogin = false;

  function refreshCsrf() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (!match) return '';
    const token = decodeURIComponent(match[1]);
    function refresh(doc) {
      doc?.querySelectorAll('input[name="csrfmiddlewaretoken"]').forEach(input => {
        input.value = token;
      });
    }
    refresh(document);
    document.querySelectorAll('iframe').forEach(frame => {
      try { refresh(frame.contentDocument); } catch (_) {}
    });
    return token;
  }

  async function revokeOwner() {
    const form = document.getElementById('sf-owner-session-form');
    const token = refreshCsrf() || form?.querySelector('[name=csrfmiddlewaretoken]')?.value;
    if (!form || !token) throw Error('No se encontró la sesión operativa.');
    const response = await fetch(form.action, {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: {'X-CSRFToken': token}
    });
    if (response.status !== 204) throw Error('No se pudo cerrar la sesión administrativa.');
    refreshCsrf();
  }

  function ownerError() {
    window.alert('No se pudo verificar el acceso de propietario. Revisá la conexión con la web y volvé a intentar.');
  }
  const labels = {
    configuracion: { title: 'Configuración operativa', subtitle: 'Mesas, personal y preferencias' },
    mi_negocio: { title: 'Mi negocio', subtitle: 'Identidad y personalización' },
    carta: { title: 'Carta', subtitle: 'Vista de consulta · sin salir del POS' },
    menu: {title:'Menú y precios', subtitle:'Productos, precios y disponibilidad'},
    precios: {title:'Menú y precios', subtitle:'Productos, precios y disponibilidad'}
  };
  function create() {
    if (overlay) return;
    overlay = document.createElement('div');
    overlay.id = 'sf-admin-flotante';
    overlay.hidden = true;
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-labelledby', 'sf-admin-flotante-titulo');
    overlay.innerHTML =
      '<div class="sf-admin-flotante__velo" data-sf-admin-cerrar></div>' +
      '<div class="sf-admin-flotante__panel" role="document">' +
      '<header class="sf-admin-flotante__cabecera">' +
      '<div><span class="sf-admin-flotante__mini">BUFFET · AJUSTES</span><h2 id="sf-admin-flotante-titulo"></h2>' +
      '<p id="sf-admin-flotante-subtitulo"></p></div>' +
      '<div class="sf-admin-flotante__botones">' +
      '<a class="sf-admin-flotante__completa" href="#" title="Abrir esta sección en pantalla completa">Pantalla completa</a>' +
      '<button class="sf-admin-flotante__cerrar" type="button" data-sf-admin-cerrar aria-label="Cerrar">Cerrar ×</button>' +
      '</div></header>' +
      '<iframe class="sf-admin-flotante__iframe" title="Panel de ajustes" loading="eager"></iframe>' +
      '</div>';
    document.body.appendChild(overlay);
    iframe = overlay.querySelector('iframe');
    overlay.addEventListener('click', function (event) {
      if (event.target.closest('[data-sf-admin-cerrar]')) close();
    });
    iframe.addEventListener('load', function () {
      try {
        const doc = iframe.contentDocument;
        if (!doc || !doc.head) return;
        if (overlay.hidden) return;
        if (currentKind === 'mi_negocio') refreshCsrf();
        const ownerLogin = doc.querySelector('[data-sf-access-window="owner"]');
        overlay.classList.toggle('sf-access-compact', Boolean(ownerLogin));
        if (ownerLogin) {
          ownerLogin.querySelector('input[name="username"]')?.focus();
          const form = ownerLogin.querySelector('form');
          if (form && !form.dataset.sfAjaxOwner) {
            form.dataset.sfAjaxOwner = '1';
            form.addEventListener('submit', submitOwner, true);
          }
        }
        const css = doc.createElement('style');
        css.id = 'sf-admin-flotante-frame-css';
        css.textContent =
          'body{min-height:0!important;overflow:auto!important;}' +
          'body>.navbar,body>#pantalla-carga,.navbar{display:none!important;}' +
          'main:not(.sf-access-window){width:100%!important;max-width:none!important;padding:8px 12px!important;min-width:0!important;}' +
          '.sf-op,.sf-mi-negocio,.sf9-wrap{max-width:none!important;margin:0!important;}' +
          '@media(max-width:750px){main{padding:4px!important;}}';
        if (!doc.getElementById(css.id) && !doc.getElementById('sf-menu-admin-ventana')) doc.head.appendChild(css);
        iframe.contentWindow.addEventListener('keydown', function (ev) {
          if (ev.key === 'Escape' && !ev.defaultPrevented) { ev.preventDefault(); close(); }
        });
      } catch (_) { /* La pantalla completa siempre está disponible como alternativa. */ }
    });
  }
  function hideWindow() {
    overlay.hidden = true;
    overlay.classList.remove('sf-access-compact', 'sf-carta-preview');
    iframe.removeAttribute('src');
    document.body.style.overflow = oldOverflow;
    if (opener && opener.isConnected) opener.focus();
    opener = null;
    currentKind = '';
  }
  async function submitOwner(event) {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (loginPending || transition || overlay.hidden) return;
    const form = event.currentTarget;
    const doc = form.ownerDocument;
    const button = form.querySelector('button[type=submit]');
    const password = form.querySelector('input[name=password]');
    let status = doc.getElementById('sf-owner-feedback');
    if (!status) {
      status = doc.createElement('p');
      status.id = 'sf-owner-feedback';
      status.className = 'sf-access-note';
      status.setAttribute('role', 'status');
      form.prepend(status);
    }
    loginPending = true;
    cancelLogin = false;
    if (button) { button.disabled = true; button.textContent = 'Verificando...'; }
    status.textContent = 'Verificando credenciales...';
    status.className = 'sf-access-note';
    const slow = window.setTimeout(() => {
      if (loginPending && !cancelLogin) status.textContent = 'La respuesta está demorando. Podés cerrar esta ventana y seguir operando.';
    }, 12000);
    let unknown = false;
    try {
      const token = refreshCsrf() || form.querySelector('[name=csrfmiddlewaretoken]')?.value;
      const loginUrl = new URL(form.action, document.baseURI);
      loginUrl.searchParams.set('sf_ajax', '1');
      const response = await fetch(loginUrl.href, {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        redirect: 'error', body: new FormData(form),
        headers: {'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': token}
      });
      refreshCsrf();
      if (cancelLogin) return;
      if (response.status === 429) throw Error('Demasiados intentos. Volvé a intentar en unos minutos.');
      if (response.status === 403) throw Error('La sesión de seguridad venció. Cerrá y volvé a abrir Mi negocio.');
      const data = await response.json().catch(() => null);
      if (response.status === 401) throw Error(data?.error || 'Usuario o contraseña incorrectos.');
      if (response.status === 503 && data?.error) throw Error(data.error);
      if (!response.ok || !data?.ok || typeof data.next !== 'string') {
        unknown = true;
        throw Error('No se pudo completar el acceso (HTTP ' + response.status + '). Cerrá y volvé a intentar.');
      }
      if (cancelLogin) return;
      const next = new URL(data.next, document.baseURI);
      if (next.origin !== window.location.origin) {
        unknown = true;
        throw Error('Respuesta de acceso inválida.');
      }
      iframe.src = next.href;
    } catch (error) {
      if (!cancelLogin) {
        status.className = 'sf-access-errors';
        status.textContent = error.message || 'No se pudo verificar el acceso.';
        if (password) { password.value = ''; password.focus(); }
      }
      // An interrupted transport may have set the session cookie before failing.
      if (error instanceof TypeError) unknown = true;
    } finally {
      window.clearTimeout(slow);
      if (cancelLogin || unknown) {
        transition = true;
        try { await revokeOwner(); }
        catch (_) { ownerError(); }
        finally { transition = false; }
      }
      loginPending = false;
      cancelLogin = false;
      if (button) { button.disabled = false; button.textContent = 'Ingresar'; }
    }
  }
  function open(anchor) {
    const kind = anchor.getAttribute(ATTR);
    if (!labels[kind]) return false;
    let url;
    try { url = new URL(anchor.href, document.baseURI); } catch (_) { return false; }
    if (url.origin !== window.location.origin) return false;
    if (transition || loginPending || (overlay && !overlay.hidden)) return true;
    create();
    function show() {
      currentKind = kind;
      opener = anchor.closest('#sf-panel-nav-menu')
        ? document.getElementById('sf-panel-nav-toggle') || anchor
        : anchor;
      oldOverflow = document.body.style.overflow;
      overlay.querySelector('#sf-admin-flotante-titulo').textContent = labels[kind].title;
      overlay.querySelector('#sf-admin-flotante-subtitulo').textContent = labels[kind].subtitle;
      overlay.querySelector('.sf-admin-flotante__completa').href = url.href;
      overlay.querySelector('.sf-admin-flotante__completa').hidden = kind === 'mi_negocio' || kind === 'carta';
      overlay.classList.toggle('sf-carta-preview', kind === 'carta');
      overlay.classList.toggle('sf-access-compact', kind === 'mi_negocio');
      url.searchParams.set('sf_modal', '1');
      const herramientas = document.getElementById('salon-menu-herramientas');
      if (herramientas) herramientas.open = false;
      overlay.hidden = false;
      document.body.style.overflow = 'hidden';
      iframe.src = url.href;
      overlay.querySelector('.sf-admin-flotante__cerrar').focus();
    }
    if (kind === 'mi_negocio') {
      // Nunca reutilizar una identidad administrativa previa al abrir la ventana.
      transition = true;
      revokeOwner().then(show).catch(ownerError).finally(() => { transition = false; });
    } else {
      show();
    }
    return true;
  }
  async function close() {
    if (!overlay || overlay.hidden || transition) return;
    if (loginPending) {
      // Keep the POS usable; the outstanding login is revoked once it returns.
      // No new owner modal can open until that revocation has completed.
      cancelLogin = true;
      hideWindow();
      return;
    }
    const owner = currentKind === 'mi_negocio';
    transition = true;
    hideWindow();
    try {
      if (owner) await revokeOwner();
    } catch (_) {
      ownerError();
    } finally {
      transition = false;
    }
  }
  document.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const anchor = event.target.closest && event.target.closest('a[' + ATTR + ']');
    if (!anchor) return;
    if (open(anchor)) event.preventDefault();
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && overlay && !overlay.hidden) {
      event.preventDefault(); close();
    }
  });
})();
/* STERAK_ADMIN_FLOTANTE_20261201_END */

/* STERAK_R17_UX */
(function(){
 'use strict';
 function start(){
  const menu=document.querySelector('.menu-principal-moderno');if(!menu)return;
  const meta=document.getElementById('sf-qr-tema-meta');
  const header=document.querySelector('.navbar');if(header&&window.ResizeObserver){const size=()=>document.body.style.setProperty('--sf-r17-nav-height',Math.ceil(header.getBoundingClientRect().height)+'px');new ResizeObserver(size).observe(header);size();}
  const pedidosActivos=meta?.dataset.pedidos==='1';
  menu.querySelectorAll('.tarjeta-producto').forEach(card=>{
   const cont=card.querySelector('.opciones-contenedor'), wrapper=cont?.querySelector('.opciones-wrapper'), add=card.querySelector('.btn-agregar');
   const puedeAgregar=pedidosActivos&&add&&!add.disabled;
   const toggle=cont?.querySelector('.btn-toggle-opciones');
   if(!wrapper||(!puedeAgregar&&!toggle)||!window.HTMLDialogElement)return;
   const sheet=document.createElement('dialog');sheet.className='sf-r17-product-dialog';
   sheet.setAttribute('aria-label',(puedeAgregar ? 'Personalizar ' : 'Opciones de ')+(card.querySelector('h3')?.textContent.trim()||'producto'));
   const head=document.createElement('div');head.className='sf-r17-mod-head';
   const title=document.createElement('h2');title.textContent=card.querySelector('h3')?.textContent.trim()||'Personalizar producto';
   const close=document.createElement('button');close.type='button';close.className='sf-r17-mod-close';close.textContent='Cerrar \u00d7';head.append(title,close);
   const error=document.createElement('p');error.className='sf-r17-mod-error';error.setAttribute('role','status');
   const confirm=document.createElement('button');confirm.type='button';confirm.className='btn-agregar';confirm.textContent='Agregar al pedido';
   sheet.append(head,wrapper);
   if(puedeAgregar)sheet.append(error,confirm);
   cont.append(sheet);card.classList.add('sf-r17-mod-ready');
   let trigger=add;
   if(puedeAgregar){
    add.textContent='+ Elegir';
    add.removeAttribute('onclick');
    add.setAttribute('aria-haspopup','dialog');
   }else{
    trigger=toggle.cloneNode(false);
    trigger.removeAttribute('onclick');
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.classList.add('sf-r17-preview-trigger');
    const grupos = wrapper.querySelectorAll('.opciones-grupo');
    const vista = grupos[0].dataset.clave;
    trigger.textContent = vista === 'variante' ? 'Ver variantes' :
      grupos.length === 1 && vista === 'adicional' ? 'Ver adicionales' : 'Ver opciones';
    toggle.replaceWith(trigger);
   }
   trigger.addEventListener('click',()=>{error.textContent='';wrapper.style.display='flex';sheet.showModal();});
   close.onclick=()=>{if(!confirm.disabled)sheet.close();};
   sheet.addEventListener('cancel',e=>{if(confirm.disabled)e.preventDefault();});
   sheet.addEventListener('close',()=>{trigger.focus({preventScroll:true});});
   if(!puedeAgregar)return;
   confirm.onclick=()=>{
    const missing=[...cont.querySelectorAll('.opciones-grupo[data-requerido="true"]')].find(g=>!g.querySelector('input:checked'));
    if(missing){error.textContent='Seleccion\u00e1 una opci\u00f3n en cada grupo obligatorio.';missing.querySelector('input')?.focus();return;}
    error.textContent='';agregarConOpciones(Number(cont.dataset.id),confirm);
   };
  });
  if(!pedidosActivos)return;
  const badge=document.getElementById('badge-contador'),btn=document.querySelector('.sf-qr-pedido-fijo__abrir');
  if (badge && btn) {
   let secuencia = 0;
   const formato = new Intl.NumberFormat('es-AR', {style:'currency', currency:'ARS', minimumFractionDigits:0, maximumFractionDigits:2});
   const actualizar = async () => {
    const consulta = ++secuencia;
    try {
     const respuesta = await fetch('/carrito/ver/', {credentials:'same-origin', cache:'no-store'});
     if (!respuesta.ok) return;
     const datos = await respuesta.json();
     if (consulta !== secuencia) return;
     const cantidad = (datos.items || []).reduce((total, item) => total + Number(item.cantidad || 0), 0);
     const texto = 'Ver pedido (' + cantidad + ') \u00b7 ' + formato.format(Number(datos.total_general || 0));
     if (btn.textContent !== texto) btn.textContent = texto;
     // Una sola consulta inicial informa tanto el contador como el importe.
     if (badge.textContent.trim() !== String(cantidad)) {
      badge.textContent = cantidad;
      observador.takeRecords();
     }
    } catch (error) {
     // La próxima modificación del carrito vuelve a consultar el servidor.
    }
   };
   const observador = new MutationObserver(actualizar);
   observador.observe(badge, {childList:true, characterData:true, subtree:true});
   actualizar();
  }
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();

/* R17.3: close tools and embedded product form. */
document.addEventListener('DOMContentLoaded', function(){
 const tools = document.getElementById('salon-menu-herramientas');
 if(tools){
  document.addEventListener('click', function(e){if(tools.open && !tools.contains(e.target)) tools.open=false;});
  document.addEventListener('keydown', function(e){if(e.key==='Escape'&&tools.open)tools.open=false;});
 }
 const cancelar=document.getElementById('sf-r173-cerrar-producto');
 if(cancelar) cancelar.addEventListener('click',function(){
  if(window.parent!==window)window.parent.postMessage({tipo:'sm-producto-cerrar'},window.location.origin);
  else window.location.href='/dashboard/?tab=menu';
 });
});

/* #SF_SEGUIMIENTO_CLIENTE */
(() => {
  const root = document.getElementById('seguimiento-pedido');
  if (!root) return;
  const card = document.getElementById('statusCard');
  const icono = document.getElementById('statusIcon');
  const titulo = document.getElementById('statusTitle');
  const descripcion = document.getElementById('statusDesc');
  const pasos = document.getElementById('seguimiento-pasos');
  const avisos = document.getElementById('seguimiento-avisos');
  const btn = document.getElementById('btn-sonido');
  const nota = document.getElementById('seguimiento-nota');
  const volver = document.getElementById('seguimiento-volver');
  const conexion = document.getElementById('seguimiento-conexion');
  const confirmarPago = document.getElementById('confirmar-pago-al-volver');
  const reintentar = document.getElementById('seguimiento-reintentar');
  const whatsapp = document.getElementById('seguimiento-whatsapp');
  const audio = new Audio(root.dataset.sonido);
  let estadoAnterior = root.dataset.estado;
  let consultando = false;
  let proximaConsultaMp = 0;
  let sonido = false;
  let notificaciones = false;

  function establecerPaso(indice) {
    pasos.querySelectorAll('.step').forEach((paso, i) => {
      paso.classList.toggle('done', i < indice);
      paso.classList.toggle('active', i === indice);
      if (i === indice) paso.setAttribute('aria-current', 'step');
      else paso.removeAttribute('aria-current');
    });
  }

  function mostrarIcono(valor) {
    icono.replaceChildren();
    if (valor === 'preparando') {
      const img = document.createElement('img');
      img.src = card.classList.contains('preparacion') ? root.dataset.cocina : root.dataset.carga;
      img.alt = '';
      img.width = img.height = 140;
      icono.append(img);
    } else {
      const nodo = document.createElement('span');
      nodo.className = valor === 'cargando' ? 'loader-modern' : 'seguimiento-simbolo';
      nodo.textContent = valor === 'cargando' ? '' : valor;
      icono.append(nodo);
    }
  }

  function actualizarInterfaz(estado, entrega, pago) {
    const retiro = root.dataset.puestoNombre;
    const cerrado = ['rechazado','cancelado','pago_rechazado'].includes(estado);
    const entregado = estado === 'entregado';
    card.className = 'status-card ' + estado;
    pasos.hidden = cerrado;
    avisos.hidden = cerrado || entregado || estado === 'listo';
    volver.hidden = !(cerrado || entregado);
    if (whatsapp) whatsapp.hidden = estado !== 'pendiente_confirmacion';
    if (reintentar) reintentar.hidden = estado !== 'pendiente';
    let paso = 0, imagen = 'preparando', encabezado, texto;
    switch (estado) {
      case 'pendiente_confirmacion':
        encabezado = 'Pedido pendiente de confirmación';
        texto = 'Recibimos tu pedido. Estamos esperando que lo confirmen.';
        break;
      case 'pendiente':
        if (pago === 'efectivo') {
          imagen = '$'; encabezado = 'Pago pendiente';
          texto = 'Acercate al mostrador para pagar tu pedido.';
        } else {
          encabezado = 'Verificando pago';
          texto = 'Estamos esperando la confirmación del pago online.';
        }
        break;
      case 'preparacion':
        paso = 1; encabezado = 'Estamos preparando tu pedido';
        texto = '¡Ya está en cocina! Te avisamos cuando esté listo.';
        break;
      case 'demorado':
        paso = 1; imagen = '⌛'; encabezado = 'Un poco de demora';
        texto = 'Estamos preparando muchos pedidos. Gracias por tu paciencia.';
        break;
      case 'listo':
        paso = 2; imagen = '✓';
        encabezado = '¡Tu pedido está listo!';
        texto = entrega === 'mesa' ? 'Ya te lo estamos llevando a la mesa.' : 'Podés retirarlo en ' + retiro + '. ¡Buen provecho!';
        break;
      case 'entregado':
        paso = 2; imagen = '✓'; encabezado = 'Pedido entregado';
        texto = '¡Buen provecho!';
        break;
      case 'pago_rechazado':
        imagen = '✕'; encabezado = 'Pago no aprobado';
        texto = 'Mercado Pago no confirmó el pago. Tu pedido todavía no pasó a cocina.';
        break;
      case 'rechazado':
      case 'cancelado':
        imagen = '✕'; encabezado = estado === 'rechazado' ? 'Pedido rechazado' : 'Pedido cancelado';
        texto = 'El Buffet cerró esta solicitud.';
        break;
      default:
        imagen = 'cargando'; encabezado = 'Recibimos tu pedido';
        texto = 'Estamos consultando su estado.';
    }
    titulo.textContent = encabezado;
    descripcion.textContent = texto;
    mostrarIcono(imagen);
    establecerPaso(cerrado ? -1 : paso);
  }

  btn.addEventListener('click', async () => {
    if (sonido || notificaciones) {
      sonido = notificaciones = false;
    } else {
      try { await audio.play(); audio.pause(); audio.currentTime = 0; sonido = true; } catch {}
      if ('Notification' in window) {
        try { notificaciones = await Notification.requestPermission() === 'granted'; } catch {}
      }
    }
    const activo = sonido || notificaciones;
    btn.setAttribute('aria-pressed', String(activo));
    btn.querySelector('span').textContent = activo ? 'Avisos activados' : 'Activar avisos';
    nota.textContent = activo ? 'Te avisaremos mientras esta pantalla esté abierta.' : 'Dejá esta pantalla abierta para consultar el estado.';
  });

  function notificar() {
    if (navigator.vibrate) navigator.vibrate([180, 80, 180]);
    if (notificaciones && 'Notification' in window && Notification.permission === 'granted') {
      try { new Notification(titulo.textContent, {body: descripcion.textContent}); } catch {}
    }
    if (sonido) {audio.currentTime = 0; audio.play().catch(() => {});}
  }

  async function revisarEstado() {
    if (consultando || document.hidden || ['rechazado', 'cancelado', 'entregado'].includes(estadoAnterior)) return;
    consultando = true;
    try {
      if (confirmarPago && Date.now() >= proximaConsultaMp &&
          ['pendiente','pago_rechazado'].includes(estadoAnterior)) {
        proximaConsultaMp = Date.now() + 15000;
        try { await fetch(confirmarPago.action, {method:'POST', body:new FormData(confirmarPago), cache:'no-store',
                 headers:{'X-Requested-With':'XMLHttpRequest'}, signal:AbortSignal.timeout(16000)}); } catch {}
      }
      const respuesta = await fetch(root.dataset.estadoUrl, {cache:'no-store', signal:AbortSignal.timeout(6000)});
      if (!respuesta.ok || respuesta.redirected) throw new Error('No disponible');
      const datos = await respuesta.json();
      if (!datos.success) throw new Error('No disponible');
      conexion.hidden = true;
      if (datos.estado !== estadoAnterior) {
        estadoAnterior = datos.estado;
        actualizarInterfaz(datos.estado, datos.tipo_entrega, datos.tipo_pago);
        notificar();
      }
    } catch {
      conexion.hidden = false;
      conexion.textContent = 'Sin conexión. Volveremos a consultar tu pedido.';
    } finally {
      consultando = false;
    }
  }

  actualizarInterfaz(estadoAnterior, root.dataset.entrega, root.dataset.pago);
  revisarEstado();
  window.setInterval(revisarEstado, 5000);
  document.addEventListener('visibilitychange', revisarEstado);
  window.addEventListener('online', revisarEstado);
})();
