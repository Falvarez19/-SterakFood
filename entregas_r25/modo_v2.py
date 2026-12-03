"""MODO SDK v2: provisioning in preproduction only. Never creates a charge."""
import json
import re
import unicodedata
from datetime import timedelta
import requests
from django.utils import timezone
from . import integraciones_vault as vault

PREPROD = 'https://merchants.preprod.playdigital.com.ar'


def datos(post):
    result = {k: vault.value(post.get(k, ''), 512) for k in ('username', 'password')}
    for k in ('processor_code', 'cc_code'):
        val = vault.value(post.get(k, ''), 100)
        if not re.fullmatch(r'[A-Za-z0-9_-]+', val):
            raise ValueError('Revisá los códigos comerciales de MODO.')
        result[k] = val
    return result


def autenticar(data, comercio):
    nombre = unicodedata.normalize('NFKD', str(comercio)).encode('ascii','ignore').decode().strip()
    nombre = re.sub(r'[^ -~]', '', nombre)[:100].strip()
    if not nombre:
        raise ValueError('Configurá el nombre comercial antes de verificar MODO.')
    try:
        with requests.post(PREPROD + '/v2/stores/companies/token',
                           json={'username':data['username'], 'password':data['password']},
                           headers={'User-Agent':nombre,'Accept':'application/json'},
                           timeout=(4,12), allow_redirects=False, stream=True) as response:
            if response.status_code != 201:
                raise ValueError('MODO preproducción no aceptó la autenticación. Revisá las credenciales o reintentá más tarde.')
            raw = bytearray()
            for chunk in response.iter_content(8192):
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise ValueError('Respuesta de MODO demasiado grande.')
        result = json.loads(raw)
    except (requests.RequestException, UnicodeError, json.JSONDecodeError, TypeError):
        raise ValueError('No se pudo verificar MODO preproducción.') from None
    if not isinstance(result, dict) or result.get('token_type') != 'Bearer':
        raise ValueError('Respuesta de autenticación inválida.')
    token = vault.token(result.get('access_token',''))
    ttl = result.get('expires_in')
    if type(ttl) is not int or not 1 <= ttl <= 604800:
        raise ValueError('Vencimiento del token MODO inválido.')
    return {**data, 'access_token':token, 'entorno':'preprod', 'api':'v2'}, timezone.now()+timedelta(seconds=ttl)
