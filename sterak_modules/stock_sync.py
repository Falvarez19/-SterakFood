"""Sincronización por el vínculo Desktop existente, con acuses y secuencia canónica."""
import json

import requests
from django.conf import settings
from django.db import connection, IntegrityError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_GET

from desktop6c.api import _authenticate, _denied
from desktop6e.cobros_6f12f import _identidad_registrada, RechazoCobro
from desktop6e.sender import _datos_vinculo, ReceptorNoListo
from desktop6e.models import Desktop6eDevice
from sterak_entitlements_client import canonical_json
from .authorization import allowed, cached, config, apply_desktop_snapshot
from .models import StockEvent, StockState, ModuleAuthorization
from .stock import record, merge, validate_wire, wire, SUPPLIER_OPERATIONS

MAX_BODY = 1024 * 1024


def identity(request):
    token = _authenticate(request)
    if not token:
        return None, _denied()
    try:
        return _identidad_registrada(request, token), None
    except RechazoCobro as error:
        return None, JsonResponse({'error': str(error)}, status=error.status)


@never_cache
@require_GET
def authorization_api(request):
    pair, error = identity(request)
    if error:
        return error
    snapshot = cached()
    project, public, _, _ = config()
    return JsonResponse({'installation': str(pair[0]), 'project': project, 'public_key': public,
                         'document': snapshot.document if snapshot else {}})


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def stock_api(request):
    pair, error = identity(request)
    if error:
        return error
    if connection.vendor != 'postgresql':
        return JsonResponse({'error': 'El receptor de Stock requiere PostgreSQL persistente.'}, status=503)
    if not allowed('stock.read'):
        return JsonResponse({'error': 'Stock deshabilitado.'}, status=403)
    if request.method == 'GET':
        try:
            after = int(request.GET.get('after', '0'))
            if after < 0:
                raise ValueError
        except ValueError:
            return JsonResponse({'error': 'Cursor inválido.'}, status=400)
        results = []
        size = 0
        for event in StockEvent.objects.filter(sequence__gt=after).order_by('sequence')[:51]:
            data = wire(event)
            size += len(canonical_json(data))
            if len(results) >= 50 or size > 2 * MAX_BODY:
                return JsonResponse({'installation': str(pair[0]), 'events': results, 'more': True})
            results.append(data)
        return JsonResponse({'installation': str(pair[0]), 'events': results, 'more': False})
    if not allowed('stock.write'):
        return JsonResponse({'error': 'No autorizado para modificar inventario.'}, status=403)
    try:
        if int(request.META.get('CONTENT_LENGTH') or '0') > MAX_BODY or len(request.body) > MAX_BODY:
            return JsonResponse({'error': 'Evento demasiado grande.'}, status=413)
        data = json.loads(request.body)
        uid, date = validate_wire(data)
        if data['sequence'] is not None:
            raise ValueError('El servidor asigna la secuencia.')
        if data['kind'] in SUPPLIER_OPERATIONS and not (allowed('stock.suppliers') or allowed('suppliers.use')):
            return JsonResponse({'error': 'Proveedores deshabilitados.'}, status=403)
        if data['kind'] == 'link':
            from pedidos.models import Producto
            if not Producto.objects.filter(pk=data['payload']['product_id']).exists():
                raise ValueError('No existe ese producto del catálogo.')
        result = record(data['kind'], data['payload'], f'Caja {pair[1]} · {data["actor"]}'[:150], uid=uid, occurred_at=date)
    except IntegrityError:
        return JsonResponse({'error': 'Conflicto de inventario. Revisá la operación.'}, status=409)
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return JsonResponse({'error': str(exc)[:180]}, status=409)
    return JsonResponse({'event': wire(result)}, status=200)


def _request(method, server, path, headers, body=None):
    with requests.request(method, server + path, headers=headers, json=body,
                          timeout=(4, 15), allow_redirects=False, stream=True) as response:
        raw = bytearray()
        for chunk in response.iter_content(16384):
            raw.extend(chunk)
            if len(raw) > 3 * MAX_BODY:
                raise ValueError('Respuesta de Stock demasiado grande.')
        try:
            data = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeError):
            if response.status_code == 200:
                raise
            data = {}
        return response.status_code, data


def sync_desktop():
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return
    try:
        link, server, token = _datos_vinculo()
    except (ReceptorNoListo, ValueError, OSError):
        StockState.objects.filter(pk=1).update(error='Servidor de Stock no disponible. Los movimientos locales se conservan.')
        return
    device = Desktop6eDevice.objects.first()
    if not device:
        return
    headers = {'Authorization': 'Bearer ' + token, 'X-Sterak-Device': str(device.uid),
               'X-Sterak-Installation': str(link.web_instance_id), 'Accept': 'application/json'}
    try:
        status, data = _request('GET', server, '/desktop/api/v1/stock/authorization/', headers)
        if status in (401, 403):
            ModuleAuthorization.objects.filter(pk=1).update(document={}, online=False)
            return
        if status != 200:
            raise ValueError('Autorizaciones pendientes.')
        apply_desktop_snapshot(data, link)
        if not allowed('stock.read'):
            return
        path = '/desktop/api/v1/stock/events/'

        def pull():
            for _ in range(10):
                cursor = StockState.objects.get(pk=1).cursor
                status, result = _request('GET', server, path + f'?after={cursor}', headers)
                if status != 200 or result.get('installation') != str(link.web_instance_id):
                    raise ValueError('Inventario remoto no disponible.')
                merge(result['events'])
                if not result['more']:
                    return True
            return False

        if not pull() or not allowed('stock.write'):
            return
        for event in StockEvent.objects.filter(status='pending').order_by('pk')[:50]:
            if not StockEvent.objects.filter(pk=event.pk, status='pending').exists():
                continue
            status, result = _request('POST', server, path, headers, wire(event))
            if status == 200:
                # El acuse puede saltar secuencias si vendió otra caja: siempre leer el stream.
                if not pull():
                    return
            elif status == 409:
                merge([], {event.uid: result.get('error', 'Conflicto de inventario.')})
            else:
                raise ValueError('Operación de inventario pendiente.')
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        StockState.objects.filter(pk=1).update(error=str(error)[:250])
