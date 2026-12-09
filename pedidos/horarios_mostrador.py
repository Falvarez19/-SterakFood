from datetime import time, timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from marca.views import autorizado

from .models import PuntoVenta


DIAS = ('Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo')
HORARIOS_ANTERIORES = {
    'menu': {str(dia): ['08:00', cierre] for dia, cierre in enumerate(
        ('21:00', '21:00', '23:00', '23:00', '23:00', '19:00', '19:00'))},
    'foodtruck': {str(dia): ['10:00', '18:00'] for dia in range(7)},
}


def acepta_pedidos(puesto, ahora=None):
    if puesto is None:
        return True
    if not puesto.abierto:
        return False
    ahora = timezone.localtime(ahora or timezone.now())
    if puesto.horario_pedidos is None or (puesto.apertura_hasta and ahora < puesto.apertura_hasta):
        return True

    hora = ahora.time()
    hoy = puesto.horario_pedidos.get(str(ahora.weekday()))
    anterior = puesto.horario_pedidos.get(str((ahora.weekday() - 1) % 7))
    if hoy:
        desde, hasta = map(time.fromisoformat, hoy)
        if desde <= hora < hasta or hasta < desde <= hora:
            return True
    if anterior:
        desde, hasta = map(time.fromisoformat, anterior)
        return hasta < desde and hora < hasta
    return False


class HorarioMostradorForm(forms.Form):
    usar_horario = forms.BooleanField(label='Limitar pedidos a estos horarios', required=False)
    apertura_hasta = forms.DateTimeField(label='Apertura excepcional hasta', required=False,
                                        widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M',
                                                                   attrs={'type': 'datetime-local'}))

    def __init__(self, *args, puesto, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.update(usar_horario=puesto.horario_pedidos is not None,
                            apertura_hasta=puesto.apertura_hasta if puesto.apertura_hasta and
                            puesto.apertura_hasta > timezone.now() else None)
        horarios = puesto.horario_pedidos if puesto.horario_pedidos is not None else HORARIOS_ANTERIORES.get(puesto.slug, {})
        for indice in range(len(DIAS)):
            desde, hasta = horarios.get(str(indice), ('', ''))
            for nombre, valor, etiqueta in (('desde', desde, 'Abre'), ('hasta', hasta, 'Cierra')):
                self.fields[f'{nombre}_{indice}'] = forms.TimeField(
                    label=etiqueta, required=False, initial=valor,
                    widget=forms.TimeInput(format='%H:%M', attrs={'type': 'time'}), input_formats=['%H:%M'])

    def clean(self):
        datos = super().clean()
        horario = {} if datos.get('usar_horario') else None
        if horario is not None:
            for indice, dia in enumerate(DIAS):
                desde, hasta = datos.get(f'desde_{indice}'), datos.get(f'hasta_{indice}')
                if desde is None and hasta is None:
                    continue
                if desde is None or hasta is None or desde == hasta:
                    self.add_error(f'hasta_{indice}', f'Completá una apertura y un cierre distintos para el {dia.lower()}.')
                else:
                    horario[str(indice)] = [desde.strftime('%H:%M'), hasta.strftime('%H:%M')]
        excepcion = datos.get('apertura_hasta')
        if excepcion and excepcion < timezone.now() - timedelta(minutes=1):
            self.add_error('apertura_hasta', 'Elegí una fecha y hora futuras o dejá el campo vacío.')
        datos['horario'] = horario
        return datos

    @property
    def dias(self):
        return [(dia, self[f'desde_{indice}'], self[f'hasta_{indice}']) for indice, dia in enumerate(DIAS)]


@require_http_methods(['GET', 'POST'])
def configurar(request, slug):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or not autorizado(request):
        return HttpResponseForbidden('Ingresá como propietario en el panel web.')
    puesto = get_object_or_404(PuntoVenta, slug=slug)
    form = HorarioMostradorForm(request.POST if request.method == 'POST' else None, puesto=puesto)
    enlace_panel = reverse('pedidos:panel_control', query={'tab': 'mostradores'})
    if request.method == 'POST' and form.is_valid():
        puesto.horario_pedidos = form.cleaned_data['horario']
        puesto.apertura_hasta = form.cleaned_data['apertura_hasta']
        puesto.save(update_fields=['horario_pedidos', 'apertura_hasta'])
        messages.success(request, f'Horarios guardados para {puesto.nombre}.')
        return redirect(enlace_panel)
    return render(request, 'pedidos/horario_mostrador.html', {'puesto': puesto, 'form': form, 'enlace_panel': enlace_panel})
