"""R25G5: credential provisioning only. No checkout, money movement or secret sync."""
import base64
import hashlib
import json
import os
import re
from urllib.parse import urlsplit
from datetime import timedelta
from cryptography.fernet import Fernet, InvalidToken
from django.utils import timezone
from django.db import transaction
from .models import IntegracionPago, IntentoOAuthPago
import requests

MP_API = 'https://api.mercadopago.com'


def key():
    raw = os.environ.get('SF_PAYMENT_VAULT_KEY','').strip()
    try:
        return Fernet(raw.encode('ascii'))
    except (ValueError, UnicodeError, TypeError):
        raise ValueError('La bóveda de pagos no está configurada en el servidor.') from None


def seal(data):
    return key().encrypt(json.dumps(data, ensure_ascii=True, separators=(',',':')).encode())


def unseal(data):
    try:
        obj = json.loads(key().decrypt(bytes(data)))
        if not isinstance(obj,dict): raise ValueError
        return obj
    except (InvalidToken, ValueError, TypeError):
        raise ValueError('No se puede abrir la bóveda de pagos. Revisá su clave.') from None


def value(raw, maximum=2048, minimum=1):
    if not isinstance(raw,str) or not minimum <= len(raw.strip()) <= maximum or any(ord(c)<32 or ord(c)==127 for c in raw):
        raise ValueError('Revisá las credenciales ingresadas.')
    return raw.strip()


def token(raw):
    raw = value(raw,2048,16)
    if not re.fullmatch(r'[A-Za-z0-9_.~+-]+',raw):
        raise ValueError('Formato de Access Token inválido.')
    return raw


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')


def oauth_settings(callback_path):
    client = os.environ.get('SF_MP_CLIENT_ID','').strip()
    secret = os.environ.get('SF_MP_CLIENT_SECRET','').strip()
    uri = os.environ.get('SF_MP_REDIRECT_URI','').strip()
    parts = urlsplit(uri)
    if (not re.fullmatch(r'[0-9]{1,40}',client) or not secret or parts.scheme!='https' or
            not parts.hostname or not re.fullmatch(r'[A-Za-z0-9.-]+',parts.hostname) or
            parts.username or parts.password or parts.query or parts.fragment or
            parts.path != callback_path or parts.port not in (None,443)):
        raise ValueError('Configurá Client ID, Client Secret y la URL HTTPS de retorno en Render.')
    return client,secret,uri


def mp_request(method, path, *, access=None, payload=None):
    # Only fixed provider endpoints; no caller-controlled URL, no redirects.
    if (method,path) not in (('GET','/users/me'),('POST','/oauth/token')):
        raise ValueError('Operación no permitida.')
    headers={'Accept':'application/json'}
    if access is not None: headers['Authorization']='Bearer '+token(access)
    try:
        with requests.request(method,MP_API+path,headers=headers,json=payload,
                              timeout=(4,12),allow_redirects=False,stream=True) as r:
            if r.status_code!=200:
                raise ValueError('Mercado Pago no validó la solicitud. Revisá la integración.')
            raw=bytearray()
            for chunk in r.iter_content(8192):
                raw.extend(chunk)
                if len(raw)>262144: raise ValueError('Respuesta del proveedor inválida.')
        result=json.loads(raw)
        if not isinstance(result,dict): raise ValueError('Respuesta del proveedor inválida.')
        return result
    except (requests.RequestException,UnicodeError,TypeError, json.JSONDecodeError):
        raise ValueError('No se pudo consultar Mercado Pago. Reintentá.') from None


def mp_identity(access):
    data=mp_request('GET','/users/me',access=access)
    account=str(data.get('id',''))
    if not re.fullmatch(r'[0-9]{1,30}',account) or data.get('site_id')!='MLA':
        raise ValueError('No se pudo verificar una cuenta argentina de Mercado Pago.')
    return account


def mp_manual(post):
    access=token(post.get('access_token',''))
    webhook=value(post.get('webhook_secret',''),512,8)
    public=value(post.get('public_key',''),512) if post.get('public_key') else ''
    account=mp_identity(access)
    return {'access_token':access,'webhook_secret':webhook,'public_key':public},account,None


def mp_oauth_result(data):
    access=token(data.get('access_token',''))
    refresh=token(data.get('refresh_token',''))
    account=mp_identity(access)
    if str(data.get('user_id',''))!=account: raise ValueError('La cuenta autorizada no coincide.')
    expires=data.get('expires_in')
    if type(expires) is not int or not 1<=expires<=366*86400:
        raise ValueError('Vencimiento de autorización inválido.')
    return {'access_token':access,'refresh_token':refresh},account,timezone.now()+timedelta(seconds=expires)


def modo_manual(post):
    # Official onboarding credentials, not a consumer wallet password.
    data={k:value(post.get(k,''),512) for k in ('username','password','store_id')}
    return data,'',None


@transaction.atomic
def store(provider,origin,data,account,expires,verified):
    if provider not in ('mercadopago','modo') or origin not in ('manual','oauth'):
        raise ValueError('Integración inválida.')
    # R25G6B_MP: do not change recipient/signing secret during live pilot.
    from .mp_credenciales import vault_activa
    if provider=='mercadopago' and vault_activa():
        raise ValueError('Mercado Pago está en uso. Coordiná el cambio de cuenta después de conciliar los pedidos pendientes.')
    IntegracionPago.objects.update_or_create(proveedor=provider,defaults={
        'secreto':seal(data),'cuenta':account,'origen':origin,'vence':expires,'verificado':verified})
    if provider=='mercadopago': IntentoOAuthPago.objects.all().delete()
