import base64
import binascii
from urllib.parse import urlencode
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from ticket_80mm_r8 import ticket_foodtruck_80mm
from .models import Pedido
from .mostrador import FOODTRUCK


SAL = 'foodtruck.impresion.web'
SAL_ACUSE = 'foodtruck.impresion.acuse'
TIPO_WEB = 'truck_web'
ACUSE_PENDIENTE = 'Confirmación web pendiente'


def _pedidos(slug=None):
    puestos = Pedido.objects.filter(punto_venta__slug=slug) if slug else Pedido.objects.exclude(
        punto_venta__isnull=True).exclude(punto_venta__slug='menu')
    return (puestos
            .exclude(estado__in=Pedido.ESTADOS_SIN_COCINA)
            .exclude(estado='pendiente', tipo_pago='mercadopago')
            .select_related('para_llevar')
            .prefetch_related('items__producto'))


def _cola_habilitada():
    from desktop6d.models import AjustesDesktop6D
    from .models import ConfiguracionImpresorasPOS
    return (AjustesDesktop6D.objects.filter(pk=1, impresion_activa=True).exists()
            and ConfiguracionImpresorasPOS.objects.filter(pk=1, caja_modo='windows')
            .exclude(caja_windows='').exists())


def _encolar(tipo, referencia, contenido, acuse=''):
    from desktop6d.models import ImpresionLocal6D
    trabajo, _ = ImpresionLocal6D.objects.get_or_create(
        tipo=tipo, referencia_id=referencia, destino='caja',
        defaults={'comanda_b64': contenido, 'acuse_web': acuse},
    )
    return trabajo


def _resultado(request, mensaje, status=200, trabajo=None):
    return render(request, 'pedidos/estado_impresion_foodtruck.html', {
        'mensaje': mensaje, 'trabajo': trabajo,
    }, status=status)


def _recibido(request, trabajo):
    mensajes = {
        'pendiente': 'Ticket en la cola de Caja.',
        'enviando': 'El agente está enviando el ticket a la impresora.',
        'enviado': 'El ticket ya fue enviado a la impresora.',
        'incierto': 'Verificá el papel antes de repetir la impresión.',
    }
    return _resultado(request, mensajes[trabajo.estado], trabajo=trabajo)


@never_cache
@require_POST
def imprimir_foodtruck(request, pedido_id, slug=FOODTRUCK):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    if slug == 'menu':
        return _resultado(request, 'Usá la impresión del Salón.', 404)
    pedido = get_object_or_404(_pedidos(slug), pk=pedido_id)
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        ticket = signing.dumps(pedido.pk, salt=SAL)
        ruta = reverse('pedidos:imprimir_foodtruck_web_local')
        return redirect('http://127.0.0.1:8765' + ruta + '?' + urlencode({'ticket': ticket}))
    if not _cola_habilitada():
        return _resultado(request, 'Configurá la impresora USB de Caja y activá el agente local.', 409)
    contenido = base64.b64encode(ticket_foodtruck_80mm(pedido, local=True)).decode('ascii')
    return _recibido(request, _encolar('pedido', pedido.pk, contenido))


def _vinculo():
    from desktop6c.models import DesktopLink
    from desktop6c.security import decrypt_token
    from desktop6e.models import Desktop6eDevice

    link = DesktopLink.objects.first()
    equipo = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not equipo:
        raise ValueError('Vinculá esta notebook con Buffet antes de imprimir un pedido web.')
    servidor = link.server_url.rstrip('/')
    destino = getattr(settings, 'DESKTOP_FOODTRUCK_WEB_URL', '')
    if not servidor.startswith('https://') or destino != servidor + '/dashboard/foodtruck/':
        raise ValueError('El vínculo de la caja no coincide con la web de Buffet.')
    return servidor, {
        'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
        'X-Sterak-Device': str(equipo.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
    }


@never_cache
@require_GET
def imprimir_foodtruck_web_local(request):
    import requests

    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _resultado(request, 'Abrí Desktop en la computadora de la impresora.', 403)
    if request.META.get('REMOTE_ADDR') not in ('127.0.0.1', '::1'):
        return HttpResponse(status=403)
    ticket = request.GET.get('ticket', '')
    if not ticket or len(ticket) > 256:
        return _resultado(request, 'La solicitud de impresión no es válida.', 400)
    if not _cola_habilitada():
        return _resultado(request, 'Configurá la impresora USB de Caja y activá el agente local.', 409)
    try:
        servidor, headers = _vinculo()
        with requests.get(servidor + reverse('pedidos:contenido_ticket_foodtruck'), params={'ticket': ticket},
                          headers=headers, allow_redirects=False, timeout=(3, 8)) as respuesta:
            if respuesta.status_code != 200 or len(respuesta.content) > 65536:
                raise ValueError('La web no confirmó el ticket. Volvé a solicitarlo desde Caja Foodtruck.')
            datos = respuesta.json()
        trabajo = encolar_ticket_web(datos)
    except (ValueError, KeyError, TypeError, binascii.Error, requests.RequestException):
        return _resultado(request, 'No se pudo obtener el ticket. Revisá el vínculo y la conexión de la notebook.', 409)
    response = _recibido(request, trabajo)
    response['Referrer-Policy'] = 'no-referrer'
    return response


def _equipo_web(request):
    from desktop6c.api import _authenticate
    from desktop6c.models import DesktopRegisteredDevice, WebInstallation

    token = _authenticate(request)
    if token is None:
        return False
    try:
        instalacion = UUID(request.headers.get('X-Sterak-Installation', ''))
        equipo = UUID(request.headers.get('X-Sterak-Device', ''))
    except ValueError:
        return False
    return (WebInstallation.objects.filter(pk=1, instance_id=instalacion).exists()
            and DesktopRegisteredDevice.objects.filter(token=token, installation_id=instalacion,
                device_uid=equipo, revoked_at__isnull=True).exists())


@never_cache
@require_GET
def contenido_ticket_foodtruck(request):
    if not _equipo_web(request):
        return JsonResponse({'status': 'error'}, status=403)
    try:
        pedido_id = signing.loads(request.GET.get('ticket', ''), salt=SAL, max_age=90)
    except signing.BadSignature:
        return JsonResponse({'status': 'error'}, status=403)
    pedido = get_object_or_404(_pedidos(), pk=pedido_id)
    equipo = UUID(request.headers['X-Sterak-Device'])
    try:
        return JsonResponse(datos_ticket_web(pedido, equipo))
    except ValueError as error:
        return JsonResponse({'status': 'error', 'mensaje': str(error)}, status=409)


def datos_ticket_web(pedido, equipo):
    with transaction.atomic():
        pedido = (Pedido.objects.select_for_update().prefetch_related('items__producto')
                  .get(pk=pedido.pk))
        if pedido.estado in Pedido.ESTADOS_SIN_COCINA or (
                pedido.estado == 'pendiente' and pedido.tipo_pago == 'mercadopago'):
            raise ValueError('El pedido todavía no admite impresión.')
        meta = getattr(pedido, 'checkout_online', None)
        if meta:
            estado = meta.impresion.get('foodtruck', {})
            if estado.get('equipo') not in (None, str(equipo)):
                raise ValueError('Este ticket está asignado a otra caja.')
            if pedido.impreso_caja:
                raise ValueError('Este ticket ya fue impreso.')
            meta.impresion['foodtruck'] = {'equipo': str(equipo)}
            meta.save(update_fields=['impresion'])
    acuse = signing.Signer(salt=SAL_ACUSE).sign(f'{pedido.pk}:{equipo}')
    return {
        'pedido': pedido.pk,
        'contenido': base64.b64encode(ticket_foodtruck_80mm(pedido)).decode('ascii'),
        'acuse': acuse,
    }


def encolar_ticket_web(datos):
    pedido_id, contenido, acuse = datos['pedido'], datos['contenido'], datos['acuse']
    raw = base64.b64decode(contenido, validate=True)
    if (type(pedido_id) is not int or pedido_id <= 0 or not isinstance(acuse, str)
            or not 0 < len(acuse) <= 160 or not raw.startswith(b'\x1b@') or not raw.endswith(b'\x1dV\x00')):
        raise ValueError('El ticket recibido no es válido.')
    return _encolar(TIPO_WEB, pedido_id, contenido, acuse)


@csrf_exempt
@require_POST
def confirmar_ticket_foodtruck(request, pedido_id):
    if not _equipo_web(request):
        return JsonResponse({'status': 'error'}, status=403)
    equipo = UUID(request.headers['X-Sterak-Device'])
    try:
        acuse = signing.Signer(salt=SAL_ACUSE).unsign(request.headers.get('X-Foodtruck-Acuse', ''))
    except signing.BadSignature:
        return JsonResponse({'status': 'error'}, status=403)
    if acuse != f'{pedido_id}:{equipo}':
        return JsonResponse({'status': 'error'}, status=403)
    with transaction.atomic():
        pedido = _pedidos().select_for_update(of=('self',)).filter(pk=pedido_id).first()
        if pedido is None:
            return JsonResponse({'status': 'error'}, status=404)
        meta = getattr(pedido, 'checkout_online', None)
        if meta and meta.impresion.get('foodtruck', {}).get('equipo') != str(equipo):
            return JsonResponse({'status': 'error'}, status=409)
        pedido.impreso_caja = True
        pedido.save(update_fields=['impreso_caja'])
    return JsonResponse({'status': 'ok'})


def confirmar_impresiones_web():
    import requests
    from desktop6d.models import ImpresionLocal6D

    pendientes = ImpresionLocal6D.objects.filter(tipo=TIPO_WEB, estado='enviado', ultimo_error=ACUSE_PENDIENTE)
    if not pendientes.exists():
        return
    try:
        servidor, headers = _vinculo()
        for pk, pedido_id, acuse in pendientes.values_list('pk', 'referencia_id', 'acuse_web')[:10]:
            ruta = reverse('pedidos:confirmar_ticket_foodtruck', args=[pedido_id])
            with requests.post(servidor + ruta, headers={**headers, 'X-Foodtruck-Acuse': acuse},
                               allow_redirects=False, timeout=(3, 5)) as respuesta:
                if respuesta.status_code == 200:
                    pendientes.filter(pk=pk).update(ultimo_error='')
    except (ValueError, requests.RequestException):
        return
