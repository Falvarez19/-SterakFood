"""Corte semanal de Salón central: archiva, jamás borra registros comerciales."""
from datetime import timedelta, datetime, time
from decimal import Decimal
from django.conf import settings
from django.core import signing
from django.db import connection, transaction
from django.http import HttpResponseForbidden, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from marca.views import autorizado
from pedidos.models import Pedido, CorteHistorialVentas
from desktop6e.historial_ventas_6f12f import _MEDIOS

SALT = 'sterakfood.r16.corte-semanal.v1'

def rango(hasta):
    hoy = timezone.localdate(hasta)
    lunes = hoy - timedelta(days=hoy.weekday())
    return timezone.make_aware(datetime.combine(lunes, time.min), timezone.get_current_timezone()), hasta


def candidatos(desde, hasta):
    # Exactly the scope of the central Salón history. Do not touch QR, takeout, or unpaid orders.
    return Pedido.objects.filter(tipo_entrega='mesa', nombre_cliente__startswith='POS SALON',
        estado__in=('listo','entregado'), tipo_pago__in=_MEDIOS, archivado_ventas=False,
        fecha_creacion__gte=desde, fecha_creacion__lte=hasta)


def resumen(qs):
    filas = list(qs.order_by('pk').values_list('pk','total'))
    return filas, sum((monto for _, monto in filas), Decimal('0.00'))


@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def corte_semanal(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        if request.method != 'GET' or not request.session.get('dashboard_auth'):
            return HttpResponseForbidden('Abrí el historial desde Salón. No se archiva SQLite desde esta página.')
        from desktop6c.models import DesktopLink
        from desktop6c.security import clean_server_url
        link = DesktopLink.objects.first()
        try:
            url = clean_server_url(link.server_url) if link else None
        except (ValueError, OSError):
            url = None
        if not url:
            return HttpResponseBadRequest('Desktop no está vinculado a un servidor accesible. No se modificó ninguna venta.')
        return redirect(url + reverse('pedidos:corte_semanal_r16'))
    if not autorizado(request):
        if request.method == 'POST':
            return HttpResponseForbidden('Solo el propietario puede archivar ventas.')
        return render(request, 'pedidos/corte_semanal_r16.html', {'requiere_propietario': True}, status=403)
    if connection.vendor != 'postgresql':
        return HttpResponseBadRequest('Se requiere la base central PostgreSQL. No se modificó ninguna venta.')
    aviso = ''
    if request.method == 'POST':
        if request.POST.get('confirmacion') != 'ARCHIVAR':
            return HttpResponseBadRequest('Falta confirmar el archivo del historial.')
        try:
            data = signing.loads(request.POST.get('plan',''), salt=SALT, max_age=600)
            hasta = datetime.fromisoformat(data['hasta'])
            if timezone.is_naive(hasta) or hasta > timezone.now() or timezone.localdate(hasta) != timezone.localdate():
                raise ValueError('Fecha inválida')
            desde, hasta = rango(hasta)
            if data['usuario'] != request.user.pk:
                raise ValueError('Usuario distinto')
        except (signing.BadSignature, KeyError, TypeError, ValueError):
            return HttpResponseBadRequest('La planificación venció o cambió. Volvé a abrir el historial.')
        with transaction.atomic():
            filas, total = resumen(candidatos(desde,hasta).select_for_update())
            if len(filas) != data['cantidad'] or str(total) != data['total']:
                return HttpResponseBadRequest('El historial cambió. Actualizá la planificación; no se archivó nada.')
            if filas:
                corte = CorteHistorialVentas.objects.create(cantidad_pedidos=len(filas), total_archivado=total, origen='r16_semanal_salon')
                Pedido.objects.filter(pk__in=[pk for pk,_ in filas]).update(archivado_ventas=True, corte_ventas=corte)
                aviso = f'Se archivaron {len(filas)} operaciones de Salón. Los originales siguen guardados.'
            else:
                aviso = 'No había operaciones para archivar.'
    desde, hasta = rango(timezone.now())
    filas,total = resumen(candidatos(desde,hasta))
    plan = signing.dumps({'hasta':hasta.isoformat(),'usuario':request.user.pk,'cantidad':len(filas),'total':str(total)},salt=SALT)
    return render(request, 'pedidos/corte_semanal_r16.html', {'desde':desde,'hasta':hasta,'cantidad':len(filas),'total':total,'plan':plan,'aviso':aviso})
