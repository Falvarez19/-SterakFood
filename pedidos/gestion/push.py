"""Valida destinos Web Push e identifica avisos por su origen persistido."""
import base64
import binascii
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings

from pedidos.models import GestionAviso

EVENTOS = frozenset({'pedido', 'cierre'})
PROVEEDORES = ('push.apple.com', 'notify.windows.com', 'push.services.mozilla.com')


def habilitado():
    return (not getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and bool(settings.SM_VAPID_PUBLICA and settings.SM_VAPID_PRIVADA and settings.SM_VAPID_CONTACTO))


def _decode(valor):
    if not isinstance(valor, str) or not 1 <= len(valor) <= 100:
        raise ValueError('Clave inválida.')
    return base64.b64decode(valor + '=' * (-len(valor) % 4), altchars=b'-_', validate=True)


def validar_suscripcion(datos):
    endpoint = datos['endpoint']
    if not isinstance(endpoint, str) or not endpoint.isascii() or len(endpoint) > 500 or any(c.isspace() for c in endpoint):
        raise ValueError('Destino inválido.')
    url = urlsplit(endpoint)
    host = url.hostname or ''
    proveedor = host == 'fcm.googleapis.com' or any(host == p or host.endswith('.' + p) for p in PROVEEDORES)
    if (url.scheme != 'https' or not proveedor or url.port not in (None, 443)
            or url.username is not None or url.fragment or not url.path or '\\' in endpoint):
        raise ValueError('Proveedor no admitido.')
    claves = datos['keys']
    eventos = datos['eventos']
    if not isinstance(claves, dict) or not isinstance(eventos, list) or not eventos:
        raise ValueError('Preferencias inválidas.')
    if len(eventos) > len(EVENTOS) or any(not isinstance(e, str) or e not in EVENTOS for e in eventos):
        raise ValueError('Evento inválido.')
    try:
        punto = _decode(claves['p256dh'])
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), punto)
        if len(punto) != 65 or len(_decode(claves['auth'])) != 16:
            raise ValueError('Clave de suscripción inválida.')
    except binascii.Error as exc:
        raise ValueError('Clave de suscripción inválida.') from exc
    return endpoint, {'p256dh': claves['p256dh'], 'auth': claves['auth']}, sorted(set(eventos))


def registrar_aviso(tipo, referencia):
    if habilitado():
        GestionAviso.objects.get_or_create(tipo=tipo, referencia=referencia)
