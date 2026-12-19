"""6F.12E PILOTO: API web para pasar comandas Desktop<->Neon.

Comparte las comandas y confirma si el equipo vinculado usa el cobro central.
"""
from __future__ import annotations
import json
from uuid import UUID
from django.conf import settings
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from desktop6c.api import _authenticate, _denied
from desktop6c.models import WebInstallation, DesktopRegisteredDevice
from pedidos.models import OperacionCobroSalon
from .models import WebSharedSalon, Desktop6f12ManagedDevice, Desktop6f12MesaMirror
from .web_shared_salon_6f12d import ConflictoWeb, _validar_cuentas


def disponible():
    return (not getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_WEB_MESAS_COMPARTIDAS', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)
            and connection.vendor == 'postgresql')


def responder(obj, status=200):
    r = JsonResponse(obj, status=status, json_dumps_params={'ensure_ascii': False})
    r['Cache-Control'] = 'private, no-store'
    r['X-Content-Type-Options'] = 'nosniff'
    return r


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def api(request):
    if not disponible():
        return responder({'status': 'error', 'mensaje': '6F.12E desactivado'}, 404)
    token = _authenticate(request)
    if token is None:
        return _denied()
    # Identidad provista por una PC ya vinculada; el token NO se expone en la respuesta.
    try:
        ident = UUID(request.headers.get('X-Sterak-Device', ''))
        instalacion = UUID(request.headers.get('X-Sterak-Installation', ''))
    except (TypeError, ValueError, AttributeError):
        return responder({'status': 'error', 'mensaje': 'Identidad de equipo inválida'}, 400)
    web, _ = WebInstallation.objects.get_or_create(pk=1)
    if instalacion != web.instance_id:
        return responder({'status': 'error', 'mensaje': 'Equipo vinculado a otro restaurante'}, 409)
    registro = DesktopRegisteredDevice.objects.filter(token=token).first()
    if registro and (registro.device_uid != ident or registro.installation_id != instalacion
                     or registro.revoked_at is not None):
        return responder({'status': 'error', 'mensaje': 'Credencial del equipo revocada o incompatible'}, 403)
    # R6 legada: el token continúa protegido por SHA256, y se restringe al mismo restaurante.
    device, _ = Desktop6f12ManagedDevice.objects.get_or_create(
        device_id=ident,
        defaults={'installation_id': instalacion, 'token_label': token.label})
    if device.installation_id != instalacion:
        return responder({'status': 'error', 'mensaje': 'Identidad existente de otro restaurante'}, 409)
    # No permitir reasignar otra credencial a un mismo ID de equipo.
    if device.token_label != token.label:
        return responder({'status': 'error', 'mensaje': 'Credencial del equipo cambió; revincular'}, 403)
    ahora = timezone.now()
    datos_equipo = {'last_seen_at': ahora}
    modo_cobro = request.headers.get('X-Sterak-Cobro-Central')
    if modo_cobro in ('0', '1'):
        datos_equipo['cobro_central_verificado'] = ahora if modo_cobro == '1' and registro else None
    Desktop6f12ManagedDevice.objects.filter(pk=device.pk).update(**datos_equipo)

    if request.method == 'GET':
        current = WebSharedSalon.objects.filter(pk=1).first()
        # Only authenticated device's recent completed sales, no tickets, tokens,
        # personal data or other device's bill content. Old records lack hash.
        cierres = []
        for item in OperacionCobroSalon.objects.order_by('-fecha')[:120]:
            ack = item.respuesta if isinstance(item.respuesta, dict) else {}
            if (ack.get('contabilizado_en_neon') is True and
                    ack.get('device_id') == str(ident) and
                    isinstance(ack.get('cuenta_hash'), str) and
                    len(ack['cuenta_hash']) == 64 and
                    type(ack.get('web_shared_version')) is int):
                cierres.append({'mesa': str(item.mesa), 'cuenta_hash': ack['cuenta_hash'],
                                'version': ack['web_shared_version'],
                                **({'cuenta_id': str(item.cuenta_pos_id), 'operacion_id': item.pk,
                                    'contingencia': True} if ack.get('contingencia_web') and item.cuenta_pos_id else {})})
        solicitudes = []
        cobros = []
        if registro and device.activated:
            from pedidos.anulaciones_remotas import pendientes_equipo
            solicitudes = pendientes_equipo(instalacion, ident)
            from pedidos.cobros_remotos import pendientes_equipo as cobros_pendientes
            cobros = cobros_pendientes(instalacion, ident)
            from .models import SolicitudAnulacionSalon
            anulaciones = SolicitudAnulacionSalon.objects.filter(
                installation_id=instalacion, device_id=ident, estado='confirmada',
            ).order_by('-creada')[:120]
            cierres = [{'mesa': a.mesa, 'cuenta_hash': a.cuenta_hash, 'version': a.version_resultado,
                        **({'cuenta_id': str(a.cuenta_id), 'contingencia': True}
                           if a.observacion.startswith('Cierre web de contingencia.') else {})}
                       for a in anulaciones] + cierres
        return responder({'status': 'ok', 'version': current.version if current else 0,
                          'cuentas': current.datos if current else {},
                          'cierres_confirmados': cierres[:120],
                          'solicitudes_anulacion': solicitudes,
                          'solicitudes_cobro': cobros,
                          'installation_id': str(web.instance_id)})
    if len(request.body) > 800_000:
        return responder({'status': 'error', 'mensaje': 'Estado demasiado grande'}, 413)
    try:
        body = json.loads(request.body.decode('utf-8'))
        if body.get('schema') != 1 or type(body.get('expected_version')) is not int:
            raise ValueError('Versión o protocolo inválido')
        version = body['expected_version']
        if not 0 <= version < 2**63 - 1:
            raise ValueError('Versión inválida')
        cuentas = _validar_cuentas(body['cuentas'])
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        return responder({'status': 'error', 'mensaje': str(exc)[:160]}, 400)
    with transaction.atomic():
        # Same lock as legacy receiver: cannot retire a snapshot concurrently
        # with a late legacy upload.
        WebInstallation.objects.select_for_update().get(pk=web.pk)
        device = Desktop6f12ManagedDevice.objects.select_for_update().get(pk=ident)
        shared, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
        # R17.4.2: first enrollment is read-only with respect to the central
        # occupied accounts. Never implicitly import or discard a legacy bill.
        if not device.activated:
            propio = Desktop6f12MesaMirror.objects.filter(
                installation_id=instalacion, device_id=ident).first()
            if propio and propio.snapshot:
                return responder({'status': 'conflicto', 'mensaje':
                    'Incorporación bloqueada: quedan mesas en la réplica antigua de este equipo.'}, 409)
            try:
                from .bidirectional_client_6f12e import _ocupadas
                if _ocupadas(cuentas) != _ocupadas(shared.datos or {}):
                    return responder({'status': 'conflicto', 'mensaje':
                        'Incorporación bloqueada: no se permite modificar cuentas centrales en la primera conciliación.'}, 409)
            except (ValueError, RuntimeError, TypeError):
                return responder({'status': 'conflicto', 'mensaje':
                    'Incorporación bloqueada: revisar las cuentas centrales antes de conciliar.'}, 409)
            if shared.version != version:
                return responder({'status': 'conflicto', 'mensaje':
                    'Neon cambió durante la incorporación; volver a consultar.'}, 409)
            Desktop6f12ManagedDevice.objects.filter(pk=device.pk).update(activated=True)
            return responder({'status': 'ok', 'version': shared.version})
        # Un espejo LEGADO de otra caja ocupando la misma mesa impide aceptar
        # su importación como si perteneciera a esta PC.
        ajenos = Desktop6f12MesaMirror.objects.exclude(device_id=ident).filter(installation_id=instalacion)
        activos = set(Desktop6f12ManagedDevice.objects.filter(activated=True).values_list('device_id', flat=True))
        for espejo in ajenos:
            if espejo.device_id in activos:
                continue
            for num, cuenta in espejo.snapshot.items():
                if num in cuentas and cuenta.get('items') and cuentas[num].get('items'):
                    return responder({'status': 'conflicto', 'mensaje':
                        'La mesa ' + num + ' está abierta en otra caja no incorporada al piloto'}, 409)
        if shared.version != version:
            # Reintento ante pérdida del acuse: NO duplicar operación ni incremento.
            if shared.datos == cuentas:
                Desktop6f12ManagedDevice.objects.filter(pk=device.pk).update(activated=True)
                return responder({'status': 'ok', 'version': shared.version, 'duplicado': True})
            return responder({'status': 'conflicto', 'mensaje':
                             'Neon cambió mientras Desktop sincronizaba; se conservaron ambas copias.'}, 409)
        if shared.datos != cuentas:
            from pedidos.anulaciones_remotas import validar_cambio_cuentas
            try:
                validar_cambio_cuentas(shared.datos, cuentas)
            except ConflictoWeb as exc:
                return responder({'status': 'conflicto', 'mensaje': str(exc)}, 409)
            shared.datos = cuentas
            shared.version += 1
            shared.save(update_fields=['datos', 'version', 'modificado'])
        Desktop6f12ManagedDevice.objects.filter(pk=device.pk).update(activated=True)
        return responder({'status': 'ok', 'version': shared.version})
