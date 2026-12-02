"""Red pública de invitados. Nunca usar para cajas, impresoras ni administración."""
import io
import re
from django import forms
from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from .models import WifiInvitados


def es_desktop():
    return getattr(settings, 'STERAK_DESKTOP_MODE', False)


def wifi_publica():
    if es_desktop():
        return None
    return WifiInvitados.objects.filter(pk=1, habilitado=True).exclude(ssid='').first()


def escapar_wifi(valor):
    return re.sub(r'([\\;,:"])', r'\\\1', valor)


def payload_wifi(red):
    return ('WIFI:T:' + red.seguridad + ';S:' + escapar_wifi(red.ssid)
            + ';P:' + escapar_wifi(red.clave if red.seguridad == 'WPA' else '') + ';;')


class WifiForm(forms.ModelForm):
    ssid = forms.CharField(required=False, max_length=32, strip=False, label='Nombre de la red (SSID)')
    clave = forms.CharField(required=False, max_length=64, strip=False, label='Contraseña de invitados',
                            widget=forms.PasswordInput(render_value=True, attrs={'autocomplete': 'new-password'}))

    class Meta:
        model = WifiInvitados
        fields = ['habilitado', 'ssid', 'seguridad', 'clave']
        labels = {'habilitado': 'Mostrar botón en el menú público', 'seguridad': 'Seguridad de la red'}

    def clean(self):
        datos = super().clean()
        ssid = datos.get('ssid', '')
        clave = datos.get('clave', '')
        if datos.get('habilitado') and not ssid:
            self.add_error('ssid', 'Ingresá el nombre exacto de la red.')
        if len(ssid.encode('utf-8')) > 32 or any(ord(c) < 32 or ord(c) == 127 for c in ssid):
            self.add_error('ssid', 'La red debe tener hasta 32 bytes UTF-8, sin caracteres de control.')
        if datos.get('seguridad') == 'nopass':
            datos['clave'] = ''
        elif datos.get('habilitado') or clave:
            if not (8 <= len(clave) <= 63 and all(32 <= ord(c) <= 126 for c in clave)
                    or re.fullmatch(r'[0-9a-fA-F]{64}', clave)):
                self.add_error('clave', 'Usá una clave WPA de 8 a 63 caracteres ASCII, o 64 dígitos hexadecimales.')
        return datos


@never_cache
@require_http_methods(['GET', 'POST'])
def configurar_wifi(request):
    from .views import autorizado
    if not autorizado(request):
        return redirect('marca:acceso')
    if es_desktop():
        return render(request, 'marca/wifi_configurar.html', {'wifi_solo_web': True})
    registro = WifiInvitados.objects.filter(pk=1).first() or WifiInvitados(pk=1)
    form = WifiForm(request.POST if request.method == 'POST' else None, instance=registro)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Wi-Fi de invitados guardado.')
        return redirect('marca:wifi_configurar')
    return render(request, 'marca/wifi_configurar.html', {'form': form})


@never_cache
@require_GET
def wifi_publico(request):
    red = wifi_publica()
    if not red:
        raise Http404()
    return render(request, 'marca/wifi_publico.html', {'wifi_clientes': red})


@never_cache
@require_GET
def wifi_qr(request):
    red = wifi_publica()
    if not red:
        raise Http404()
    import qrcode
    qr = qrcode.QRCode(box_size=6, border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(payload_wifi(red))
    qr.make(fit=True)
    buffer = io.BytesIO()
    qr.make_image(fill_color='black', back_color='white').save(buffer, format='PNG')
    return HttpResponse(buffer.getvalue(), content_type='image/png')
