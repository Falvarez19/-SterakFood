"""6F.12F R4: historial compartido de COBROS de salon de solo lectura.

Neon es la autoridad. La PC consulta usando su vinculo cifrado; la respuesta
no se replica en Pedido de SQLite y NO modifica mesas, caja, deuda o fiscal.
"""
from __future__ import annotations

import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.db import connection
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from desktop6c.api import _authenticate, _denied
from desktop6c.models import DesktopLink
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.cobros_6f12f import _identidad, RechazoCobro
from desktop6e.models import Desktop6eDevice
from pedidos.models import AnulacionSalon, FacturaFiscal, OperacionCobroSalon, Pedido
from pedidos.anulaciones_salon import resumen as resumen_anulaciones
from pedidos.ventas_jornada import comprobantes_autorizados

_LOG = logging.getLogger(__name__)
_MEDIOS = ('efectivo', 'debito', 'mercadopago', 'cuenta_corriente')
_LIMIT = 60


def _res(data, status=200):
    response = JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _ventas_neon(dia=None, *, todas=False, pagina_anuladas=1):
    """Genera filas desde Pedido central; nunca desde Desktop6eInbox/espejos.

    Los pedidos POS SALON se crean al cobro (incluye cobros parciales). No se
    infiere el estado de pago de los pedidos QR o delivery aún pendientes.
    """
    base = (Pedido.objects.filter(tipo_entrega='mesa',
                                  nombre_cliente__startswith='POS SALON',
                                  estado__in=('listo', 'entregado'),
                                  tipo_pago__in=_MEDIOS,
                                  archivado_ventas=False))
    hoy = timezone.localdate()
    del_dia = base.filter(fecha_creacion__date=hoy)
    caja_hoy = del_dia.exclude(tipo_pago='cuenta_corriente').aggregate(total=Sum('total'))['total'] or Decimal('0.00')
    fiado_hoy = del_dia.filter(tipo_pago='cuenta_corriente').aggregate(total=Sum('total'))['total'] or Decimal('0.00')
    periodo = None if todas else dia or hoy
    cobros = base if periodo is None else base.filter(fecha_creacion__date=periodo)
    registro = cobros.aggregate(
        cantidad=Count('pk'),
        cobrado=Sum('total', filter=~Q(tipo_pago='cuenta_corriente'), default=Decimal(0)),
        a_cuenta=Sum('total', filter=Q(tipo_pago='cuenta_corriente'), default=Decimal(0)),
    )
    facturas = comprobantes_autorizados(periodo, origen='salon')
    anuladas = resumen_anulaciones(periodo, todas=todas)
    anulaciones = AnulacionSalon.objects.all() if todas else AnulacionSalon.objects.filter(fecha__date=periodo)
    inicio = (pagina_anuladas - 1) * 20
    cuentas = list(anulaciones.values('mesa', 'mozo', 'fecha', 'total')[inicio:inicio + 21])
    detalle_anuladas = [{
        'mesa': cuenta['mesa'], 'mozo': cuenta['mozo'],
        'fecha': timezone.localtime(cuenta['fecha']).strftime('%d/%m/%Y %H:%M'),
        'total': str(cuenta['total']),
    } for cuenta in cuentas[:20]]
    estado_fiscal = FacturaFiscal.objects.filter(origen_pedido_id=OuterRef('pk')).order_by('-creado', '-pk')
    ventas = []
    listado = base.filter(fecha_creacion__date=dia) if dia is not None else base
    pedidos = list(listado.annotate(estado_fiscal=Subquery(estado_fiscal.values('estado')[:1])).order_by('-fecha_creacion', '-pk')[:_LIMIT])
    borradores = {
        op['pedido_id']: op['borrador_id']
        for op in OperacionCobroSalon.objects.filter(
            respuesta__pedido_id__in=[p.pk for p in pedidos], respuesta__borrador_id__isnull=False,
        ).values_list('respuesta', flat=True)
        if op.get('pedido_id') and op.get('borrador_id')
    }
    for pedido in pedidos:
        when = timezone.localtime(pedido.fecha_creacion)
        ventas.append({
            'id': pedido.pk,
            'fecha': when.strftime('%d/%m/%Y %H:%M'),
            'fecha_iso': when.date().isoformat(),
            'estado_fiscal': pedido.estado_fiscal or 'sin_factura',
            'borrador_id': borradores.get(pedido.pk),
            'mesa': str(pedido.numero_mesa or ''),
            'mozo': str(pedido.mozo or '')[:100],
            'medio': pedido.tipo_pago,
            'total': str(pedido.total),
            'es_deuda': pedido.tipo_pago == 'cuenta_corriente',
        })
    return {
        'status': 'ok', 'schema': 1, 'origen': 'neon',
        'fecha_hoy': hoy.isoformat(),
        'total_cobrado_hoy': str(caja_hoy),
        'total_a_cuenta_hoy': str(fiado_hoy),
        'ventas': ventas,
        'resumen_periodo': {
            'fecha': periodo.isoformat() if periodo is not None else '',
            'cantidad_cobros': registro['cantidad'], 'cobrado': str(registro['cobrado']),
            'a_cuenta': str(registro['a_cuenta']),
            'facturado': str(facturas['total']), 'cantidad_facturas': facturas['cantidad'],
            'anuladas': anuladas,
        },
        'anulaciones': detalle_anuladas,
        'pagina_anuladas': pagina_anuladas,
        'hay_mas_anuladas': len(cuentas) > 20,
        'nota': 'Solo POS Salon confirmado, no facturas ni ventas locales sin conciliar.',
    }


def _validar_remoto(data):
    if (not isinstance(data, dict) or data.get('status') != 'ok' or
            data.get('schema') != 1 or data.get('origen') != 'neon' or
            not isinstance(data.get('ventas'), list) or len(data['ventas']) > _LIMIT or
            not isinstance(data.get('total_cobrado_hoy'), str)):
        raise ValueError('Historial central incompatible')
    for venta in data['ventas']:
        if (not isinstance(venta, dict) or type(venta.get('id')) is not int or
                not isinstance(venta.get('mesa'), str) or
                not isinstance(venta.get('fecha'), str) or
                venta.get('medio') not in _MEDIOS or
                not isinstance(venta.get('total'), str)):
            raise ValueError('Detalle de historial central incompatible')
    return data


def _remoto_desktop(parametros=None):
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not device:
        raise ValueError('Este Desktop todavía no está vinculado a Neon')
    url = clean_server_url(link.server_url) + '/desktop/api/v1/historial-ventas-6f12f/'
    headers = {
        'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
        'X-Sterak-Device': str(device.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
        'Accept': 'application/json',
    }
    with requests.get(url, headers=headers, params=parametros or {}, timeout=(4, 14), allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError('Neon no devolvió el historial (HTTP %s)' % r.status_code)
        if len(r.content) > 60000:
            raise ValueError('Respuesta de historial demasiado grande')
        return _validar_remoto(r.json())


def _consulta(request):
    valor = request.GET.get('fecha', '')
    dia = timezone.localdate() if valor == 'hoy' else None
    if valor not in ('', 'hoy', 'todas'):
        dia = parse_date(valor)
        if not dia or dia.isoformat() != valor:
            raise ValueError('Fecha inválida.')
    pagina = int(request.GET.get('pagina_anuladas', '1'))
    if not 1 <= pagina <= 5000:
        raise ValueError('Página inválida.')
    return dia, valor == 'todas', pagina


@never_cache
@require_GET
def historial_salon(request):
    """Origen mismo-host: web lee Neon; Desktop hace proxy al Render vinculado."""
    if not request.session.get('dashboard_auth'):
        return _res({'status': 'error', 'mensaje': 'Acceso de Salon requerido'}, 403)
    try:
        dia, todas, pagina = _consulta(request)
    except (ValueError, TypeError, OverflowError):
        return _res({'status': 'error', 'mensaje': 'Fecha o página inválida.'}, 400)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        try:
            parametros = {'fecha': 'todas' if todas else dia.isoformat() if dia else '',
                          'pagina_anuladas': pagina}
            return _res(_remoto_desktop(parametros))
        except (ValueError, requests.RequestException, OSError) as exc:
            _LOG.warning('No se pudo consultar historial central: %s', exc.__class__.__name__)
            return _res({'status': 'offline', 'mensaje':
                         'No se pudo consultar el historial de Neon. Las ventas locales no se alteraron.'}, 503)
    if connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'Historial central requiere PostgreSQL'}, 503)
    return _res(_ventas_neon(dia, todas=todas, pagina_anuladas=pagina))


@never_cache
@require_GET
def historial_desktop_api(request):
    """Ruta remota para equipos registrados; nunca expone credenciales ni caja."""
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _res({'status': 'error', 'mensaje': 'Solo en servidor central'}, 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _identidad(request, token)
    except RechazoCobro as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, exc.status)
    if connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'Se requiere PostgreSQL persistente'}, 503)
    try:
        dia, todas, pagina = _consulta(request)
    except (ValueError, TypeError, OverflowError):
        return _res({'status': 'error', 'mensaje': 'Fecha o página inválida.'}, 400)
    return _res(_ventas_neon(dia, todas=todas, pagina_anuladas=pagina))
