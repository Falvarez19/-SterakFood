"""Agente de comandas Windows/LAN; usa únicamente SQLite local.

No consume APIs HTTP ni emite comprobantes ARCA. Un envío con resultado incierto
NO se repite automáticamente: el operador debe comprobar la impresora primero.
"""
from __future__ import annotations
import re
import socket
import textwrap
from django.db import transaction
from django.utils import timezone
from pedidos.models import Pedido, ImpresionComprobanteCuenta, ConfiguracionImpresorasPOS
from .models import ImpresionLocal6D, AjustesDesktop6D

MAX_BATCH = 20


def _texto(value):
    s = str(value or '').replace('\r', ' ').replace('\n',' ')
    return ''.join(c if ord(c) >= 32 else ' ' for c in s)[:200]


def _sin_importes(value):
    # Cocina y barra NO deben ver precios, ni suplementos dentro de variantes.
    return re.sub(r'\s*\(\s*[+-]\s*\$?\s*\d+(?:[.,]\d{1,2})?\s*\)', '', _texto(value))


# SF_TICKET_6F9_R4_FECHA_HORA_GRACIAS

def _fecha_hora_ticket():
    # Momento de impresion, no la fecha en la que se agrego la comanda.
    momento = timezone.localtime(timezone.now())
    return momento.strftime('%d/%m/%Y'), momento.strftime('%H:%M')


def _importe_ticket(valor):
    # Solo formato visual: no cambia el importe guardado en SQLite.
    from decimal import Decimal
    cantidad = Decimal(str(valor))
    visual = f'{cantidad:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    if visual.endswith(',00'):
        visual = visual[:-3]
    return '$' + visual


def _alinear_importe(descripcion, importe, ancho=48):
    # Una sola linea si alcanza; si no, el importe se imprime a la derecha abajo.
    descripcion = _texto(descripcion)
    importe = _texto(importe)
    if len(descripcion) + len(importe) + 1 <= ancho:
        return [descripcion + ' ' * (ancho - len(descripcion) - len(importe)) + importe]
    lineas = textwrap.wrap(descripcion, width=ancho, break_long_words=True) or ['']
    return lineas + [importe.rjust(ancho)]


def _raw(lines, compacta=False):
    """ESC/POS. Caja 80 mm: fuente A, 48 columnas, centrado y total visible.

    Cocina/barra conservan el comportamiento anterior; no se tocan facturas.
    Los comandos se emiten como bytes, no en lineas de texto sin sanear.
    """
    # SF80MM_V1_LEGIBLE
    if not compacta:
        contenido = '\n'.join(_texto(x) for x in lines) + '\n\n\n\n'
        return b'\x1b@' + contenido.encode('cp850', errors='replace') + b'\x1dV\x00'

    data = bytearray(b'\x1b@\x1bM\x00\x1b!\x00\x1d!\x00\x1bE\x00\x1ba\x00')
    # Fuente A normal (la B anterior imprimia demasiado chico).
    for pos, linea in enumerate(lines):
        s = _texto(linea)
        total = s.startswith('TOTAL') and '$' in s
        gracias = s == 'GRACIAS POR ELEGIRNOS'
        aviso = s == 'NO VALIDO COMO FACTURA'
        if pos == 0:
            data.extend(b'\x1ba\x01\x1bE\x01')       # marca centrada y negrita
        elif pos == 1:
            data.extend(b'\x1bE\x00')                  # titulo centrado normal
        elif pos == 3:
            data.extend(b'\x1ba\x00')                  # detalle a la izquierda
        if total:
            data.extend(b'\x1ba\x00\x1bE\x01\x1d!\x01')  # doble alto, mismo ancho
        elif gracias:
            data.extend(b'\x1ba\x01\x1bE\x01')
        elif aviso:
            data.extend(b'\x1ba\x01\x1bE\x00')
        data.extend(s.encode('cp850', errors='replace'))
        data.extend(b'\n')
        if total:
            data.extend(b'\x1d!\x00\x1bE\x00')
    data.extend(b'\x1bE\x00\x1ba\x00\n\n\n\x1dV\x00')
    return bytes(data)


def _pedido_bytes(p, destino):
    # SF_CONTROL_80_R8_3COLUMNAS: solo control impreso de CAJA, nunca comandas ni ARCA.
    if destino == 'caja':
        from ticket_80mm_r8 import ticket_desktop_80mm
        return ticket_desktop_80mm(p)
    if destino != 'caja' and p.tipo_entrega != 'para_llevar':
        raise ValueError('Salón manual no envía comandas a cocina.')

    fecha, hora = _fecha_hora_ticket()
    if destino == 'caja':
        lines = ['STERAKFOOD', 'CONTROL DE MESA',
                 'FECHA: ' + fecha + '  HORA: ' + hora, '']
    else:
        # En cocina se conserva el ID interno, necesario para distinguir comandas.
        lines = ['COMANDA PARA LLEVAR', 'PEDIDO #' + str(p.pk),
                 'FECHA: ' + fecha + '  HORA: ' + hora]

    # R25G3_ENTREGAS - kitchen fallback.
    if destino != 'caja' and p.tipo_entrega == 'para_llevar':
        modalidad=getattr(getattr(p,'entrega_r25',None),'modalidad','')
        if modalidad: lines.append('ENVIO A DOMICILIO' if modalidad=='domicilio' else 'RETIRA EN LOCAL')
    if p.numero_mesa:
        lines.append('MESA: ' + _texto(p.numero_mesa))
    if p.mozo:
        lines.append('MOZO: ' + _texto(p.mozo))
    nombre_cliente = _texto(p.nombre_cliente or '').strip()
    if nombre_cliente and not nombre_cliente.upper().startswith('POS SALON'):
        lines.append('CLIENTE: ' + nombre_cliente)
    lines.append('-' * (48 if destino == 'caja' else 32))

    for d in p.items.select_related('producto').all():
        nombre = _texto(d.producto.nombre if d.producto else 'Producto eliminado').upper()
        encabezado = f'{d.cantidad}x {nombre}'
        if destino == 'caja':
            subtotal = d.precio_unitario * d.cantidad
            lines.extend(_alinear_importe(encabezado, _importe_ticket(subtotal)))
        else:
            lines.extend(textwrap.wrap(encabezado, width=32))
        for campo in ('variante_elegida', 'guarnicion_elegida', 'punto_coccion_elegido',
                      'relleno_elegido', 'salsa_elegida', 'adicional_elegido', 'hielo_elegido'):
            val = getattr(d, campo, '')
            if val:
                item = _texto(val) if destino == 'caja' else _sin_importes(val)
                lines.extend(textwrap.wrap(' > ' + item, width=32))
        if d.aviso_celiaco:
            lines.append('*** CELIACO: REVISAR ***')

    if p.tipo_entrega == 'para_llevar':
        extra = getattr(p, 'para_llevar', None)
        if extra and extra.observaciones:
            lines.extend(textwrap.wrap('OBS: ' + _texto(extra.observaciones), width=32))
    lines.append('-' * (48 if destino == 'caja' else 32))
    if destino == 'caja':
        lines.extend(_alinear_importe('TOTAL', _importe_ticket(p.total)))
        lines.extend(['', 'GRACIAS POR ELEGIRNOS', 'NO VALIDO COMO FACTURA'])
    return _raw(lines, compacta=(destino == 'caja'))


def _cuenta_bytes(job):
    c = job.comprobante
    lines = ['CUENTA CORRIENTE - NO FISCAL',_texto(c.cliente_nombre),
             'COMPROBANTE #'+str(c.pk), '-'*32]
    for item in c.items or []:
        if not isinstance(item,dict): continue
        lines.extend(textwrap.wrap(_texto(item.get('nombre','Consumo')),width=32))
        lines.append('$ '+_texto(item.get('subtotal','0')))
    lines.extend(['-'*32,'TOTAL $ '+str(c.total),'SALDO $ '+str(c.saldo_posterior),
                  'NO VALIDO COMO FACTURA'])
    return _raw(lines)


def _send_network(ip, data):
    # Fallo al conectar es reintentable; una vez iniciada la escritura es incierto.
    try:
        client = socket.create_connection((ip, 9100),timeout=3)
    except OSError as exc:
        raise PrinterNotReady('Impresora de red no disponible: ' + str(exc)) from exc
    with client:
        try:
            client.settimeout(5)
            client.sendall(data)
        except Exception as exc:
            raise UncertainPrintError(str(exc)) from exc


def _send_windows(printer_name, data):
    try:
        import win32print
    except ImportError as exc:
        raise PrinterNotReady('Falta pywin32 para la impresora USB Windows.') from exc
    try:
        p = win32print.OpenPrinter(printer_name)
    except Exception as exc:
        raise PrinterNotReady('No se pudo abrir la impresora de caja: ' + str(exc)) from exc
    started = False
    try:
        win32print.StartDocPrinter(p, 1, ('SterakFood - ticket no fiscal',None,'RAW'))
        started = True
        try:
            win32print.StartPagePrinter(p)
            win32print.WritePrinter(p,data)
            win32print.EndPagePrinter(p)
            win32print.EndDocPrinter(p)
        except Exception as exc:
            raise UncertainPrintError(str(exc)) from exc
    finally:
        if started:
            try: win32print.ClosePrinter(p)
            except Exception: pass
        else: win32print.ClosePrinter(p)


class PrinterNotReady(Exception): pass
class UncertainPrintError(Exception): pass


def _descubrir_trabajos():
    """Idempotencia de trabajos, sin marcar ventas como impresas de antemano."""
    pids = (Pedido.objects.filter(impreso_caja=False)
            .filter(tipo_pago='ticket_salon_temporal')
            .order_by('pk')[:MAX_BATCH])
    for p in pids:
        ImpresionLocal6D.objects.get_or_create(tipo='pedido', referencia_id=p.pk,destino='caja')
    llevados = (Pedido.objects.filter(impreso_caja=False,tipo_entrega='para_llevar')
                .exclude(estado__in=Pedido.ESTADOS_SIN_COCINA)
                .exclude(estado='pendiente', tipo_pago='mercadopago').order_by('pk')[:MAX_BATCH])
    for p in llevados:
        # R17.5B: never create a whole-order legacy job for an atomically routed order.
        jobs = ImpresionLocal6D.objects.filter(tipo='pedido', referencia_id=p.pk)
        routed = jobs.exclude(comanda_b64='')
        if routed.exists():
            if not jobs.exclude(estado='enviado').exists():
                _finalizar_referencia(routed.first())
            continue
        ImpresionLocal6D.objects.get_or_create(tipo='pedido', referencia_id=p.pk,destino='cocina')
    ccs = ImpresionComprobanteCuenta.objects.filter(impreso=False).order_by('pk')[:MAX_BATCH]
    for cc in ccs:
        ImpresionLocal6D.objects.get_or_create(tipo='cuenta',referencia_id=cc.pk,destino='caja')


def _finalizar_referencia(reg):
    if reg.estado != 'enviado': return
    if ImpresionLocal6D.objects.filter(tipo=reg.tipo,referencia_id=reg.referencia_id).exclude(estado='enviado').exists():
        return
    if reg.tipo == 'pedido':
        Pedido.objects.filter(pk=reg.referencia_id).update(impreso_caja=True)
    else:
        ImpresionComprobanteCuenta.objects.filter(pk=reg.referencia_id).update(impreso=True,fecha_impreso=timezone.now())


def _enviar_principal(config, destino, datos):
    modo = getattr(config, destino + '_modo', 'windows' if destino == 'caja' else 'tcp')
    if modo == 'off':
        raise PrinterNotReady('Impresora de ' + destino + ' deshabilitada; trabajo pendiente.')
    if modo == 'windows':
        nombre = config.caja_windows if destino == 'caja' else getattr(config,destino+'_windows','')
        if not nombre:
            raise PrinterNotReady('Sin cola Windows configurada para '+destino)
        _send_windows(nombre, datos)
    elif modo == 'tcp':
        ip = config.caja_ip if destino == 'caja' else getattr(config,'ip_'+destino,'')
        if not ip:
            raise PrinterNotReady('Sin IP de impresora configurada para '+destino)
        _send_network(ip, datos)
    else:
        raise PrinterNotReady('Método de impresión no reconocido para '+destino)


def procesar_una(reg, config):
    # La asignación 'enviando' es duradera ANTES de cualquier efecto físico.
    with transaction.atomic():
        actualizado = ImpresionLocal6D.objects.filter(pk=reg.pk,estado='pendiente').update(estado='enviando',intentos=reg.intentos+1)
        if not actualizado: return
    try:
        if reg.tipo=='pedido':
            pedido = Pedido.objects.prefetch_related('items__producto').filter(pk=reg.referencia_id).first()
            if pedido is None:
                raise PrinterNotReady('Pedido no encontrado: requiere revisión manual.')
            if reg.comanda_b64:
                from .ruteo_r175b import bytes_congelados
                if pedido.tipo_entrega != 'para_llevar' or pedido.estado == 'cancelado':
                    raise ValueError('Pedido cancelado o no válido; revisar comanda manualmente.')
                datos = bytes_congelados(reg)
            else:
                datos = _pedido_bytes(pedido,reg.destino)
        elif reg.tipo=='cuenta':
            registro = ImpresionComprobanteCuenta.objects.select_related('comprobante').filter(pk=reg.referencia_id).first()
            if registro is None:
                raise PrinterNotReady('Comprobante no encontrado: requiere revisión manual.')
            datos = _cuenta_bytes(registro)
        else: raise ValueError('Tipo de trabajo no permitido.')
        # STERAKFOOD_6F3_RUTEO: cada sector puede usar cola Windows o IP directa.
        destino = reg.destino
        if destino.startswith('extra:'):
            from .ruteo_r175b import enviar_adicional
            enviar_adicional(destino, datos)
        else:
            _enviar_principal(config, destino, datos)
    except PrinterNotReady as exc:
        # No se imprimió nada: el trabajo queda pendiente para reintentar.
        ImpresionLocal6D.objects.filter(pk=reg.pk).update(estado='pendiente',ultimo_error=str(exc)[:400])
        return
    except (OSError,UncertainPrintError,ValueError) as exc:
        # Podría haber llegado parte o todo el ticket: nunca reintentar solo.
        ImpresionLocal6D.objects.filter(pk=reg.pk).update(estado='incierto',ultimo_error=str(exc)[:400])
        return
    ImpresionLocal6D.objects.filter(pk=reg.pk).update(estado='enviado',ultimo_error='')
    reg.estado = 'enviado'
    _finalizar_referencia(reg)


def iteracion():
    ajuste = AjustesDesktop6D.objects.filter(pk=1).first()
    if not ajuste or not ajuste.impresion_activa: return
    config = ConfiguracionImpresorasPOS.objects.filter(pk=1).first()
    if not config: return
    _descubrir_trabajos()
    # Si se reinició el proceso mientras 'enviando', la impresión es incierta.
    ImpresionLocal6D.objects.filter(estado='enviando').update(
        estado='incierto', ultimo_error='El agente se cerró durante el envío. Verificar ticket antes de repetir.')
    for reg in ImpresionLocal6D.objects.filter(estado='pendiente').order_by('pk')[:MAX_BATCH]:
        procesar_una(reg,config)
