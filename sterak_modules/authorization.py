"""Permisos firmados por Manage y cacheados en la base propia de cada instalación."""
import logging
import os
import time
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction

from sterak_entitlements_client import InvalidAuthorization, verify
from .models import ModuleAuthorization, StockState

LOG = logging.getLogger(__name__)
STOCK = 'sterak-stock'
WHATSAPP = 'whatsapp'
POS = 'salon-pos'
CARTA = 'carta'
PEDIDOS = 'pedidos'
SUPPLIERS = 'proveedores'
QR = 'qr-mesa'


def config():
    return (os.environ.get('STERAK_MODULE_PROJECT_ID', ''), os.environ.get('STERAK_MODULE_PUBLIC_KEY', ''),
            os.environ.get('STERAK_MODULE_MANAGE_URL', ''), os.environ.get('STERAK_MODULE_PROJECT_CREDENTIAL', ''))


def desktop():
    return bool(getattr(settings, 'STERAK_DESKTOP_MODE', False))


def cached():
    if desktop():
        from desktop6c.models import DesktopLink
        link = DesktopLink.objects.first()
        state = StockState.objects.filter(pk=1).first()
        if not link or not state or state.installation != link.web_instance_id:
            return None
    else:
        project, public, _, _ = config()
        if not project or not public:
            return None
    record = ModuleAuthorization.objects.filter(pk=1).first()
    if record and not desktop() and (record.project != project or record.public_key != public):
        return None
    return record


def allowed(permission, *, now=None):
    record = cached()
    if not record:
        return False
    now = int(time.time()) if now is None else int(now)
    module = {'stock': STOCK, 'whatsapp': WHATSAPP, 'qr': QR,
              'carta': CARTA, 'pedidos': PEDIDOS, 'suppliers': SUPPLIERS}.get(permission.split('.')[0], POS)
    online = module in (WHATSAPP, QR, PEDIDOS)
    if online and (desktop() or not record.online):
        return False
    try:
        payload = verify(record.document, record.public_key, record.project, now)
        rights = payload['modules'][module]
        deadline = rights['online_until'] if online else rights['offline_until']
        return payload['issued_at'] <= now < deadline and rights['enabled'] and permission in rights['permissions']
    except (InvalidAuthorization, KeyError, TypeError):
        return False


def operational_access(request):
    # #PLAN_COMERCIAL · una sola lectura firmada por solicitud.
    if hasattr(request, '_sterak_access'):
        return request._sterak_access
    managed = bool(config()[0]) if not desktop() else ModuleAuthorization.objects.filter(pk=1).exclude(project='').exists()
    controlled = managed
    salon = carta = not managed
    if managed:
        if not desktop():
            # #PLAN_EN_VIVO ? el plazo firmado conserva su funci?n offline.
            # Una visita al panel comprueba cambios incluso con una copia v?lida.
            interactive = request.session.get('dashboard_auth') or request.user.is_authenticated
            interval = 2 if interactive else 30
            key = 'sterak-modules-dashboard-refresh' if interactive else 'sterak-modules-public-refresh'
            if cache.add(key, 1, timeout=interval):
                refresh_web(max_age=interval)
        record = cached()
        if record:
            try:
                payload = verify(record.document, record.public_key, record.project)
                controlled = payload.get('plan_controlled', False)
                salon = not controlled or allowed('salon.use')
                carta = not controlled or allowed('carta.use')
            except (InvalidAuthorization, KeyError, TypeError):
                pass
    # #PLAN_COMERCIAL · Salón incluye pedidos. Carta sola permite consultar y editar.
    pedidos = carta and (salon or allowed('pedidos.use'))
    request._sterak_access = {'sterak_plan_controlled': controlled, 'sterak_salon': salon, 'sterak_pedidos': pedidos,
                              'sterak_carta': carta, 'sterak_qr': salon and allowed('qr.mesa')}
    return request._sterak_access


def permissions(request):
    match = request.resolver_match
    dashboard = request.session.get('dashboard_auth')
    internal = match and match.url_name in ('panel_control', 'plan_revision', 'salon', 'caja_foodtruck', 'caja_mostrador')
    owner = match and match.namespace == 'gestion' and request.user.is_authenticated and request.user.is_superuser
    plan_owner = (match and match.namespace == 'sterak_modules' and match.url_name == 'my_plan'
                  and request.user.is_active and request.user.is_superuser)
    support = bool(not desktop() and (owner or plan_owner or (dashboard and internal)) and all(config()))
    owner = owner or bool(match and match.namespace == 'marca' and request.user.is_authenticated and request.user.is_superuser)
    if not dashboard and not owner:
        return {'sterak_support_enabled': support}
    access = operational_access(request)
    if not dashboard:
        return {**access, 'sterak_support_enabled': support}
    remote_whatsapp = False
    if desktop():
        record = cached()
        if record:
            try:
                rights = verify(record.document, record.public_key, record.project)['modules'][WHATSAPP]
                remote_whatsapp = rights['enabled'] and 'whatsapp.send' in rights['permissions'] and int(time.time()) < rights['online_until']
            except (InvalidAuthorization, KeyError, TypeError):
                pass
    result = {**access, 'sterak_support_enabled': support, 'sterak_stock_enabled': allowed('stock.read'),
              'sterak_suppliers_enabled': allowed('suppliers.use') or allowed('stock.suppliers'),
              'sterak_whatsapp_enabled': allowed('whatsapp.send'), 'sterak_whatsapp_web_link': remote_whatsapp}
    if not desktop() and all(config()):
        keys = ('sterak_plan_controlled', 'sterak_salon', 'sterak_carta', 'sterak_pedidos', 'sterak_qr',
                'sterak_stock_enabled', 'sterak_suppliers_enabled', 'sterak_whatsapp_enabled')
        result['sterak_plan_revision'] = ''.join('1' if result[key] else '0' for key in keys)
    return result


def manage_request(method, path, *, body=None, key=None):
    project, public, base, credential = config()
    parsed = urlsplit(base)
    if not (project and public and credential and parsed.scheme == 'https' and parsed.hostname
            and not parsed.username and not parsed.password and parsed.path in ('', '/') and not parsed.query and not parsed.fragment):
        raise ValueError('Configuración de Manage incompleta.')
    headers = {'Authorization': 'Bearer ' + credential, 'Accept': 'application/json'}
    if key:
        headers['Idempotency-Key'] = key
    with requests.request(method, base.rstrip('/') + '/api/sterak/v1/' + path, json=body,
                          headers=headers, timeout=(2, 4), allow_redirects=False, stream=True) as response:
        data = bytearray()
        for chunk in response.iter_content(16384):
            data.extend(chunk)
            if len(data) > 1024 * 1024:
                raise ValueError('Respuesta de Manage demasiado grande.')
        import json
        try:
            document = json.loads(data.decode('utf-8'))
        except (ValueError, UnicodeError):
            if response.status_code in (200, 202):
                raise
            document = {}
        return response.status_code, document


@transaction.atomic
def save_snapshot(project, public, document, *, online):
    if document:
        payload = verify(document, public, project)
        current = ModuleAuthorization.objects.select_for_update().filter(pk=1).first()
        if current and current.project == project and current.public_key == public and current.document:
            try:
                old = verify(current.document, public, project)
            except InvalidAuthorization:
                old = None
            if old and payload['issued_at'] < old['issued_at']:
                raise InvalidAuthorization('Autorización anterior a la guardada.')
    ModuleAuthorization.objects.update_or_create(pk=1, defaults={'project': project, 'public_key': public,
                                                                  'document': document, 'online': online})


def refresh_web(*, force=False, max_age=None):
    if desktop():
        return
    project, public, base, credential = config()
    if not all((project, public, base, credential)):
        return
    prior = cached()
    if not force and prior and prior.online:
        try:
            payload = verify(prior.document, public, project)
            deadline = payload['refresh_after']
            if max_age is not None:
                deadline = min(deadline, payload['issued_at'] + max_age)
            if deadline > int(time.time()):
                return
        except InvalidAuthorization:
            pass
    try:
        status, document = manage_request('GET', 'modules/')
        if status in (401, 403):
            save_snapshot(project, public, {}, online=False)
        elif status == 200:
            save_snapshot(project, public, document, online=True)
        else:
            ModuleAuthorization.objects.filter(pk=1).update(online=False)
    except (requests.RequestException, ValueError):
        ModuleAuthorization.objects.filter(pk=1).update(online=False)
        LOG.info('Autorizaciones comerciales pendientes de sincronización.')


def apply_desktop_snapshot(data, link):
    from .stock import lock_state
    from uuid import UUID
    with transaction.atomic():
        state = lock_state()
        if UUID(data['installation']) != link.web_instance_id or (state.installation and state.installation != link.web_instance_id):
            raise ValueError('El inventario pertenece a otra instalación.')
        state.installation = link.web_instance_id
        state.save(update_fields=['installation'])
        project, public = data['project'], data['public_key']
        previous = ModuleAuthorization.objects.filter(pk=1).first()
        if previous and previous.project and (previous.project != project or previous.public_key != public):
            raise ValueError('Cambió la identidad de autorización. Revisá el vínculo.')
        if project and public:
            save_snapshot(project, public, data['document'], online=False)
        else:
            ModuleAuthorization.objects.filter(pk=1).update(document={}, online=False)
