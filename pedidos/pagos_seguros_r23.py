"""R23: signed Mercado Pago notifications and server-side cart validation."""
import hashlib
import hmac
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from decimal import Decimal, InvalidOperation

import mercadopago
import requests
from mercadopago.config import RequestOptions
from django.db import transaction
from django.core import signing
from django.core.cache import cache
from django.http import JsonResponse
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.utils import timezone as reloj

from .models import CheckoutPedido, Pedido
from .para_llevar import _validar_opciones, OPCIONES

MAX_TOTAL = Decimal('99999999.99')


def validar_linea(producto, datos, puesto_slug=None):
    if not producto.disponible or producto.categoria.nombre == 'Salon':
        raise ValueError('El producto ya no está disponible.')
    if puesto_slug and not any(punto.slug == puesto_slug and punto.abierto for punto in producto.puntos_venta.all()):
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


def _consultar_mp(ruta, token, *, escritura=False, **kwargs):
    enviar = requests.put if escritura else requests.get
    with enviar('https://api.mercadopago.com' + ruta, headers={'Authorization': 'Bearer ' + token},
                      timeout=(4, 10), allow_redirects=False, **kwargs) as respuesta:
        respuesta.raise_for_status()
        if respuesta.status_code != 200 or len(respuesta.content) > 262144:
            raise ValueError('Respuesta de Mercado Pago inválida')
        datos = respuesta.json()
        if not isinstance(datos, dict):
            raise ValueError('Respuesta de Mercado Pago inválida')
        return datos


def _importe_identificado(pago, payment_id, collector):
    importe = Decimal(str(pago.get('transaction_amount')))
    if (str(pago.get('id')) != payment_id or not importe.is_finite() or importe <= 0
            or pago.get('currency_id') != 'ARS' or str(pago.get('collector_id')) != collector
            or pago.get('live_mode') is not True):
        raise ValueError('Pago no conciliable')
    return importe


def _importe_aprobado(pago, payment_id, collector):
    if (pago.get('status') != 'approved'
            or Decimal(str(pago.get('transaction_amount_refunded', 0))) != 0):
        raise ValueError('Pago sin confirmar')
    return _importe_identificado(pago, payment_id, collector)


def webhook(request):
    if request.method != 'POST':
        return JsonResponse({'error':'Método no permitido'}, status=405)
    # R25G6B_MP: same resolver as checkout; keep R23 verification intact.
    from entregas_r25.mp_credenciales import credenciales
    cred = credenciales()
    if cred is None:
        return JsonResponse({'error':'Integración de pago no configurada'}, status=503)
    secret, token, collector = cred.webhook, cred.access, cred.collector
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
        pago = _consultar_mp('/v1/payments/' + payment_id, token)
        if str(pago.get('id')) != payment_id:
            raise ValueError
        estado_mp = pago.get('status')
        if estado_mp not in ('approved', 'rejected', 'cancelled'):
            return JsonResponse({'status': 'ok'})
        ref = str(pago.get('external_reference', ''))
        if not re.fullmatch(r'[0-9]{1,18}', ref):
            raise ValueError
        if estado_mp != 'approved':
            monto = _importe_identificado(pago, payment_id, collector)
            _registrar_pago_rechazado(int(ref), monto)
            return JsonResponse({'status': 'ok'})
        amount = _importe_aprobado(pago, payment_id, collector)
    except (requests.RequestException, OSError, ValueError, TypeError, InvalidOperation):
        return JsonResponse({'error':'No se pudo validar el pago con el proveedor'}, status=503)
    datos, estado = _acreditar_pedido(int(ref), payment_id, amount)
    return JsonResponse(datos, status=estado)


def referencia_checkout(pedido):
    original = f'{pedido.pk}:{pedido.fecha_creacion.astimezone(timezone.utc).isoformat()}'
    return 'sm-' + signing.Signer(salt='pedidos.checkout.mercadopago.api').signature(original)


def referencia_mp(pedido, cred):
    return referencia_checkout(pedido) if cred.por_api else str(pedido.pk)


def preparar_checkout_mp(request, checkout):
    from entregas_r25.mp_credenciales import credenciales_checkout

    cred = credenciales_checkout()
    if not cred:
        return checkout
    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().get(pk=checkout.pedido_id)
        meta = CheckoutPedido.objects.get(pk=checkout.pk)
        if pedido.estado != 'pendiente' or re.fullmatch(r'[A-Za-z0-9_-]{1,100}', meta.preferencia_mp):
            return meta
        ahora = reloj.now()
        if meta.reserva_preferencia_mp and meta.reserva_preferencia_mp > ahora:
            return meta
        recuperar = meta.preferencia_mp == '!'
        meta.reserva_preferencia_mp = ahora + timedelta(seconds=45)
        meta.preferencia_mp = '!'
        meta.save(update_fields=['preferencia_mp', 'reserva_preferencia_mp'])

    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().get(pk=checkout.pedido_id)
        meta = CheckoutPedido.objects.get(pk=checkout.pk)
        if pedido.estado != 'pendiente':
            return meta
        referencia = referencia_mp(pedido, cred)
        try:
            mp_id = None
            if recuperar:
                datos = _consultar_mp('/checkout/preferences/search', cred.access,
                                      params={'external_reference': referencia})
                elementos = datos.get('elements')
                if not isinstance(elementos, list) or datos.get('total') != len(elementos) or len(elementos) > 1:
                    raise ValueError
                if elementos:
                    preferencia, = elementos
                    if str(preferencia.get('collector_id')) != cred.collector:
                        raise ValueError
                    mp_id = preferencia.get('id')
            if not mp_id:
                host = request.get_host()
                retorno = f'https://{host}' + reverse('pedidos:pago_exitoso', args=[pedido.pk])
                preferencia = {
                    'items': [{'title': f'Pedido #{pedido.numero_mostrador or pedido.pk}',
                               'quantity': 1, 'unit_price': float(pedido.total), 'currency_id': 'ARS'}],
                    'back_urls': dict.fromkeys(('success', 'pending', 'failure'), retorno),
                    'auto_return': 'approved',
                    'external_reference': referencia,
                }
                if not cred.por_api:
                    preferencia['notification_url'] = f'https://{host}' + reverse('pedidos:webhook_mercadopago')
                opciones = RequestOptions(access_token=cred.access, connection_timeout=8.0, max_retries=0)
                respuesta = mercadopago.SDK(cred.access).preference().create(preferencia, request_options=opciones)
                mp_id = respuesta.get('response', {}).get('id')
            if not isinstance(mp_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', mp_id):
                raise ValueError
            meta.preferencia_mp = mp_id
        except (requests.RequestException, OSError, ValueError, TypeError, AttributeError):
            logging.getLogger(__name__).warning('Mercado Pago: error preparando pedido %s', pedido.pk)
            meta.preferencia_mp = '!'
        meta.reserva_preferencia_mp = None
        meta.save(update_fields=['preferencia_mp', 'reserva_preferencia_mp'])
        return meta


def _buscar_pagos(pedido, cred, referencia):
    inicio = pedido.fecha_creacion.astimezone(timezone.utc) - timedelta(minutes=5)
    busqueda = _consultar_mp('/v1/payments/search', cred.access, params={
        'external_reference': referencia,
        'collector.id': cred.collector,
        'sort': 'date_created',
        'criteria': 'desc',
        'range': 'date_created',
        'begin_date': inicio.isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
        'end_date': 'NOW',
    })
    pagos = busqueda.get('results')
    paginacion = busqueda.get('paging')
    if (not isinstance(pagos, list) or not isinstance(paginacion, dict)
            or paginacion.get('total') != len(pagos) or not all(isinstance(pago, dict) for pago in pagos)):
        raise ValueError
    return [pago for pago in pagos if pago.get('external_reference') == referencia]


def cerrar_checkout_sin_cobro(pedido, cred):
    """Cierra la preferencia del pedido y comprueba que no haya un pago en curso."""
    if not cred:
        return 'Conectá Mercado Pago para comprobar el cobro antes de cancelar.', 503
    ahora = datetime.now(timezone.utc)
    if ahora - pedido.fecha_creacion >= timedelta(days=90):
        return 'Revisá el enlace de pago de este pedido antiguo en Mercado Pago.', 409
    referencia = referencia_mp(pedido, cred)
    estados_sin_cobro = ('cancelled', 'rejected', 'refunded', 'charged_back')
    pago_en_curso = 'Mercado Pago tiene un cobro en curso o aprobado. Revisá el pago antes de cancelar.'
    try:
        if any(pago.get('status') not in estados_sin_cobro for pago in _buscar_pagos(pedido, cred, referencia)):
            return pago_en_curso, 409
        resultado = _consultar_mp('/checkout/preferences/search', cred.access,
                                  params={'external_reference': referencia})
        elementos = resultado.get('elements')
        if not isinstance(elementos, list) or resultado.get('total') != len(elementos) or len(elementos) > 1:
            raise ValueError
        if elementos:
            preferencia, = elementos
            id_preferencia = preferencia.get('id', '')
            if (str(preferencia.get('collector_id')) != cred.collector
                    or not re.fullmatch(r'[0-9]+-[a-fA-F0-9-]{36}', id_preferencia)):
                raise ValueError
            ruta = '/checkout/preferences/' + id_preferencia
            if not cred.por_api:
                detalle = _consultar_mp(ruta, cred.access)
                destino = urlsplit(detalle.get('back_urls', {}).get('success', ''))
                if (detalle.get('external_reference') != referencia
                        or destino.path != reverse('pedidos:pago_exitoso', args=[pedido.pk])):
                    raise ValueError
            vencimiento = {
                'expires': True,
                'expiration_date_from': (pedido.fecha_creacion - timedelta(days=1)).isoformat(timespec='milliseconds'),
                'expiration_date_to': (ahora - timedelta(minutes=1)).isoformat(timespec='milliseconds'),
            }
            actualizada = _consultar_mp(ruta, cred.access, escritura=True, json=vencimiento)
            fecha = parse_datetime(actualizada.get('expiration_date_to') or '')
            if actualizada.get('expires') is not True or fecha is None or fecha >= ahora:
                raise ValueError
            if any(pago.get('status') not in estados_sin_cobro for pago in _buscar_pagos(pedido, cred, referencia)):
                return pago_en_curso, 409
    except (requests.RequestException, OSError, ValueError, TypeError, AttributeError):
        return 'No se pudo cerrar el enlace en Mercado Pago. Volvé a intentar en unos segundos.', 503
    return None


def confirmar_por_api(pedido, cred):
    if pedido.tipo_pago != 'mercadopago' or pedido.archivado_ventas or hasattr(pedido, 'para_llevar'):
        return {'error': 'Este pedido no admite la consulta de pago.'}, 409
    if pedido.mercado_pago_id:
        return {'status': 'ok'}, 200
    if pedido.estado not in ('pendiente', 'pago_rechazado'):
        return {'error': 'Este pedido ya está cerrado.'}, 409
    ahora = reloj.now()
    confirmacion = CheckoutPedido.objects.filter(pedido=pedido)
    admitida = (confirmacion.filter(ultima_consulta_mp__isnull=True)
                | confirmacion.filter(ultima_consulta_mp__lte=ahora - timedelta(seconds=12)))
    if not admitida.update(ultima_consulta_mp=ahora) and (
            confirmacion.exists() or not cache.add(f'mp-confirmacion-api:{pedido.pk}', True, timeout=12)):
        return {'error': 'Esperá unos segundos antes de volver a consultar.'}, 429

    referencia = referencia_mp(pedido, cred)
    try:
        pagos = _buscar_pagos(pedido, cred, referencia)
        aprobados = [pago for pago in pagos if pago.get('status') == 'approved']
        if not aprobados:
            rechazados = ('rejected', 'cancelled')
            if pagos and all(pago.get('status') in rechazados for pago in pagos):
                payment_id = str(pagos[0].get('id', ''))
                if not re.fullmatch(r'[0-9]{1,30}', payment_id):
                    raise ValueError
                pago = _consultar_mp('/v1/payments/' + payment_id, cred.access)
                if pago.get('status') in rechazados and pago.get('external_reference') == referencia:
                    monto = _importe_identificado(pago, payment_id, cred.collector)
                    if monto != pedido.total:
                        raise ValueError('Importe incorrecto')
                    _registrar_pago_rechazado(pedido.pk, monto)
                    return {'status': 'pago_rechazado'}, 200
            return {'status': 'pendiente'}, 200
        if len(aprobados) > 1:
            return {'error': 'Hay varios pagos aprobados. Revisá el pedido en Mercado Pago.'}, 409
        payment_id = str(aprobados[0].get('id', ''))
        if not re.fullmatch(r'[0-9]{1,30}', payment_id):
            raise ValueError
        pago = _consultar_mp('/v1/payments/' + payment_id, cred.access)
        if pago.get('external_reference') != referencia or Decimal(str(pago.get('transaction_amount_refunded', 0))) != 0:
            raise ValueError
        importe = _importe_aprobado(pago, payment_id, cred.collector)
    except (requests.RequestException, OSError, ValueError, TypeError, InvalidOperation):
        return {'error': 'Mercado Pago todavía no pudo confirmar este pedido.'}, 503
    return _acreditar_pedido(pedido.pk, payment_id, importe)


def _acreditar_pedido(pedido_id, payment_id, amount):
    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().filter(pk=pedido_id).first()
        if (not pedido or pedido.tipo_pago != 'mercadopago' or pedido.archivado_ventas
                or (pedido.nombre_cliente or '').upper().startswith('POS SALON')
                or pedido.total != amount or hasattr(pedido, 'para_llevar')):
            return {'error': 'Pago no conciliado con el pedido.'}, 409
        if pedido.mercado_pago_id == payment_id:
            return {'status': 'ok'}, 200
        if (pedido.estado not in ('pendiente', 'pago_rechazado') or pedido.mercado_pago_id or
                Pedido.objects.filter(mercado_pago_id=payment_id).exclude(pk=pedido.pk).exists()):
            return {'error': 'Pago ya utilizado o estado incompatible.'}, 409
        pedido.estado = 'preparacion'
        pedido.mercado_pago_id = payment_id
        pedido.save(update_fields=['estado','mercado_pago_id'])
        from sterak_modules.stock import register_sale
        register_sale(pedido)
        from .gestion.push import registrar_aviso

        registrar_aviso('pedido', pedido.pk)
    return {'status': 'ok'}, 200



def _registrar_pago_rechazado(pedido_id, monto):
    Pedido.objects.filter(
        pk=pedido_id, tipo_pago='mercadopago', estado='pendiente',
        mercado_pago_id__isnull=True, total=monto, archivado_ventas=False,
        para_llevar__isnull=True, checkout_online__isnull=False,
    ).update(estado='pago_rechazado')
