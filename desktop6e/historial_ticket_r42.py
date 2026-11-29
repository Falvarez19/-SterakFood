"""SterakFood 6F12F R4.2: detalle de tickets de ventas centrales, solo lectura.

Importes y cantidades del DetallePedido guardado; nunca calcula el precio
actual de Producto. Los nombres legados no tienen snapshot inmutable, por lo
que un producto renombrado puede aparecer con su nombre actual.
"""
from __future__ import annotations

import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from desktop6c.api import _authenticate, _denied
from desktop6c.models import DesktopLink
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.cobros_6f12f import _identidad, RechazoCobro
from desktop6e.historial_ventas_6f12f import _ventas_neon
from desktop6e.models import Desktop6eDevice
from pedidos.models import Pedido

_LOG = logging.getLogger(__name__)
_SCHEMA = 1
_MAX_BYTES = 90000


def _res(data, status=200):
    response = JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _ticket_neon(pedido_id):
    """Solo tickets visibles en las últimas 60 ventas de R4, no archivados."""
    if type(pedido_id) is not int or pedido_id < 1:
        return None
    visibles = {v['id']: v for v in _ventas_neon()['ventas']}
    venta = visibles.get(pedido_id)
    if not venta:
        return None
    pedido = Pedido.objects.prefetch_related('items__producto').filter(pk=pedido_id).first()
    if pedido is None:
        return None
    items = []
    for item in pedido.items.all():
        extras = []
        for campo in ('variante_elegida', 'guarnicion_elegida', 'punto_coccion_elegido',
                      'relleno_elegido', 'salsa_elegida', 'adicional_elegido', 'hielo_elegido'):
            value = getattr(item, campo, None)
            if value:
                extras.append(str(value)[:100])
        if item.aviso_celiaco:
            extras.append('Aviso celíaco')
        items.append({
            'cantidad': item.cantidad,
            'producto': str(item.producto.nombre)[:200] if item.producto_id else 'Producto eliminado',
            'precio_unitario': str(item.precio_unitario),
            'subtotal': str(Decimal(item.cantidad) * item.precio_unitario),
            'opciones': extras,
        })
    return {
        'status': 'ok', 'schema': _SCHEMA, 'origen': 'neon',
        'ticket': {
            **venta,
            'estado': 'A cuenta' if venta['es_deuda'] else 'Cobrado',
            'items': items,
            'detalle_disponible': bool(items),
            'nota_nombre': ('Los nombres de productos antiguos pueden reflejar cambios posteriores del catálogo.'
                            if items else ''),
        },
    }


def _validar_remoto(data, esperado):
    if (not isinstance(data, dict) or data.get('status') != 'ok' or
            data.get('schema') != _SCHEMA or data.get('origen') != 'neon'):
        raise ValueError('Respuesta de ticket incompatible')
    t = data.get('ticket')
    if (not isinstance(t, dict) or type(t.get('id')) is not int or t['id'] != esperado or
            not isinstance(t.get('fecha'), str) or not isinstance(t.get('mesa'), str) or
            not isinstance(t.get('total'), str) or not isinstance(t.get('items'), list) or
            len(t['items']) > 200 or not isinstance(t.get('estado'), str)):
        raise ValueError('Ticket central inválido')
    for item in t['items']:
        if (not isinstance(item, dict) or type(item.get('cantidad')) is not int or
                item['cantidad'] < 1 or not isinstance(item.get('producto'), str) or
                not isinstance(item.get('precio_unitario'), str) or
                not isinstance(item.get('subtotal'), str) or
                not isinstance(item.get('opciones'), list)):
            raise ValueError('Renglones de ticket inválidos')
    return data


def _ticket_remoto(pedido_id):
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not device:
        raise ValueError('Este Desktop no está vinculado a Neon')
    url = (clean_server_url(link.server_url) +
           f'/desktop/api/v1/historial-ticket-6f12f/{pedido_id}/')
    headers = {
        'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
        'X-Sterak-Device': str(device.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
        'Accept': 'application/json',
    }
    with requests.get(url, headers=headers, timeout=(4, 14), allow_redirects=False) as r:
        if r.status_code == 404:
            raise ValueError('Ticket no disponible o fuera del historial visible')
        if r.status_code != 200:
            raise ValueError('Neon no devolvió el ticket (HTTP %s)' % r.status_code)
        if len(r.content) > _MAX_BYTES:
            raise ValueError('Respuesta de ticket demasiado grande')
        return _validar_remoto(r.json(), pedido_id)


@never_cache
@require_GET
def historial_ticket_salon(request, pedido_id):
    """Punto de entrada desde ventana de Salón, tanto web como Desktop."""
    if not request.session.get('dashboard_auth'):
        return _res({'status': 'error', 'mensaje': 'Acceso de Salón requerido'}, 403)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        try:
            return _res(_ticket_remoto(pedido_id))
        except (ValueError, requests.RequestException, OSError) as exc:
            _LOG.warning('Ticket central inaccesible: %s', exc.__class__.__name__)
            return _res({'status': 'offline', 'mensaje': str(exc) if isinstance(exc, ValueError)
                         else 'No se pudo consultar Neon.'}, 503)
    if connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'Se requiere PostgreSQL'}, 503)
    data = _ticket_neon(pedido_id)
    if data is None:
        return _res({'status': 'error', 'mensaje': 'Ticket no disponible en historial visible'}, 404)
    return _res(data)


@never_cache
@require_GET
def historial_ticket_desktop_api(request, pedido_id):
    """Lectura remota para una PC validada y activada; jamás modifica ventas."""
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _res({'status': 'error', 'mensaje': 'Solo servidor central'}, 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _identidad(request, token)
    except RechazoCobro as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, exc.status)
    if connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'Se requiere PostgreSQL'}, 503)
    data = _ticket_neon(pedido_id)
    if data is None:
        return _res({'status': 'error', 'mensaje': 'Ticket no disponible en historial visible'}, 404)
    return _res(data)
