    function abrirHistorialFlotanteR41() {
        var url = root.getAttribute('data-shared-history-url');
        if (!url) {
            Swal.fire({icon:'warning', title:'Historial no disponible',
                text:'Todavía no está publicada la API de historial R4.',
                background:'var(--card-bg)', color:'var(--text-color)'});
            return;
        }
        var ventas = [];
        var medioActivo = 'todos';
        var mozoActivo = 'todos';
        var solicitud = 0;
        var medios = [
            {id:'todos', nombre:'Todos'},
            {id:'efectivo', nombre:'Efectivo'},
            {id:'debito', nombre:'Débito'},
            {id:'mercadopago', nombre:'Mercado Pago'},
            {id:'cuenta_corriente', nombre:'A cuenta'}
        ];
        Swal.fire({
            title:'Historial de cobros',
            html:'<div class="sf12f-r41">' +
                '<p class="sf12f-r41-subtitle">Ventas de salón confirmadas en Neon · últimas 60 operaciones no archivadas.</p>' +
                '<div class="sf12f-r41-filtro"><span>Medio de pago</span><div id="sf12f-r41-medios" class="sf12f-r41-chips"></div></div>' +
                '<div class="sf12f-r41-filtro"><span>Mozo</span><div id="sf12f-r41-mozos" class="sf12f-r41-chips"></div></div>' +
                '<div class="sf12f-r41-barra"><span id="sf12f-r41-resumen">Consultando Neon...</span>' +
                '<button type="button" id="sf12f-r41-actualizar">Actualizar</button></div>' +
                '<div id="sf12f-r41-tabla" class="sf12f-r41-tabla" role="region" aria-label="Resultados filtrados">Cargando...</div>' +
                '<p id="sf12f-r41-estado" class="sf12f-r41-estado" role="status"></p>' +
                '</div>',
            width:'880px',
            confirmButtonText:'Cerrar',
            confirmButtonColor:'var(--naranja-sterak, #ff7500)',
            background:'var(--card-bg)', color:'var(--text-color)',
            customClass:{popup:'sf12f-r41-popup'},
            didOpen:function () {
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
                    filtrosMedio.innerHTML = medios.map(function(item) {
                        return boton('medio', item.id, item.nombre, medioActivo === item.id);
                    }).join('');
                    var mozos = [];
                    ventas.forEach(function(venta) {
                        var nombre = String(venta.mozo || '').trim();
                        if (nombre && mozos.indexOf(nombre) < 0) mozos.push(nombre);
                    });
                    mozos.sort(function(a,b){return a.localeCompare(b, 'es');});
                    if (mozoActivo !== 'todos' && mozos.indexOf(mozoActivo) < 0) mozoActivo = 'todos';
                    filtrosMozo.innerHTML = boton('mozo', 'todos', 'Todos', mozoActivo === 'todos') +
                        mozos.map(function(nombre){return boton('mozo', nombre, nombre, mozoActivo === nombre);}).join('') +
                        (!mozos.length ? '<span class="sf12f-r41-vacio">Sin mozos registrados en estas ventas</span>' : '');
                }
                function dibujarVentas() {
                    var visibles = ventas.filter(function(venta) {
                        return (medioActivo === 'todos' || venta.medio === medioActivo) &&
                            (mozoActivo === 'todos' || String(venta.mozo || '').trim() === mozoActivo);
                    });
                    var cobrado = 0, fiado = 0;
                    visibles.forEach(function(venta) {
                        var importe = Number(venta.total);
                        if (!Number.isFinite(importe)) return;
                        if (venta.medio === 'cuenta_corriente') fiado += importe;
                        else cobrado += importe;
                    });
                    resumen.textContent = visibles.length + ' venta' + (visibles.length === 1 ? '' : 's') +
                        ' · Cobrado ' + dinero(cobrado) + (fiado ? ' · A cuenta ' + dinero(fiado) : '');
                    if (!visibles.length) {
                        resultado.textContent = 'No hay cobros que coincidan con los filtros seleccionados.';
                        return;
                    }
                    resultado.innerHTML = '<table><thead><tr><th>Fecha</th><th>Mesa</th><th>Mozo</th><th>Medio</th><th>Importe</th></tr></thead><tbody>' +
                        visibles.map(function(venta) {
                            var tipo = medios.find(function(item){return item.id === venta.medio;});
                            return '<tr><td>' + escapar(venta.fecha || '') + '</td><td>' + escapar(venta.mesa || '') +
                                '</td><td>' + escapar(venta.mozo || 'Sin asignar') + '</td><td>' +
                                escapar(tipo ? tipo.nombre : venta.medio || '') + '</td><td>' + dinero(venta.total) + '</td></tr>';
                        }).join('') + '</tbody></table>';
                }
                function filtrar(evento) {
                    var elegido = evento.target.closest('button[data-sf12f-filtro]');
                    if (!elegido || !pane.contains(elegido)) return;
                    var tipo = elegido.getAttribute('data-sf12f-filtro');
                    var valor = elegido.getAttribute('data-sf12f-valor');
                    if (tipo === 'medio') medioActivo = valor;
                    if (tipo === 'mozo') mozoActivo = valor;
                    dibujarFiltros();
                    dibujarVentas();
                }
                filtrosMedio.addEventListener('click', filtrar);
                filtrosMozo.addEventListener('click', filtrar);
                function cargar() {
                    var consulta = ++solicitud;
                    actualizar.disabled = true;
                    estado.textContent = 'Actualizando historial central...';
                    fetch(url, {credentials:'same-origin', cache:'no-store'})
                    .then(function(resp) {
                        return resp.json().catch(function(){return {};}).then(function(datos) {
                            if (!resp.ok || datos.status !== 'ok' || !Array.isArray(datos.ventas))
                                throw new Error(datos.mensaje || 'No se pudo consultar Neon');
                            return datos;
                        });
                    }).then(function(datos) {
                        if (consulta !== solicitud || !document.body.contains(pane)) return;
                        ventas = datos.ventas.filter(function(v){return v && typeof v === 'object';});
                        dibujarFiltros();
                        dibujarVentas();
                        estado.textContent = 'Solo lectura · Los importes no se suman nuevamente a caja Desktop.';
                    }).catch(function(error) {
                        if (consulta !== solicitud || !document.body.contains(pane)) return;
                        if (!ventas.length) {
                            resultado.textContent = 'Historial no disponible. No se alteraron ventas locales.';
                            resumen.textContent = 'Sin conexión con Neon';
                        }
                        estado.textContent = 'No se pudo actualizar: ' + error.message;
                    }).finally(function(){if (consulta === solicitud) actualizar.disabled = false;});
                }
                actualizar.addEventListener('click', cargar);
                dibujarFiltros();
                cargar();
            }
        });
    }
    var btnHistorialR41 = document.getElementById('sf12f-ver-historial');
    if (btnHistorialR41) btnHistorialR41.addEventListener('click', abrirHistorialFlotanteR41);
