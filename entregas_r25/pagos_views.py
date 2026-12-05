from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.db import transaction
from django.conf import settings
from marca.views import autorizado
from .models import PreferenciasPago, AjustesTicketEfectivo, IntegracionPago
from .pagos import preferencias, mp_configurado, descuento_ticket_activo

@xframe_options_sameorigin
@never_cache
@require_http_methods(['GET','POST'])
def configurar(request):
    if not autorizado(request):
        return HttpResponseForbidden('Configuración exclusiva del propietario.')
    error=''
    desktop=getattr(settings,'STERAK_DESKTOP_MODE',False)
    modal=request.GET.get('sf_modal')=='1'
    if request.method=='POST':
        names=('mercadopago','efectivo','mostrar_modo')
        if request.POST.get('formulario')!='r25g4' or any(request.POST.get(k,'0') not in ('0','1') for k in names+('descuento_ticket_efectivo',)):
            error='Configuración inválida.'
        else:
            with transaction.atomic():
                row,_=PreferenciasPago.objects.select_for_update().get_or_create(pk=1)
                for k in names: setattr(row,k,request.POST.get(k)=='1')
                row.save(update_fields=list(names))
                if request.POST.get('ticket_configurado')=='1':
                    AjustesTicketEfectivo.objects.update_or_create(pk=1, defaults={'activo':request.POST.get('descuento_ticket_efectivo')=='1'})
            return redirect(reverse('pedidos:r25_pagos_configurar')+('?sf_modal=1' if modal else ''))
    modo_guardado=False
    if not desktop:
        modo_guardado=IntegracionPago.objects.filter(pk='modo').exists()
    return render(request,'pedidos/pagos_config_r25g4.html',{
        'pagos':preferencias(),'mp_listo':mp_configurado(),'error':error,
        'desktop':desktop,'modal':modal,'modo_guardado':modo_guardado,
        'descuento_ticket_efectivo':descuento_ticket_activo()
    },status=400 if error else 200)
