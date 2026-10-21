"""Sincronizacion de pedidos QR: solo lectura desde Render; no cobros ni impresiones."""
import hmac
import os
from datetime import timedelta
from django.conf import settings
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from .models import Pedido, PedidoQRRemoto, EstadoSyncQR


def _no_cache(response):
    response['Cache-Control'] = 'no-store, max-age=0'
    return response


def _orden_como_json(p):
    items = []
    for d in p.items.all():
        producto = d.producto
        opciones = [getattr(d, campo) for campo in (
            'variante_elegida', 'guarnicion_elegida', 'punto_coccion_elegido',
            'relleno_elegido', 'salsa_elegida', 'adicional_elegido', 'hielo_elegido'
        )]
        items.append({
            'nombre': producto.nombre if producto else 'Producto eliminado',
            'cantidad': d.cantidad, 'precio': str(d.precio_unitario),
            'opciones': [str(v) for v in opciones if v],
        })
    return {
        'id': p.pk, 'estado': p.estado, 'cliente': p.nombre_cliente or '',
        'telefono': p.telefono_cliente or '', 'tipo_pago': p.tipo_pago,
        'entrega': p.tipo_entrega, 'mesa': p.numero_mesa or '',
        'mostrador': p.punto_venta.nombre if p.punto_venta else '',
        'total': str(p.total), 'fecha': p.fecha_creacion.isoformat(),
        'productos': items,
    }


@never_cache
def exportar_pedidos_qr(request):
    """API Render: token largo en header, HTTPS, paginacion por ID.

    Solo lee pedidos de la web dentro de los ultimos 30 dias. NO es un endpoint
    para cambiar estado, imprimir, ni registrar caja. El token nunca va en URL.
    """
    if request.method != 'GET':
        return JsonResponse({'error': 'Metodo no permitido'}, status=405)
    if getattr(settings, 'SM_LOCAL_MODE', False):
        raise Http404
    esperado = os.environ.get('SM_SYNC_TOKEN', '')
    recibido = request.headers.get('X-SM-SYNC-TOKEN', '')
    if len(esperado) < 32 or not hmac.compare_digest(esperado, recibido):
        return _no_cache(JsonResponse({'error': 'No autorizado'}, status=403))
    try:
        after = int(request.GET.get('after', '0'))
        if not 0 <= after <= 2**63 - 1:
            raise ValueError
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Cursor invalido'}, status=400)
    limite = timezone.now() - timedelta(days=30)
    base = (Pedido.objects.filter(fecha_creacion__gte=limite, pk__gt=after)
            .exclude(tipo_pago='ticket_salon_temporal')
            .exclude(nombre_cliente__istartswith='POS SALON')
            .select_related('punto_venta').prefetch_related('items__producto')
            .order_by('pk'))
    pedidos = list(base[:201])
    hay_mas = len(pedidos) > 200
    seleccion = pedidos[:200]
    return _no_cache(JsonResponse({
        'status': 'ok', 'pedidos': [_orden_como_json(p) for p in seleccion],
        'next_after': seleccion[-1].pk if seleccion else after,
        'has_more': hay_mas, 'ventana_dias': 30,
    }))


@never_cache
def pedidos_qr_local(request):
    """Vista JSON de solo lectura para el panel local autenticado."""
    if not getattr(settings, 'SM_LOCAL_MODE', False):
        raise Http404
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'error': 'Ingresá al panel'}, status=403)
    ultimos = PedidoQRRemoto.objects.all()[:100]
    estado = EstadoSyncQR.objects.filter(pk=1).first()
    return _no_cache(JsonResponse({
        'status': 'ok',
        'ultima_conexion': estado.ultima_conexion.isoformat() if estado and estado.ultima_conexion else None,
        'ultimo_error': estado.ultimo_error if estado else '',
        'total_guardados': PedidoQRRemoto.objects.count(),
        'pedidos': [{
            'id': p.origen_id, 'estado': p.estado, 'cliente': p.cliente,
            'telefono': p.telefono, 'tipo_pago': p.tipo_pago,
            'entrega': p.entrega, 'mesa': p.mesa, 'mostrador': p.mostrador,
            'total': str(p.total), 'fecha': p.fecha_remota.isoformat(),
            'productos': p.productos,
        } for p in ultimos],
        'modo': 'solo_lectura', 'ventana_dias': 30,
    }))
