"""Envía una solicitud de asistencia desde el acceso al POS."""
import os
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST


def _origen_https(url):
    try:
        partes = urlsplit(url)
        if partes.scheme == 'https' and partes.hostname and not (partes.username or partes.password):
            return f'https://{partes.netloc}'
    except ValueError:
        pass
    return ''


def opciones_ayuda_pin():
    if settings.STERAK_DESKTOP_MODE:
        from desktop6c.models import DesktopLink

        vinculada = DesktopLink.objects.values_list('server_url', flat=True).first()
        origen = _origen_https(vinculada or getattr(settings, 'DESKTOP_FOODTRUCK_WEB_URL', ''))
        return {'ayuda_pin_web': origen + reverse('pedidos:login_dashboard') + '#soporte-pin'} if origen else {}
    return {'ayuda_pin_habilitada': bool(os.environ.get('STERAK_MANAGE_PIN_TOKEN')
                                       and _origen_https(os.environ.get('STERAK_MANAGE_PIN_ORIGIN', '')))}


@never_cache
@require_POST
def solicitar(request):
    origen = _origen_https(os.environ.get('STERAK_MANAGE_PIN_ORIGIN', ''))
    token = os.environ.get('STERAK_MANAGE_PIN_TOKEN', '')
    if settings.STERAK_DESKTOP_MODE or not (origen and token):
        messages.error(request, 'La asistencia de PIN todavía no está configurada.')
        return redirect('pedidos:login_dashboard')

    try:
        respuesta = requests.post(origen + '/actualizaciones/api/soporte-pin/v1/',
                                  headers={'Authorization': f'Bearer {token}'},
                                  timeout=(3, 5), allow_redirects=False)
        recibido = respuesta.status_code in (200, 201) and respuesta.json().get('received') is True
    except (requests.RequestException, ValueError, AttributeError):
        recibido = False
    if recibido:
        messages.success(request, 'Aviso enviado a SterakManage. El responsable del negocio puede ayudarte.')
    else:
        messages.error(request, 'SterakManage no pudo recibir el aviso. Volvé a intentar en unos minutos.')
    return redirect('pedidos:login_dashboard')
