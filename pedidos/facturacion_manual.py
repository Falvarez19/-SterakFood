"""Sesión POS en web y transporte al emisor central para Desktop."""
import json
from base64 import b64encode
from io import BytesIO

import qrcode
import requests
from django.conf import settings
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desktop6c.api import _authenticate, _denied
from desktop6e.cobros_6f12f import RechazoCobro, _identidad_registrada
from desktop6e.cobros_online_r52 import _conexion
from marca.arca_vault_5a import ConfiguracionSeguraError

from .arca_wsfe import ArcaError
from .fiscal_integral_5j import _respuesta, emitir_venta, recuperar_factura
from .fiscal_views import datos_ticket_fiscal
from .models import FacturaFiscal
from .ventas_facturables import MEDIOS, buscar, recientes


LECTURA = {'listar', 'detalle', 'comprobante'}
ESCRITURA = {'emitir', 'recuperar'}
MAX_SOLICITUD = 16000
MAX_RESPUESTA = 512 * 1024


def _error(mensaje, estado):
    return JsonResponse({'status': 'error', 'mensaje': mensaje}, status=estado)


def _fila(venta, factura):
    return {
        'clave': venta.clave, 'etiqueta': venta.etiqueta, 'origen': venta.origen,
        'fecha': timezone.localtime(venta.fecha).strftime('%d/%m/%Y %H:%M'),
        'medio': MEDIOS[venta.medio], 'total': str(venta.total),
        'factura': {**_respuesta(factura), 'entorno': factura.entorno} if factura else None,
    }


def _comprobante(factura_id):
    factura = FacturaFiscal.objects.select_related('borrador').filter(
        pk=factura_id, estado='autorizada').exclude(cae='').first()
    if factura is None:
        return _error('El comprobante todavía no está autorizado.', 404)
    return JsonResponse({'status': 'ok', 'comprobante': datos_ticket_fiscal(factura)})


def _operar(request, accion, clave):
    try:
        if accion == 'listar':
            pagina = max(1, min(int(request.GET.get('pagina', '1')), 1000))
            pendientes = request.GET.get('vista') != 'historial'
            ventas, hay_mas = recientes(pendientes, pagina)
            return JsonResponse({'status': 'ok', 'ventas': [_fila(v, f) for v, f in ventas], 'hay_mas': hay_mas})
        if accion == 'detalle':
            venta = buscar(clave)
            factura = venta.factura()
            items = factura.borrador.items if factura else venta.detalle()
            return JsonResponse({'status': 'ok', 'venta': {**_fila(venta, factura), 'items': items}})
        if accion == 'emitir':
            if len(request.body) > MAX_SOLICITUD:
                return _error('La solicitud fiscal supera el tamaño admitido.', 413)
            return emitir_venta(clave, json.loads(request.body))
        if accion == 'recuperar':
            return recuperar_factura(int(clave))
        if accion == 'comprobante':
            return _comprobante(int(clave))
    except FacturaFiscal.DoesNotExist:
        return _error('Comprobante ausente del historial.', 404)
    except (ArcaError, ConfiguracionSeguraError, ValueError, TypeError, KeyError) as exc:
        return _error(str(exc)[:300], 409)
    except DatabaseError:
        return _error('Revisá el estado de la venta antes de volver a emitir.', 503)


def _metodo_admitido(request, accion):
    return (accion in LECTURA and request.method == 'GET') or (accion in ESCRITURA and request.method == 'POST')


def llevar_a_central(request, accion, clave):
    try:
        base, _, _, headers = _conexion()
        ruta = reverse('pedidos:facturacion_manual_central', args=[accion, clave])
        if request.method == 'POST' and len(request.body) > MAX_SOLICITUD:
            return _error('La solicitud fiscal supera el tamaño admitido.', 413)
        with requests.request(request.method, base + ruta,
                              headers={**headers, 'Content-Type': 'application/json'},
                              data=request.body if request.method == 'POST' else None,
                              params=request.GET if request.method == 'GET' else None,
                              allow_redirects=False, timeout=(5, 60), stream=True) as remota:
            cuerpo = bytearray()
            for trozo in remota.iter_content(65536):
                cuerpo.extend(trozo)
                if len(cuerpo) > MAX_RESPUESTA:
                    raise ValueError('Respuesta fiscal demasiado grande.')
            datos = json.loads(cuerpo)
            if not isinstance(datos, dict):
                raise ValueError('Respuesta fiscal inválida.')
            return JsonResponse(datos, status=remota.status_code)
    except (ValueError, OSError, requests.RequestException):
        return _error('No se pudo consultar la caja central. Revisá el estado antes de emitir.', 503)


@never_cache
@require_http_methods(['GET', 'POST'])
def pos(request, accion, clave):
    if not request.session.get('dashboard_auth'):
        return _error('Iniciá sesión en el POS.', 403)
    if not _metodo_admitido(request, accion):
        return _error('Operación fiscal inválida.', 405)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        respuesta = llevar_a_central(request, accion, clave)
    else:
        respuesta = _operar(request, accion, clave)
    if accion != 'comprobante' or respuesta.status_code != 200:
        return respuesta
    datos = json.loads(respuesta.content)['comprobante']
    if str(datos['id']) != clave:
        return _error('El comprobante no coincide con el solicitado.', 409)
    qr = BytesIO()
    qrcode.make(datos['url_qr']).save(qr, format='PNG')
    return render(request, 'pedidos/factura_reimpresion.html', {
        'factura': datos, 'qr': b64encode(qr.getvalue()).decode('ascii'),
    })


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def central(request, accion, clave):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _error('El emisor fiscal está en el servidor central.', 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _identidad_registrada(request, token)
    except RechazoCobro as exc:
        return _error(str(exc), exc.status)
    if not _metodo_admitido(request, accion):
        return _error('Operación fiscal inválida.', 405)
    return _operar(request, accion, clave)
