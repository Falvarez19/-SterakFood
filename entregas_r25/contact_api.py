"""Explicitly authorized registered devices; no browser lookup or public writes."""
import json
import os
import uuid
from django.conf import settings
from django.db import connection, transaction, DatabaseError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from desktop6c.api import _authenticate
from desktop6c.models import DesktopRegisteredDevice, WebInstallation
from .models import Contacto
from .contact_sync import snapshot, replace, validate_key, validate_value


def reply(data, status=200):
    result = JsonResponse(data, status=status)
    result['Cache-Control'] = 'private, no-store'
    result['X-Content-Type-Options'] = 'nosniff'
    return result


def authorize(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or connection.vendor != 'postgresql':
        return None
    try:
        uid = uuid.UUID(request.headers.get('X-Sterak-Device', ''))
        inst = uuid.UUID(request.headers.get('X-Sterak-Installation', ''))
        allowed = {uuid.UUID(x.strip()) for x in os.environ.get('STERAK_CONTACT_R25_DEVICES', '').split(',') if x.strip()}
    except (ValueError, TypeError):
        return None
    if uid not in allowed:
        return None
    token = _authenticate(request)
    if not token or not WebInstallation.objects.filter(pk=1, instance_id=inst).exists():
        return None
    if not DesktopRegisteredDevice.objects.filter(token=token, device_uid=uid, installation_id=inst, revoked_at__isnull=True).exists():
        return None
    return inst


def lock_contacts():
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout = '5s'")
        cursor.execute('LOCK TABLE ' + connection.ops.quote_name(Contacto._meta.db_table) + ' IN SHARE ROW EXCLUSIVE MODE')


@csrf_exempt
@never_cache
@require_POST
def contacts(request):
    inst = authorize(request)
    if inst is None:
        return reply({'error': 'Equipo no autorizado'}, 403)
    try:
        if request.content_type != 'application/json' or not 0 < int(request.META.get('CONTENT_LENGTH', '0')) <= 8192:
            return reply({'error': 'Solicitud inválida'}, 400)
        body = json.loads(request.body)
        if not isinstance(body, dict) or type(body.get('schema')) is not int or body['schema'] != 1:
            raise ValueError
        envelope = {'schema': 1, 'installation': str(inst)}
        if body == {'schema': 1, 'action': 'snapshot'}:
            return reply({**envelope, 'rows': snapshot()})
        if set(body) != {'schema', 'action', 'phone', 'expected', 'value'} or body['action'] != 'put':
            raise ValueError
        key = validate_key(body['phone'])
        value = validate_value(body['value'])
        expected = body['expected']
        if expected is not None:
            validate_value(expected)
        with transaction.atomic():
            lock_contacts()
            if not replace(key, expected, value):
                return reply({'error': 'Conflicto de agenda'}, 409)
        return reply({**envelope, 'accepted': True})
    except (ValueError, TypeError, UnicodeError, KeyError):
        return reply({'error': 'Datos de agenda inválidos o límite excedido'}, 400)
    except DatabaseError:
        return reply({'error': 'Agenda ocupada; reintentar'}, 503)
