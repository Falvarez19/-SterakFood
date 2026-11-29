    // SF_6F12F_R42_TICKET: historial compacto, ticket real bajo demanda; solo lectura.
    function abrirHistorialFlotanteR41() {
        var url = root.getAttribute('data-shared-history-url');
        var ticketUrlPlantilla = root.getAttribute('data-shared-history-ticket-url');
        if (!url || !ticketUrlPlantilla) {
            Swal.fire({icon:'warning', title:'Historial no disponible',
                text:'Falta publicar la API de historial y tickets R4.2.',
                background:'var(--card-bg)', color:'var(--text-color)'});
            return;
        }
        var ventas = [], medioActivo = 'todos', mozoActivo = 'todos', solicitud = 0;
        var ticketPanel = null, cerrandoTicket = null, ticketSolicitud = 0;
        var medios = [
            {id:'todos', nombre:'Todos'}, {id:'efectivo', nombre:'Efectivo'},
            {id:'debito', nombre:'Débito'}, {id:'mercadopago', nombre:'Mercado Pago'},
            {id:'cuenta_corriente', nombre:'A cuenta'}
        ];
        function medioNombre(id) {
            var medio = medios.find(function(m){return m.id === id;});
            return medio ? medio.nombre : String(id || '');
        }
        function cerrarTicket() {
            ticketSolicitud++;
            if (ticketPanel && ticketPanel.parentNode) ticketPanel.parentNode.removeChild(ticketPanel);
            ticketPanel = null;
            if (cerrandoTicket) document.removeEventListener('keydown', cerrandoTicket);
            cerrandoTicket = null;
        }
        function abrirTicket(id) {
            var idNumero = Number(id);
            if (!Number.isSafeInteger(idNumero) || idNumero < 1) return;
            cerrarTicket();
            var actual = ++ticketSolicitud;
            var panel = document.createElement('div');
            panel.className = 'sf12f-r42-overlay';
            panel.innerHTML = '<section class="sf12f-r42-ticket" role="dialog" aria-modal="true" aria-label="Detalle del ticket">' +
                '<header class="sf12f-r42-tickethead"><div><span class="sf12f-r42-eyebrow">DETALLE DE VENTA</span>' +
                '<h3>Ticket #' + idNumero + '</h3></div>' +
                '<button type="button" class="sf12f-r42-close" aria-label="Cerrar ticket">×</button></header>' +
                '<div class="sf12f-r42-ticketbody" role="status">Consultando los productos guardados en Neon...</div>' +
                '<footer class="sf12f-r42-footer"><span>Consulta de solo lectura</span>' +
                '<button type="button" class="sf12f-r42-back">Volver al historial</button></footer></section>';
            document.body.appendChild(panel);
            ticketPanel = panel;
            cerrandoTicket = function(evento) { if (evento.key === 'Escape') {evento.stopPropagation(); cerrarTicket();} };
            document.addEventListener('keydown', cerrandoTicket);
            panel.addEventListener('click', function(evento) {
                if (evento.target === panel || evento.target.closest('.sf12f-r42-close, .sf12f-r42-back')) cerrarTicket();
            });
            var closeButton = panel.querySelector('.sf12f-r42-close');
            if (closeButton) closeButton.focus();
            var detalleURL = ticketUrlPlantilla.replace(/\/0\/$/, '/' + idNumero + '/');
            if (detalleURL === ticketUrlPlantilla) {
                panel.querySelector('.sf12f-r42-ticketbody').textContent = 'Dirección del ticket no configurada.';
                return;
            }
            fetch(detalleURL, {credentials:'same-origin', cache:'no-store'})
            .then(function(resp) {
                return resp.json().catch(function(){return {};}).then(function(data){
                    if (!resp.ok || data.status !== 'ok' || !data.ticket) throw new Error(data.mensaje || 'No se pudo consultar el ticket');
                    return data.ticket;
                });
            }).then(function(ticket) {
                if (actual !== ticketSolicitud || ticketPanel !== panel) return;
                var cuerpo = panel.querySelector('.sf12f-r42-ticketbody');
                var filas = Array.isArray(ticket.items) ? ticket.items : [];
                var filaHTML = filas.map(function(item) {
                    var opciones = Array.isArray(item.opciones) && item.opciones.length ?
                        '<small>' + item.opciones.map(escapar).join(' · ') + '</small>' : '';
                    return '<tr><td>' + escapar(item.cantidad) + '</td><td><strong>' + escapar(item.producto) +
                        '</strong>' + opciones + '</td><td>' + dinero(item.precio_unitario) +
                        '</td><td>' + dinero(item.subtotal) + '</td></tr>';
                }).join('');
                cuerpo.innerHTML = '<div class="sf12f-r42-meta">' +
                    '<div><span>Mesa</span><strong>' + escapar(ticket.mesa || '-') + '</strong></div>' +
                    '<div><span>Mozo</span><strong>' + escapar(ticket.mozo || 'Sin asignar') + '</strong></div>' +
                    '<div><span>Fecha y hora</span><strong>' + escapar(ticket.fecha || '-') + '</strong></div>' +
                    '<div><span>Medio</span><strong>' + escapar(medioNombre(ticket.medio)) + '</strong></div>' +
                    '</div><div class="sf12f-r42-state">Estado: <strong>' + escapar(ticket.estado || '') + '</strong></div>' +
                    (filas.length ? '<div class="sf12f-r42-items"><table><thead><tr><th>Cant.</th><th>Producto</th><th>Unitario</th><th>Subtotal</th></tr></thead><tbody>' +
                        filaHTML + '</tbody></table></div>' :
                        '<p class="sf12f-r42-noitems">Detalle de productos no disponible para esta operación.</p>') +
                    '<div class="sf12f-r42-total"><span>TOTAL DEL TICKET</span><strong>' + dinero(ticket.total) + '</strong></div>' +
                    (ticket.nota_nombre ? '<p class="sf12f-r42-note">' + escapar(ticket.nota_nombre) + '</p>' : '');
            }).catch(function(err) {
                if (actual !== ticketSolicitud || ticketPanel !== panel) return;
                panel.querySelector('.sf12f-r42-ticketbody').textContent = 'No se pudo obtener el ticket: ' + err.message;
            });
        }
        Swal.fire({
            title:'Historial de cobros',
            html:'<div class="sf12f-r42">' +
                '<p class="sf12f-r42-intro">Ventas de salón confirmadas en Neon · últimas 60 operaciones no archivadas.</p>' +
                '<div class="sf12f-r42-controls">' +
                '<div class="sf12f-r41-filtro"><span>MEDIO DE PAGO</span><div id="sf12f-r41-medios" class="sf12f-r41-chips"></div></div>' +
                '<div class="sf12f-r41-filtro"><span>MOZO</span><div id="sf12f-r41-mozos" class="sf12f-r41-chips"></div></div>' +
                '</div><div class="sf12f-r41-barra"><span id="sf12f-r41-resumen">Consultando Neon...</span>' +
                '<button type="button" id="sf12f-r41-actualizar">↻ Actualizar</button></div>' +
                '<div id="sf12f-r41-tabla" class="sf12f-r41-tabla" role="region" aria-label="Resultados filtrados">Cargando...</div>' +
                '<p id="sf12f-r41-estado" class="sf12f-r41-estado" role="status"></p></div>',
            width:'920px',
            confirmButtonText:'Cerrar',
            confirmButtonColor:'var(--naranja-sterak, #ff7500)',
            background:'var(--card-bg)', color:'var(--text-color)',
            customClass:{popup:'sf12f-r41-popup sf12f-r42-popup'},
            willClose: cerrarTicket,
            didOpen:function() {
                var pane = Swal.getHtmlContainer();
                if (!pane) return;
                var filtrosMedio = pane.querySelector('#sf12f-r41-medios');
                var filtrosMozo = pane.querySelector('#sf12f-r41-mozos');
                var resultado = pane.querySelector('#sf12f-r41-tabla');
                var resumen = pane.querySelector('#sf12f-r41-resumen');
                var estado = pane.querySelector('#sf12f-r41-estado');
                var actualizar = pane.querySelector('#sf12f-r41-actualizar');
                function boton(tipo, id, titulo, activo) {
                    return '<button type="button" data-sf12f-filtro="' + tipo + '" data-sf12f-valor="' +
                        escapar(id) + '" aria-pressed="' + (activo ? 'true' : 'false') + '"' +
                        ' class="' + (activo ? 'is-active' : '') + '">' + escapar(titulo) + '</button>';
                }
                function dibujarFiltros() {
                    filtrosMedio.innerHTML = medios.map(function(item){
                        return boton('medio', item.id, item.nombre, medioActivo === item.id);
                    }).join('');
                    var mozos = [];
                    ventas.forEach(function(venta){
                        var nombre = String(venta.mozo || '').trim();
                        if (nombre && mozos.indexOf(nombre) < 0) mozos.push(nombre);
                    });
                    mozos.sort(function(a,b){return a.localeCompare(b, 'es');});
                    if (mozoActivo !== 'todos' && mozos.indexOf(mozoActivo) < 0) mozoActivo = 'todos';
                    filtrosMozo.innerHTML = boton('mozo', 'todos', 'Todos', mozoActivo === 'todos') +
                        mozos.map(function(nombre){return boton('mozo', nombre, nombre, mozoActivo === nombre);}).join('') +
                        (!mozos.length ? '<span class="sf12f-r41-vacio">Sin mozos registrados</span>' : '');
                }
                function dibujarVentas() {
                    var posicion = resultado.scrollTop;
                    var visibles = ventas.filter(function(venta){
                        return (medioActivo === 'todos' || venta.medio === medioActivo) &&
                            (mozoActivo === 'todos' || String(venta.mozo || '').trim() === mozoActivo);
                    });
                    var cobrado = 0, fiado = 0;
                    visibles.forEach(function(venta){
                        var importe = Number(venta.total);
                        if (!Number.isFinite(importe)) return;
                        if (venta.medio === 'cuenta_corriente') fiado += importe;
                        else cobrado += importe;
                    });
                    resumen.textContent = visibles.length + ' operación' + (visibles.length === 1 ? '' : 'es') +
                        ' · Cobrado ' + dinero(cobrado) + (fiado ? ' · A cuenta ' + dinero(fiado) : '');
                    if (!visibles.length) {
                        resultado.textContent = 'No hay cobros que coincidan con los filtros seleccionados.';
                        return;
                    }
                    resultado.innerHTML = '<table><thead><tr><th>Fecha</th><th>Mesa</th><th>Mozo</th><th>Medio</th><th>Importe</th><th></th></tr></thead><tbody>' +
                        visibles.map(function(venta){
                            var id = Number(venta.id);
                            if (!Number.isSafeInteger(id) || id < 1) return '';
                            return '<tr class="sf12f-r42-venta" tabindex="0" role="button" data-sf12f-ticket="' + id + '"' +
                                ' aria-label="Ver ticket de la mesa ' + escapar(venta.mesa || '') + '">' +
                                '<td>' + escapar(venta.fecha || '') + '</td><td><b>' + escapar(venta.mesa || '') + '</b></td>' +
                                '<td>' + escapar(venta.mozo || 'Sin asignar') + '</td><td><span class="sf12f-r42-medio">' +
                                escapar(medioNombre(venta.medio)) + '</span></td><td class="sf12f-r42-importe">' +
                                dinero(venta.total) + '</td><td class="sf12f-r42-indicador">Ver ›</td></tr>';
                        }).join('') + '</tbody></table>';
                    resultado.scrollTop = posicion;
                }
                function filtrar(evento) {
                    var elegido = evento.target.closest('button[data-sf12f-filtro]');
                    if (!elegido || !pane.contains(elegido)) return;
                    var tipo = elegido.getAttribute('data-sf12f-filtro');
                    var valor = elegido.getAttribute('data-sf12f-valor');
                    if (tipo === 'medio') medioActivo = valor;
                    if (tipo === 'mozo') mozoActivo = valor;
                    dibujarFiltros(); dibujarVentas();
                }
                filtrosMedio.addEventListener('click', filtrar);
                filtrosMozo.addEventListener('click', filtrar);
                resultado.addEventListener('click', function(evento){
                    var fila = evento.target.closest('[data-sf12f-ticket]');
                    if (fila && resultado.contains(fila)) abrirTicket(fila.getAttribute('data-sf12f-ticket'));
                });
                resultado.addEventListener('keydown', function(evento){
                    if (evento.key !== 'Enter' && evento.key !== ' ') return;
                    var fila = evento.target.closest('[data-sf12f-ticket]');
                    if (fila && resultado.contains(fila)) { evento.preventDefault(); abrirTicket(fila.getAttribute('data-sf12f-ticket')); }
                });
                function cargar() {
                    var consulta = ++solicitud;
                    actualizar.disabled = true;
                    estado.textContent = 'Actualizando historial central...';
                    fetch(url, {credentials:'same-origin', cache:'no-store'})
                    .then(function(resp){
                        return resp.json().catch(function(){return {};}).then(function(data){
                            if (!resp.ok || data.status !== 'ok' || !Array.isArray(data.ventas))
                                throw new Error(data.mensaje || 'No se pudo consultar Neon');
                            return data;
                        });
                    }).then(function(data){
                        if (consulta !== solicitud || !document.body.contains(pane)) return;
                        ventas = data.ventas.filter(function(v){return v && typeof v === 'object';});
                        dibujarFiltros(); dibujarVentas();
                        estado.textContent = 'Hacé clic en una venta para ver sus productos · Solo lectura';
                    }).catch(function(error){
                        if (consulta !== solicitud || !document.body.contains(pane)) return;
                        if (!ventas.length) { resultado.textContent = 'Historial no disponible; no se modificaron ventas.'; resumen.textContent = 'Sin conexión con Neon'; }
                        estado.textContent = 'No se pudo actualizar: ' + error.message;
                    }).finally(function(){if (consulta === solicitud) actualizar.disabled = false;});
                }
                actualizar.addEventListener('click', cargar);
                dibujarFiltros(); cargar();
            }
        });
    }
    var btnHistorialR41 = document.getElementById('sf12f-ver-historial');
    if (btnHistorialR41) btnHistorialR41.addEventListener('click', abrirHistorialFlotanteR41);

