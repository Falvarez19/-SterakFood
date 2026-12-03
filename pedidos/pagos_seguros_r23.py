"""R23: signed Mercado Pago notifications and server-side cart validation."""
import hashlib
import hmac
import json
import os
import re
from decimal import Decimal, InvalidOperation

import requests
from django.db import transaction
from django.http import JsonResponse

from .models import Pedido, Producto
from .para_llevar import _validar_opciones, OPCIONES

MAX_TOTAL = Decimal('99999999.99')


def validar_linea(producto, datos, puesto_slug=None):
    if not producto.disponible or producto.categoria.nombre == 'Salon':
        raise ValueError('El producto ya no está disponible.')
    if puesto_slug and not producto.puntos_venta.filter(slug=puesto_slug, abierto=True).exists():
        raise ValueError('El producto no pertenece al mostrador abierto.')
    cantidad = datos.get('cantidad', 1)
    if type(cantidad) is not int or not 1 <= cantidad <= 99:
        raise ValueError('Cantidad inválida.')
    opciones = {}
    for clave, _, _ in OPCIONES:
        valor = datos.get(clave, '')
        if not isinstance(valor, str) or len(valor) > 100:
            raise ValueError('Opción inválida.')
        opciones[clave] = (valor.split(' + ') if valor else []) if clave == 'adicional' else valor
    campos, precio = _validar_opciones(producto, opciones)
    if precio != precio.quantize(Decimal('.01')):
        raise ValueError('Precio inválido.')
    return cantidad, campos, precio


def _firma_valida(request, secret, payment_id):
    # Manifest specified by Mercado Pago Checkout Pro. The query ID is
    # authoritative for the signature and must match the JSON body ID.
    query = request.GET.getlist('data.id')
    rid = request.headers.get('x-request-id', '')
    signature = request.headers.get('x-signature', '')
    if query != [payment_id] or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', rid) or len(signature) > 512:
        return False
    parts = {}
    for chunk in signature.split(','):
        key, sep, value = chunk.strip().partition('=')
        if not sep or key in parts:
            return False
        parts[key] = value
    ts, digest = parts.get('ts', ''), parts.get('v1', '')
    if not re.fullmatch(r'[0-9]{10,13}', ts) or not re.fullmatch(r'[a-fA-F0-9]{64}', digest):
        return False
    manifest = f'id:{payment_id};request-id:{rid};ts:{ts};'
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    # Payment confirmation is idempotent; delayed provider retries remain
    # valid. Never authorize a state change from the signed body alone.
    return hmac.compare_digest(expected, digest.lower())


def webhook(request):
    if request.method != 'POST':
        return JsonResponse({'error':'Método no permitido'}, status=405)
    secret = os.environ.get('MP_WEBHOOK_SECRET', '').strip()
    token = os.environ.get('MP_ACCESS_TOKEN', '').strip()
    collector = os.environ.get('MP_COLLECTOR_ID', '').strip()
    if not secret or not token or not re.fullmatch(r'[0-9]{1,30}', collector):
        return JsonResponse({'error':'Integración de pago no configurada'}, status=503)
    if len(request.body) > 16384:
        return JsonResponse({'error':'Solicitud inválida'}, status=400)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or not isinstance(data.get('data'), dict):
            raise ValueError
        payment_id = str(data['data'].get('id', ''))
        if not re.fullmatch(r'[0-9]{1,30}', payment_id):
            raise ValueError
    except (ValueError, TypeError, UnicodeError):
        return JsonResponse({'error':'Solicitud inválida'}, status=400)
    if not _firma_valida(request, secret, payment_id):
        return JsonResponse({'error':'Firma inválida'}, status=403)
    if data.get('type') != 'payment' and not str(data.get('action','')).startswith('payment.'):
        return JsonResponse({'status':'ok'})
    try:
        with requests.get('https://api.mercadopago.com/v1/payments/' + payment_id,
                          headers={'Authorization':'Bearer ' + token},
                          timeout=(4,10), allow_redirects=False) as resp:
            if resp.status_code != 200:
                return JsonResponse({'error':'Proveedor no disponible'}, status=503)
            if len(resp.content) > 262144:
                raise ValueError
            pago = resp.json()
        if not isinstance(pago, dict) or str(pago.get('id')) != payment_id:
            raise ValueError
        if pago.get('status') != 'approved':
            return JsonResponse({'status':'ok'})
        ref = str(pago.get('external_reference',''))
        amount = Decimal(str(pago.get('transaction_amount')))
        if (not re.fullmatch(r'[0-9]{1,18}', ref) or not amount.is_finite()
                or amount <= 0 or pago.get('currency_id') != 'ARS'
                or str(pago.get('collector_id')) != collector
                or pago.get('live_mode') is not True):
            raise ValueError
    except (requests.RequestException, OSError, ValueError, TypeError, InvalidOperation):
        return JsonResponse({'error':'No se pudo validar el pago con el proveedor'}, status=503)
    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().filter(pk=int(ref)).first()
        if (not pedido or pedido.tipo_pago != 'mercadopago' or pedido.archivado_ventas
                or (pedido.nombre_cliente or '').upper().startswith('POS SALON')
                or pedido.total != amount or hasattr(pedido, 'para_llevar')):
            return JsonResponse({'error':'Pago no conciliado con el pedido'}, status=409)
        if pedido.mercado_pago_id == payment_id:
            return JsonResponse({'status':'ok'})
        if (pedido.estado != 'pendiente' or pedido.mercado_pago_id or
                Pedido.objects.filter(mercado_pago_id=payment_id).exclude(pk=pedido.pk).exists()):
            return JsonResponse({'error':'Pago ya utilizado o estado incompatible'}, status=409)
        pedido.estado = 'preparacion'
        pedido.mercado_pago_id = payment_id
        pedido.save(update_fields=['estado','mercado_pago_id'])
    return JsonResponse({'status':'ok'})
