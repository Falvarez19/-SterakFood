from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.db import transaction
from django.conf import settings
from marca.views import autorizado
from .models import PreferenciasPago
from .pagos import preferencias, mp_configurado

@never_cache
@require_http_methods(['GET','POST'])
def configurar(request):
    if not autorizado(request):
        return HttpResponseForbidden('Configuración exclusiva del propietario.')
    error=''
    if request.method=='POST':
        names=('mercadopago','efectivo','mostrar_modo')
        if request.POST.get('formulario')!='r25g4' or any(request.POST.get(k,'0') not in ('0','1') for k in names):
            error='Configuración inválida.'
        else:
            with transaction.atomic():
                row,_=PreferenciasPago.objects.select_for_update().get_or_create(pk=1)
                for k in names: setattr(row,k,request.POST.get(k)=='1')
                row.save(update_fields=list(names))
            return redirect('pedidos:r25_pagos_configurar')
    return render(request,'pedidos/pagos_config_r25g4.html',{'pagos':preferencias(),'mp_listo':mp_configurado(),'error':error,'desktop':getattr(settings,'STERAK_DESKTOP_MODE',False)},status=400 if error else 200)
