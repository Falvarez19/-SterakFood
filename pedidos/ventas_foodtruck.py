from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from desktop6c.models import WebInstallation
from desktop6e.models import Desktop6eInbox


MEDIOS = {'efectivo': 'Efectivo', 'debito': 'Débito', 'mercadopago': 'Mercado Pago', 'nave': 'Nave'}


def _fecha(valor):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return timezone.localdate()


def _directas_desktop(dia, solicitudes):
    instalacion = WebInstallation.objects.filter(pk=1).values_list('instance_id', flat=True).first()
    if not instalacion:
        return
    dias_utc = [dia]
    if dia > date.min:
        dias_utc.append(dia - timedelta(days=1))
    if dia < date.max:
        dias_utc.append(dia + timedelta(days=1))
    cercanas = Q(received_at__date=dia, payload__fecha_cobro='') | Q(
        received_at__date=dia, payload__fecha_cobro__isnull=True)
    for fecha in dias_utc:
        cercanas |= Q(payload__fecha_cobro__startswith=fecha.isoformat())
    cobradas = Desktop6eInbox.objects.filter(
        cercanas, installation_id=instalacion, tipo='cobro.para_llevar', payload__mostrador='foodtruck')
    for evento in cobradas.iterator(chunk_size=200):
        datos = evento.payload
        codigo = datos.get('medio')
        medio = MEDIOS.get(codigo) if isinstance(codigo, str) else None
        try:
            total = Decimal(datos['total'])
            instante = parse_datetime(datos.get('fecha_cobro') or '') or evento.received_at
        except (InvalidOperation, KeyError, TypeError, ValueError):
            continue
        if not timezone.is_aware(instante) or timezone.localdate(instante) != dia:
            continue
        solicitud = datos.get('solicitud_id')
        if not isinstance(solicitud, str) or not solicitud:
            solicitud = (evento.device_id, evento.origen)
        if not medio or not total.is_finite() or total <= 0 or solicitud in solicitudes:
            continue
        solicitudes.add(solicitud)
        yield {'fecha': instante, 'medio': medio, 'total': total, 'canal': 'Desktop',
               'numero': datos.get('numero_local') or datos.get('pedido_local_id')}


def ventas_foodtruck(pedidos, fecha, local):
    dia = _fecha(fecha)
    base = pedidos.exclude(estado='cancelado').filter(total__gt=0, tipo_pago__in=MEDIOS)
    directas = Q(para_llevar__fecha_cobro__date=dia)
    # Los pedidos por la carta se consideran cobrados con un pago en línea
    # confirmado o al completar la entrega en efectivo.
    online = Q(para_llevar__isnull=True, tipo_entrega='mostrador', fecha_creacion__date=dia) & (
        Q(estado='entregado', tipo_pago='efectivo') |
        (Q(tipo_pago__in=['mercadopago', 'nave'], mercado_pago_id__isnull=False) & ~Q(mercado_pago_id='')))
    ventas = []
    solicitudes = set()
    for p in base.filter(directas if local else directas | online).select_related('para_llevar'):
        extra = getattr(p, 'para_llevar', None)
        if extra:
            solicitudes.add(str(extra.solicitud_id))
        ventas.append({
            'fecha': extra.fecha_cobro if extra else p.fecha_creacion, 'total': p.total,
            'numero': p.numero_mostrador or p.pk, 'medio': MEDIOS[p.tipo_pago],
            'canal': 'Desktop' if local else ('Caja web' if extra else 'Online'),
        })
    if not local:
        ventas.extend(_directas_desktop(dia, solicitudes))
    ventas.sort(key=lambda v: v['fecha'], reverse=True)
    return {
        'fecha_ventas': dia.isoformat(), 'cantidad_ventas': len(ventas),
        'total_ventas': sum((v['total'] for v in ventas), Decimal('0')),
        'ventas': ventas[:100],
    }
