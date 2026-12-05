"""MODO v2 preprod verification. No order, sales or database writes.
Official contract: V2 Webhooks and V2 Obtener informacion de pago.
"""
import base64
import json
import re
from decimal import Decimal, InvalidOperation

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa, ec, padding, utils

from .modo_v2 import PREPROD
from .modo_payment_requests import request_id, merchant_header
from . import integraciones_vault as vault

LIMIT = 262144


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('JSON ambiguo.')
        result[k] = v
    return result


def _bad_constant(_):
    raise ValueError('JSON inválido.')


def parse(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError('Respuesta demasiado grande o inválida.')
    try:
        obj = json.loads(raw, object_pairs_hook=_pairs, parse_float=Decimal,
                         parse_constant=_bad_constant)
        if not isinstance(obj, dict):
            raise ValueError
        return obj
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError('JSON inválido.') from None


def _b64(text):
    if not isinstance(text, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,350000}', text):
        raise ValueError('Firma MODO inválida.')
    try:
        raw = base64.b64decode(text + '=' * (-len(text) % 4), altchars=b'-_', validate=True)
        if base64.urlsafe_b64encode(raw).rstrip(b'=').decode() != text:
            raise ValueError
        return raw
    except (ValueError, TypeError):
        raise ValueError('Firma MODO inválida.') from None


def _uint(text):
    raw = _b64(text)
    if not 1 <= len(raw) <= 1024:
        raise ValueError('Clave MODO inválida.')
    return int.from_bytes(raw, 'big')


def _equal(a, b):
    # JSON numbers may differ in decimal notation but bool != number.
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, Decimal)) and isinstance(b, (int, Decimal)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x,y) for x,y in zip(a,b))
    return a == b


def verificar_firma(raw, jwks):
    """Verify flattened JWS against trusted provider JWKS, never keys from event."""
    body = parse(raw)
    jws = body.pop('signature', None)
    if not isinstance(jws, dict) or set(jws) != {'protected', 'payload', 'signature'}:
        raise ValueError('Formato de firma MODO no admitido.')
    header = parse(_b64(jws['protected']))
    alg, kid = header.get('alg'), header.get('kid')
    if (alg not in ('RS256', 'ES256', 'PS256') or not isinstance(kid, str)
            or not 1 <= len(kid) <= 256 or set(header) - {'alg','kid','typ'}):
        raise ValueError('Algoritmo o cabecera MODO no admitidos.')
    keys = jwks.get('keys') if isinstance(jwks, dict) else None
    if not isinstance(keys, list) or len(keys) > 100:
        raise ValueError('JWKS MODO inválido.')
    matches = [k for k in keys if isinstance(k, dict) and k.get('kid') == kid]
    if len(matches) != 1:
        raise ValueError('Clave MODO desconocida o ambigua.')
    k = matches[0]
    if k.get('alg', alg) != alg or k.get('use', 'sig') != 'sig' or ('key_ops' in k and (not isinstance(k['key_ops'], list) or 'verify' not in k['key_ops'])):
        raise ValueError('Clave MODO incompatible.')
    sig = _b64(jws['signature'])
    data = _b64(jws['payload'])
    message = (jws['protected'] + '.' + jws['payload']).encode('ascii')
    try:
        if alg in ('RS256','PS256') and k.get('kty') == 'RSA':
            n, e = _uint(k.get('n')), _uint(k.get('e'))
            if not 2048 <= n.bit_length() <= 8192 or e != 65537:
                raise ValueError
            pub = rsa.RSAPublicNumbers(e,n).public_key()
            pad = padding.PKCS1v15() if alg == 'RS256' else padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=32)
            pub.verify(sig,message,pad,hashes.SHA256())
        elif alg == 'ES256' and k.get('kty') == 'EC' and k.get('crv') == 'P-256':
            x,y = _b64(k.get('x')), _b64(k.get('y'))
            if len(x)!=32 or len(y)!=32 or len(sig)!=64:
                raise ValueError
            pub = ec.EllipticCurvePublicNumbers(int.from_bytes(x,'big'),int.from_bytes(y,'big'),ec.SECP256R1()).public_key()
            pub.verify(utils.encode_dss_signature(int.from_bytes(sig[:32],'big'),int.from_bytes(sig[32:],'big')),message,ec.ECDSA(hashes.SHA256()))
        else:
            raise ValueError
    except (InvalidSignature,ValueError,TypeError,OverflowError):
        raise ValueError('Firma MODO inválida.') from None
    signed = parse(data)
    if not _equal(body,signed):
        raise ValueError('El contenido notificado no coincide con la firma.')
    return signed


def _get(path, comercio, access=None):
    headers={'Accept':'application/json','User-Agent':merchant_header(comercio)}
    if access is not None:
        headers['Authorization']='Bearer '+vault.token(access)
    try:
        with requests.get(PREPROD+path,headers=headers,timeout=(4,12),allow_redirects=False,stream=True) as response:
            if response.status_code != 200:
                raise ValueError('MODO no devolvió una consulta válida; no se confirmó el pago.')
            raw=bytearray()
            for chunk in response.iter_content(8192):
                raw.extend(chunk)
                if len(raw)>LIMIT:
                    raise ValueError('Respuesta MODO demasiado grande.')
        return parse(bytes(raw))
    except requests.RequestException:
        raise ValueError('No se pudo consultar MODO. No se confirmó el pago.') from None


def cargar_claves(comercio):
    # Explicit CLI call only. Future webhook worker must cache keys, not download per event.
    return _get('/v2/payment-requests/.well-known/jwks.json',comercio)


def consultar(data, ident, comercio):
    if not isinstance(data, dict) or data.get('api')!='v2' or data.get('entorno')!='preprod':
        raise ValueError('Solo MODO v2 preproducción.')
    return _get('/v2/payment-requests/'+request_id(ident)+'/data',comercio,data.get('access_token',''))


def _amount(raw):
    if isinstance(raw,bool) or not isinstance(raw,(int,str,Decimal)):
        raise ValueError('Importe MODO inválido.')
    try:
        n=Decimal(raw)
        if not n.is_finite() or not Decimal('0.01')<=n<=Decimal('99999999.99') or n!=n.quantize(Decimal('.01')):
            raise ValueError
        return n
    except (ValueError,InvalidOperation):
        raise ValueError('Importe MODO inválido.') from None


def conciliar(event, remote, *, ident, referencia, importe, destinatario):
    """Called with VERIFIED event + trusted HTTPS lookup + independent expected values.
    Pure check; even success is not authorization to write an order.
    """
    ident=request_id(ident)
    expected=_amount(importe)
    if not isinstance(referencia,str) or not re.fullmatch(r'sf-test-[0-9a-f]{32}',referencia):
        raise ValueError('Referencia de prueba inválida.')
    if not isinstance(destinatario,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',destinatario):
        raise ValueError('Falta el destinatario comercial esperado.')
    if not isinstance(event,dict) or not isinstance(remote,dict):
        raise ValueError('Datos de conciliación inválidos.')
    if (event.get('id')!=ident or remote.get('id')!=ident or event.get('external_intention_id')!=referencia
            or event.get('status')!='ACCEPTED' or remote.get('status')!='ACCEPTED'):
        raise ValueError('Solicitud, referencia o estado no conciliados.')
    tx=remote.get('transaction_data')
    if not isinstance(tx,dict) or tx.get('payment_request_id')!=ident or tx.get('status')!='APPROVED':
        raise ValueError('Transacción no aprobada.')
    if event.get('payment_recipient')!=destinatario or tx.get('payment_recipient')!=destinatario:
        raise ValueError('Destinatario no conciliado.')
    if _amount(event.get('amount'))!=expected or _amount(tx.get('amount'))!=expected:
        raise ValueError('Importe no conciliado.')
    if any(obj.get(key) not in (None,[]) for obj in (event,remote,tx) for key in ('sub_payments','subpayments')):
        raise ValueError('Pagos divididos no admitidos en esta prueba.')
    # A payment with interest/adjustments is outside this simple ARS test.
    if event.get('currency','ARS')!='ARS' or remote.get('currency','ARS')!='ARS' or tx.get('currency','ARS')!='ARS':
        raise ValueError('Moneda no conciliada.')
    return {'id':ident,'estado':'PRUEBA_CONCILIADA','importe':str(expected),'entorno':'preprod'}
