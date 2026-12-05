"""Owner-only central credential setup. No production payment activation."""
import os
import secrets
from datetime import timedelta
from urllib.parse import urlencode
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect,render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_http_methods, require_GET
from marca.views import autorizado
from .models import IntegracionPago, IntentoOAuthPago
from . import integraciones_vault as vault

NAME='pedidos:r25_integraciones'
CALLBACK='pedidos:r25_mp_callback'
SESSION='sf_mp_r25_session'


def _central(request):
    return not getattr(settings,'STERAK_DESKTOP_MODE',False) and request.is_secure()


def _web_link():
    from desktop6c.models import DesktopLink
    from desktop6c.security import clean_server_url
    link=DesktopLink.objects.first()
    try:
        return clean_server_url(link.server_url)+reverse(NAME) if link else ''
    except (ValueError,OSError):return ''


def _response(request, error='', code=200):
    desktop=getattr(settings,'STERAK_DESKTOP_MODE',False)
    ready=False; oauth=False
    rows={}
    if not desktop:
        for row in IntegracionPago.objects.defer('secreto'):
            # Only explicit metadata, never model objects or secrets in templates.
            rows[row.proveedor]={'cuenta':row.cuenta,'origen':row.origen,
                'verificado':row.verificado,'vence':row.vence,'actualizado':row.actualizado,
                'vencido':bool(row.vence and row.vence<=timezone.now())}
        try: vault.key(); ready=_central(request)
        except ValueError:pass
        try: vault.oauth_settings(reverse(CALLBACK)); oauth=ready
        except ValueError:pass
    response=render(request,'pedidos/integraciones_pago_r25g5.html',{
        'desktop':desktop,'web_link':_web_link() if desktop else '',
        'ready':ready,'oauth':oauth,'mp':rows.get('mercadopago'),
        'modo':rows.get('modo'),'error':error},status=code)
    response['Referrer-Policy']='no-referrer'
    return response


@xframe_options_sameorigin
@never_cache
@require_http_methods(['GET','POST'])
def configurar(request):
    if not autorizado(request):return HttpResponseForbidden('Configuración exclusiva del propietario.')
    if request.method=='GET':return _response(request)
    if not _central(request):return HttpResponseForbidden('Configurá los pagos en la web HTTPS del restaurante.')
    try:
        vault.key()
        action=request.POST.get('accion','')
        # R25G6B_MP: protect the active account, including direct POSTs.
        from .mp_credenciales import vault_activa
        if vault_activa() and action in ('mp_manual','mp_oauth','mp_remove'):
            raise ValueError('La cuenta de Mercado Pago está en uso. Coordiná el cambio con soporte después de conciliar los pedidos pendientes.')
        if action=='mp_manual':
            data,account,expires=vault.mp_manual(request.POST)
            vault.store('mercadopago','manual',data,account,expires,True)
        elif action=='modo_manual':
            data,account,expires=vault.modo_manual(request.POST)
            vault.store('modo','manual',data,account,expires,False)
        elif action=='modo_v2_preprod':
            # R25G7A_MODO: authentication only; never activate payment processing.
            from django.core.cache import cache
            from marca.models import MarcaNegocio
            from . import modo_v2
            data=modo_v2.datos(request.POST)
            prior=IntegracionPago.objects.filter(pk='modo').first()
            if prior and request.POST.get('confirmar_reemplazo')!='1':
                raise ValueError('Confirmá el reemplazo de las credenciales MODO guardadas.')
            marca=MarcaNegocio.objects.filter(pk=1).first()
            if not marca:raise ValueError('Configurá Mi negocio primero.')
            if not cache.add('sf_modo_v2_preprod_auth',1,timeout=60):
                raise ValueError('Ya se solicitó una verificación recientemente. Reintentá en un minuto.')
            data,expires=modo_v2.autenticar(data,marca.nombre)
            with transaction.atomic():
                current=IntegracionPago.objects.select_for_update().filter(pk='modo').first()
                if bool(current)!=bool(prior) or (current and bytes(current.secreto)!=bytes(prior.secreto)):
                    raise ValueError('La configuración cambió durante la verificación. Revisá los datos guardados.')
                vault.store('modo','manual',data,'v2-preprod',expires,False)
            messages.success(request,'MODO preproducción aceptó las credenciales. No se habilitaron cobros.')
            return redirect(NAME)
        elif action=='mp_oauth':
            client,_,uri=vault.oauth_settings(reverse(CALLBACK))
            state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(48)
            marker=secrets.token_urlsafe(32)
            request.session[SESSION]=marker
            with transaction.atomic():
                IntentoOAuthPago.objects.filter(vence__lte=timezone.now()).delete()
                IntentoOAuthPago.objects.filter(propietario_id=str(request.user.pk)).delete()
                IntentoOAuthPago.objects.create(estado_hash=vault.digest(state),sesion_hash=vault.digest(marker),
                    propietario_id=str(request.user.pk),secreto=vault.seal({'verifier':verifier}),
                    vence=timezone.now()+timedelta(minutes=8))
            return redirect('https://auth.mercadopago.com.ar/authorization?'+urlencode({
                'client_id':client,'response_type':'code','platform_id':'mp','state':state,
                'redirect_uri':uri,'code_challenge':vault.challenge(verifier),'code_challenge_method':'S256'}))
        elif action=='mp_refresh':
            # Lock the row during the one-off owner action: refresh tokens may rotate.
            client,secret,_=vault.oauth_settings(reverse(CALLBACK))
            with transaction.atomic():
                row=IntegracionPago.objects.select_for_update().filter(pk='mercadopago',origen='oauth').first()
                if not row: raise ValueError('No hay una autorización OAuth guardada.')
                previous=vault.unseal(row.secreto)
                result=vault.mp_request('POST','/oauth/token',payload={'client_id':client,'client_secret':secret,
                    'grant_type':'refresh_token','refresh_token':vault.token(previous.get('refresh_token',''))})
                # Persist rotated credentials before any further network call. They remain unverified until checked.
                access=vault.token(result.get('access_token',''));refresh=vault.token(result.get('refresh_token',''))
                if str(result.get('user_id',''))!=row.cuenta:raise ValueError('La renovación corresponde a otra cuenta.')
                expires=result.get('expires_in')
                if type(expires) is not int or not 1<=expires<=366*86400:raise ValueError('Vencimiento inválido.')
                row.secreto=vault.seal({'access_token':access,'refresh_token':refresh})
                row.vence=timezone.now()+timedelta(seconds=expires);row.verificado=False;row.save()
            if vault.mp_identity(access)!=row.cuenta:raise ValueError('La cuenta renovada no coincide.')
            IntegracionPago.objects.filter(pk=row.pk,secreto=row.secreto).update(verificado=True)
        elif action=='mp_verify':
            row=IntegracionPago.objects.filter(pk='mercadopago').first()
            if not row:raise ValueError('Primero cargá una integración.')
            if vault.mp_identity(vault.unseal(row.secreto)['access_token'])!=row.cuenta:
                raise ValueError('La cuenta ya no coincide.')
            IntegracionPago.objects.filter(pk=row.pk,secreto=row.secreto).update(verificado=True)
        elif action in ('mp_remove','modo_remove'):
            if request.POST.get('confirmar')!='1':raise ValueError('Confirmá la eliminación de credenciales.')
            with transaction.atomic():
                IntegracionPago.objects.filter(pk='mercadopago' if action=='mp_remove' else 'modo').delete()
                if action=='mp_remove':IntentoOAuthPago.objects.all().delete()
        else:raise ValueError('Acción inválida.')
    except ValueError as exc:return _response(request,str(exc),400)
    messages.success(request,'Configuración guardada. No se activaron cobros nuevos.')
    return redirect(NAME)


@never_cache
@require_GET
def callback(request):
    if not autorizado(request) or not _central(request):return HttpResponseForbidden('Acceso no autorizado.')
    # Consume state once, bind to this owner and session, never echo query parameters.
    from .mp_credenciales import vault_activa
    if vault_activa():
        return HttpResponseForbidden('La cuenta de Mercado Pago está en uso.')
    marker=request.session.pop(SESSION,'')
    try:
        state=vault.value(request.GET.get('state',''),128,32)
        if not marker:raise ValueError('La autorización no pertenece a esta sesión.')
        with transaction.atomic():
            row=IntentoOAuthPago.objects.select_for_update().filter(pk=vault.digest(state),
                propietario_id=str(request.user.pk),sesion_hash=vault.digest(marker),vence__gt=timezone.now()).first()
            if not row:raise ValueError('La autorización expiró o ya fue utilizada.')
            verifier=vault.unseal(row.secreto)['verifier'];row.delete()
        code=vault.value(request.GET.get('code',''),2048)
        client,secret,uri=vault.oauth_settings(reverse(CALLBACK))
        result=vault.mp_request('POST','/oauth/token',payload={'client_id':client,'client_secret':secret,
            'code':code,'grant_type':'authorization_code','redirect_uri':uri,'code_verifier':verifier,'test_token':False})
        data,account,expires=vault.mp_oauth_result(result)
        vault.store('mercadopago','oauth',data,account,expires,True)
        messages.success(request,'Cuenta vinculada y titular verificado. Cobros nuevos aún no habilitados.')
    except (ValueError,KeyError,TypeError):
        messages.error(request,'No se completó la autorización de Mercado Pago. Iniciá una nueva vinculación.')
    response=redirect(NAME);response['Referrer-Policy']='no-referrer';return response
