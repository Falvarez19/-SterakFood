"""SterakFood R5.2: GET idempotencia desde un equipo previamente vinculado.

Solo consulta acuses de cobros completos ya persistidos. Nunca crea ventas.
El mismo UUID sirve para recuperar un POST confirmado cuyo HTTP 200 se perdió.
"""
from __future__ import annotations

from uuid import UUID

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from desktop6c.api import _authenticate, _denied
from desktop6e.cobros_6f12f import _identidad, RechazoCobro
from pedidos.models import OperacionCobroSalon


def _res(data, status=200):
    obj = JsonResponse(data, status=status)
    obj['Cache-Control'] = 'private, no-store'
    obj['X-Content-Type-Options'] = 'nosniff'
    return obj


@never_cache
@require_GET
def estado_cobro_desktop_api_r52(request, operacion_id):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _res({'status': 'error', 'mensaje': 'Solo en servidor central.'}, 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _identidad(request, token)
    except RechazoCobro as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, exc.status)
    if connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'No se ha confirmado PostgreSQL.'}, 503)
    # El path UUID se valida en la URL, el modelo conserva el valor canónico.
    uid = str(UUID(str(operacion_id)))
    operacion = (OperacionCobroSalon.objects
                 .filter(operacion_id=uid).values('respuesta').first())
    if not operacion or not isinstance(operacion.get('respuesta'), dict):
        return _res({'status': 'ok', 'confirmado': False})
    ack = operacion['respuesta']
    if (ack.get('status') != 'ok' or ack.get('operacion_id') != uid or
            ack.get('contabilizado_en_neon') is not True):
        return _res({'status': 'ok', 'confirmado': False})
    return _res({'status': 'ok', 'confirmado': True, 'cobro': ack})
