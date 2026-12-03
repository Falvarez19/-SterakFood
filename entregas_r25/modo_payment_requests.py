"""MODO v2, isolated preproduction payment requests. No order or sale writes.
Contract: MODO Payment Request docs (2026-03-18), hosted checkout (2026-10-13).
"""
import json
import re
import unicodedata
import uuid
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit

import requests

from . import integraciones_vault as vault
from .modo_v2 import PREPROD

CHECKOUT_PREPROD = 'https://site.preprod.modo.com.ar/checkout'
MAX_RESPONSE = 65536


def merchant_header(comercio):
    name = unicodedata.normalize('NFKD', str(comercio)).encode('ascii', 'ignore').decode()
    name = re.sub(r'[^ -~]', '', name).strip()[:100].strip()
    if not name:
        raise ValueError('Falta el nombre comercial.')
    return name


def request_id(raw):
    if not isinstance(raw, str):
        raise ValueError('Identificador MODO inválido.')
    try:
        value = str(uuid.UUID(raw))
    except (ValueError, AttributeError):
        raise ValueError('Identificador MODO inválido.') from None
    if value != raw.lower() or uuid.UUID(value).int == 0:
        raise ValueError('Identificador MODO inválido.')
    return value


def payload(data, amount, reference):
    if not isinstance(data, dict) or data.get('entorno') != 'preprod' or data.get('api') != 'v2':
        raise ValueError('Solo se permiten credenciales MODO v2 de preproducción.')
    codes = {}
    for key in ('cc_code', 'processor_code'):
        code = data.get(key)
        if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', code):
            raise ValueError('Código comercial MODO inválido.')
        codes[key] = code
    # Gateway Line requires establishment numbers; do not guess these or claim support.
    if codes['processor_code'] == 'P1000':
        raise ValueError('El gateway Line necesita configuración de establecimientos adicional.')
    try:
        value = Decimal(str(amount))
        if not value.is_finite() or not Decimal('0.01') <= value <= Decimal('99999999.99') or value != value.quantize(Decimal('.01')):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Importe de prueba inválido.') from None
    if not isinstance(reference, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', reference):
        raise ValueError('Referencia de prueba inválida.')
    return {'description': 'SterakFood - prueba sin venta', 'amount': float(value),
            'currency': 'ARS', 'external_intention_id': reference, **codes}


def crear_solicitud(data, amount, reference, comercio):
    body = payload(data, amount, reference)
    access = vault.token(data.get('access_token', ''))
    headers = {'Accept': 'application/json', 'Authorization': 'Bearer ' + access,
               'User-Agent': merchant_header(comercio)}
    try:
        with requests.post(PREPROD + '/v2/payment-requests/', json=body, headers=headers,
                           timeout=(4, 12), allow_redirects=False, stream=True) as response:
            if response.status_code != 201:
                raise ValueError('MODO rechazó la solicitud de prueba. No se registró una venta.')
            raw = bytearray()
            for chunk in response.iter_content(8192):
                raw.extend(chunk)
                if len(raw) > MAX_RESPONSE:
                    raise ValueError('Respuesta de MODO demasiado grande.')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('Respuesta MODO inválida.')
        ident = request_id(result.get('id'))
    except (requests.RequestException, UnicodeError, json.JSONDecodeError, TypeError):
        raise ValueError('No se pudo confirmar la creación de la solicitud de prueba. No reintentes automáticamente.') from None
    # Do not trust a returned redirect or echo the provider response / credentials.
    return {'id': ident, 'reference': reference, 'entorno': 'preprod'}


def url_checkout(ident, origin, return_path):
    ident = request_id(ident)
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.port not in (None, 443) or parsed.path not in ('', '/')
                or parsed.query or parsed.fragment or not re.fullmatch(r'[A-Za-z0-9.-]+', parsed.hostname)
                or '.' not in parsed.hostname):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError('Configurá el origen HTTPS del comercio para el retorno de prueba.') from None
    if not isinstance(return_path, str) or not re.fullmatch(r'/[A-Za-z0-9_/-]+/', return_path) or return_path.startswith('//'):
        raise ValueError('Ruta de retorno inválida.')
    base = 'https://' + parsed.hostname + return_path
    return CHECKOUT_PREPROD + '?' + urlencode({'id': ident,
        'callbackSuccess': base + '?modo_prueba=retorno', 'callback': base + '?modo_prueba=cancelado'})
