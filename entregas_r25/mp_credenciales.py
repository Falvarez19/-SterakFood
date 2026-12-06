"""R25G6B: one credential source for checkout and signed payment confirmation."""
import hmac
import os
import re
from dataclasses import dataclass, field
from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone


@dataclass(frozen=True)
class CredencialesMP:
    access: str = field(repr=False)
    webhook: str = field(repr=False)
    collector: str
    por_api: bool = False


def vault_activa():
    return os.environ.get('SF_MP_USE_VAULT','').strip() == '1'


def _legacy():
    return tuple(os.environ.get(k,'').strip() for k in
                 ('MP_ACCESS_TOKEN','MP_WEBHOOK_SECRET','MP_COLLECTOR_ID'))


def credenciales():
    """No network, no logging of secrets, never fallback from active vault."""
    old_access, old_secret, old_account = _legacy()
    if not vault_activa():
        if all((old_access,old_secret,old_account)) and re.fullmatch(r'[0-9]{1,30}',old_account):
            return CredencialesMP(old_access,old_secret,old_account)
        return None
    if getattr(settings,'STERAK_DESKTOP_MODE',False):
        return None
    from .models import IntegracionPago
    from . import integraciones_vault as vault
    try:
        row = IntegracionPago.objects.filter(pk='mercadopago',verificado=True).first()
        if not row or (row.vence and row.vence <= timezone.now()):
            return None
        if not re.fullmatch(r'[0-9]{1,30}',row.cuenta):
            return None
        data = vault.unseal(row.secreto)
        access = vault.token(data.get('access_token',''))
        if row.origen == 'manual':
            secret = vault.value(data.get('webhook_secret',''),512,8)
        elif row.origen == 'oauth' and row.vence:
            # OAuth authorizes the seller; webhook signature belongs to the app.
            secret = vault.value(os.environ.get('SF_MP_OAUTH_WEBHOOK_SECRET',''),512,8)
        else:
            return None
        # During migration, do not silently change the old recipient or signer.
        # Partial legacy settings also block cutover until explicitly reconciled.
        if any((old_access,old_secret,old_account)):
            if not all((old_access,old_secret,old_account)) or old_account != row.cuenta:
                return None
            if not hmac.compare_digest(old_secret.encode(),secret.encode()):
                return None
        return CredencialesMP(access,secret,row.cuenta)
    except (DatabaseError,ValueError,TypeError,KeyError,UnicodeError):
        return None

# R25H1A_MP_CHECKOUT
# Server-local maintenance gate, independent from synchronized preferences.
def checkout_pausado():
    return os.environ.get('SF_MP_PAUSE_CHECKOUT', '').strip() not in ('', '0')


def credenciales_por_api():
    if (os.environ.get('SF_MP_CONFIRMACION_POR_API', '').strip() != '1'
            or vault_activa() or getattr(settings, 'STERAK_DESKTOP_MODE', False)):
        return None
    access, _, collector = _legacy()
    if access and re.fullmatch(r'[0-9]{1,30}', collector):
        return CredencialesMP(access, '', collector, por_api=True)
    return None


def credenciales_checkout():
    """New checkout only. Existing webhooks must keep using credenciales()."""
    if checkout_pausado():
        return None
    return credenciales() or credenciales_por_api()
