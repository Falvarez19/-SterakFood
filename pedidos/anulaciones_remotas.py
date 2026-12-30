"""Requests to close an unpaid table in its authoritative Desktop cash register."""
import json
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desktop6c.api import _authenticate
from desktop6c.models import DesktopRegisteredDevice, WebInstallation
from desktop6e.cobros_6f12f import RechazoCobro, _identidad as _identidad_gestionada
from desktop6e.models import Desktop6f12ManagedDevice, SolicitudAnulacionSalon, WebSharedSalon
from desktop6e.protocol import sha
from desktop6e.web_shared_salon_6f12d import ConflictoWeb, activo
from .models import AnulacionSalon, RespaldoMesasLocal

PENDIENTES = ('pendiente', 'procesando')
PLAZO_SOLICITUD = timedelta(hours=24)


def huella_cuenta(mesa, cuenta, producto_map=None, equipo_local=None):
    from desktop6e.bidirectional_client_6f12e import _ocupadas

    try:
        normalizada = _ocupadas({mesa: cuenta}, producto_map)[mesa]
    except (KeyError, RuntimeError, TypeError, ValueError) as exc:
        raise ValueError('No se pudo verificar la cuenta exacta. Revisá las mesas y el catálogo.') from exc
    if equipo_local and not normalizada.get('_sf12e_device'):
        normalizada['_sf12e_device'] = str(equipo_local)
    return sha(normalizada)


def _ahora():
    return timezone.now()


def activas():
    return SolicitudAnulacionSalon.objects.filter(
        Q(estado='procesando') | Q(estado='pendiente', vence__gt=_ahora())
    )


def _estado(solicitud):
    esperando_conexion = solicitud.estado == 'pendiente' and not Desktop6f12ManagedDevice.objects.filter(
        pk=solicitud.device_id, installation_id=solicitud.installation_id,
        activated=True, last_seen_at__gte=_ahora() - timedelta(seconds=90),
    ).exists()
    mensaje = solicitud.observacion or 'La solicitud finalizó.'
    if solicitud.estado == 'pendiente':
        mensaje = ('Anulación pendiente de conexión con ' + solicitud.caja + '.'
                   if esperando_conexion else 'Solicitud enviada a ' + solicitud.caja + '. Esperando confirmación.')
    elif solicitud.estado == 'procesando':
        mensaje = 'La caja ' + solicitud.caja + ' está verificando la cuenta.'
    return {
        'status': 'ok' if solicitud.estado == 'confirmada' else solicitud.estado,
        'solicitud_id': str(solicitud.pk),
        'caja': solicitud.caja,
        'mensaje': mensaje,
        'esperando_conexion': esperando_conexion,
        'retirable': solicitud.estado == 'pendiente',
        'vence': solicitud.vence.isoformat(),
        'version': solicitud.version_resultado,
    }


def _vencer(solicitud):
    if solicitud.estado == 'pendiente' and solicitud.vence <= _ahora():
        solicitud.estado = 'vencida'
        solicitud.observacion = ('La solicitud venció sin confirmación de ' + solicitud.caja +
                                 '. Revisá la mesa antes de solicitarla de nuevo.')
        solicitud.save(update_fields=['estado', 'observacion'])


def solicitud_actual(cuenta_id):
    return activas().filter(cuenta_id=cuenta_id).order_by('-creada').first()


def retirar_pendiente(solicitud):
    _vencer(solicitud)
    if solicitud.estado == 'procesando':
        return JsonResponse({'status': 'error', 'mensaje':
            'La caja ya está verificando esta cuenta. Esperá su confirmación.'}, status=409)
    if solicitud.estado == 'pendiente':
        solicitud.estado = 'retirada'
        solicitud.observacion = 'Solicitud retirada desde el POS.'
        solicitud.save(update_fields=['estado', 'observacion'])
    return JsonResponse(_estado(solicitud))


def estado_grilla():
    return {s.mesa: {'cuenta_id': str(s.cuenta_id), 'solicitud_id': str(s.pk), 'estado': s.estado}
            for s in activas()}


def cajas_desconectadas(cuentas):
    titulares = {c['_sf12e_device'] for c in cuentas.values()
                 if isinstance(c.get('_sf12e_device'), str) and c['_sf12e_device']}
    if not titulares:
        return {}
    instalacion = WebInstallation.objects.filter(pk=1).values_list('instance_id', flat=True).first()
    conectados = set(str(uid) for uid in Desktop6f12ManagedDevice.objects.filter(
        installation_id=instalacion, activated=True, last_seen_at__gte=_ahora()-timedelta(seconds=90),
    ).values_list('device_id', flat=True))
    return {str(r.device_uid): r.label for r in DesktopRegisteredDevice.objects.filter(
        installation_id=instalacion,
    ) if str(r.device_uid) in titulares and str(r.device_uid) not in conectados}


def verificar_contingencia(mesa, cuenta_id, cuenta, *, operacion_id=None):
    """Only a specifically confirmed unpaid account from a disconnected known register."""
    if not (getattr(settings, 'STERAK_COBRO_CRUZADO_WEB', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        raise ValueError('La operación entre cajas está deshabilitada.')
    if cuenta.get('pos_id') != str(cuenta_id) or not cuenta.get('_sf12e_device'):
        raise ValueError('La cuenta cambió de titular. Revisá la mesa.')
    if cuenta['_sf12e_device'] not in cajas_desconectadas({mesa: cuenta}):
        raise ValueError('La caja volvió a conectarse o no se reconoce su identidad. Actualizá y usá el cierre habitual.')
    if any(i.get('origen') == 'web' or i.get('pedido_id') or i.get('detalle_id') for i in cuenta['items']):
        raise ValueError('La mesa contiene pedidos web que requieren conciliación de sus pagos.')
    from .anulaciones_salon import _verificar_cobros
    _verificar_cobros(cuenta_id, mesa, cuenta, operacion_id=operacion_id)
    from .cobros_remotos import validar_cierre
    validar_cierre(cuenta_id)
    solicitud = activas().select_for_update().filter(cuenta_id=cuenta_id).first()
    if solicitud and solicitud.estado == 'procesando':
        raise ValueError('La caja ya tomó la solicitud. Esperá su confirmación.')
    return solicitud


def registrar_anulacion_contingencia(registro, mesa, cuenta_id, cuenta, operador, solicitud):
    """Central audit and exact close acknowledgement for the disconnected register."""
    if solicitud is None:
        instalacion = WebInstallation.objects.get(pk=1).instance_id
        equipo = UUID(cuenta['_sf12e_device'])
        etiqueta = DesktopRegisteredDevice.objects.filter(
            installation_id=instalacion, device_uid=equipo,
        ).values_list('label', flat=True).first() or 'Caja de origen'
        solicitud = SolicitudAnulacionSalon.objects.create(
            cuenta_id=cuenta_id, mesa=mesa, device_id=equipo, installation_id=instalacion,
            cuenta_hash=huella_cuenta(mesa, cuenta), operador=operador, caja=etiqueta,
            vence=_ahora() + PLAZO_SOLICITUD, estado='confirmada',
        )
    solicitud.estado = 'confirmada'
    solicitud.operador = operador
    solicitud.cuenta_hash = huella_cuenta(mesa, cuenta)
    solicitud.version_resultado = registro.version
    solicitud.observacion = 'Cierre web de contingencia. El operador verificó la cuenta y el cese de uso de la caja de origen.'
    solicitud.save(update_fields=['estado','operador','cuenta_hash','version_resultado','observacion'])


def solicitar(registro, mesa, cuenta_id, cuenta, operador):
    """Caller already holds the shared salon and sale locks."""
    if not (getattr(settings, 'STERAK_COBRO_CRUZADO_WEB', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        raise ValueError('La operación entre cajas está deshabilitada.')
    if any(i.get('origen') == 'web' or i.get('pedido_id') or i.get('detalle_id') for i in cuenta['items']):
        raise ValueError('La mesa tiene pedidos de la carta web. Revisalos antes de solicitar la anulación.')
    try:
        equipo = UUID(cuenta['_sf12e_device'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('La mesa no tiene una caja de origen identificable.')
    instalacion = WebInstallation.objects.get(pk=1).instance_id
    registro_equipo = DesktopRegisteredDevice.objects.filter(
        device_uid=equipo, installation_id=instalacion, revoked_at__isnull=True, token__active=True,
    ).first()
    terminal = Desktop6f12ManagedDevice.objects.filter(
        device_id=equipo, installation_id=instalacion, activated=True,
    ).first()
    if not registro_equipo or not terminal:
        raise ValueError('La caja de origen no está vinculada. Revisá su vínculo en Mi negocio.')
    for anterior in SolicitudAnulacionSalon.objects.select_for_update().filter(cuenta_id=cuenta_id, estado__in=PENDIENTES):
        _vencer(anterior)
        if anterior.estado in PENDIENTES:
            return _estado(anterior)
    solicitud = SolicitudAnulacionSalon.objects.create(
        cuenta_id=cuenta_id, mesa=mesa, device_id=equipo, installation_id=instalacion,
        cuenta_hash=huella_cuenta(mesa, cuenta), operador=operador, caja=registro_equipo.label,
        vence=_ahora() + PLAZO_SOLICITUD,
    )
    return _estado(solicitud)


def validar_cierre_pendiente(cuenta_id):
    solicitud = solicitud_actual(cuenta_id)
    if solicitud:
        raise ValueError('La cuenta tiene una solicitud de anulación pendiente en ' + solicitud.caja + '.')


def validar_cambio_cuentas(actuales, nuevas):
    """A pending request freezes its exact central bill, not unrelated tables."""
    ids = []
    for cuenta in nuevas.values():
        if not cuenta.get('items') or not cuenta.get('pos_id'):
            continue
        try:
            ids.append(UUID(cuenta['pos_id']))
        except (ValueError, TypeError):
            continue
    from .cobros_remotos import validar_snapshot
    from sterak_modules.qr_mesas import proteger
    proteger(actuales, nuevas)
    validar_snapshot(actuales, nuevas)
    from .models import OperacionCobroSalon
    if OperacionCobroSalon.objects.filter(
        cuenta_pos_id__in=ids, respuesta__status='ok',
    ).filter(Q(respuesta__parcial=False) | Q(respuesta__parcial__isnull=True)).exists():
        raise ConflictoWeb('Una cuenta ya fue cobrada. Actualizá las mesas antes de seguir.')
    if AnulacionSalon.objects.filter(pk__in=ids).exists():
        raise ConflictoWeb('Una cuenta ya fue anulada. Actualizá las mesas antes de seguir.')
    for solicitud in activas():
        anterior = actuales.get(solicitud.mesa)
        if not anterior or anterior.get('pos_id') != str(solicitud.cuenta_id):
            continue
        nuevo = nuevas.get(solicitud.mesa)
        try:
            coincide = bool(nuevo and nuevo.get('items') and
                            huella_cuenta(solicitud.mesa, nuevo) == solicitud.cuenta_hash)
        except ValueError:
            coincide = False
        if not coincide:
            raise ConflictoWeb('La mesa ' + solicitud.mesa + ' tiene una solicitud de anulación en curso.')


def pendientes_equipo(instalacion, equipo):
    return [
        {'id': str(s.pk), 'mesa': s.mesa, 'cuenta_id': str(s.cuenta_id), 'cuenta_hash': s.cuenta_hash,
         'operador': s.operador, 'estado': s.estado}
        for s in activas().filter(installation_id=instalacion, device_id=equipo).order_by('creada')[:8]
    ]


def _identidad(request):
    token = _authenticate(request)
    if not token:
        raise RechazoCobro('Credencial de caja inválida.', 403)
    return _identidad_gestionada(request, token)


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def api_equipo(request, solicitud_id):
    if not activo() or not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        return JsonResponse({'status': 'error', 'mensaje': 'Mesas compartidas no habilitadas.'}, status=404)
    try:
        instalacion, equipo = _identidad(request)
        from .anulaciones_salon import _bloquear_pos, _verificar_cobros, guardar_evento
        with transaction.atomic():
            registro = WebSharedSalon.objects.select_for_update().get(pk=1)
            _bloquear_pos()
            solicitud = SolicitudAnulacionSalon.objects.select_for_update().filter(
                pk=solicitud_id, installation_id=instalacion,
            ).first()
            if solicitud is None:
                return JsonResponse({'status': 'error', 'mensaje': 'Solicitud desconocida.'}, status=404)
            if request.method == 'GET':
                _vencer(solicitud)
                return JsonResponse(_estado(solicitud))
            if len(request.body) > 48 * 1024:
                raise ValueError('Solicitud demasiado grande.')
            datos = json.loads(request.body)
            if not isinstance(datos, dict):
                raise ValueError('Acción inválida.')
            accion = datos.get('accion')
            if accion == 'retirar':
                return retirar_pendiente(solicitud)
            if solicitud.device_id != equipo:
                return JsonResponse({'status': 'error', 'mensaje': 'Solicitud de otra caja.'}, status=403)
            _vencer(solicitud)
            if solicitud.estado not in PENDIENTES:
                return JsonResponse(_estado(solicitud))
            cuenta = registro.datos.get(solicitud.mesa)
            if accion == 'rechazar':
                if solicitud.estado != 'procesando':
                    raise ValueError('La caja todavía no recibió la solicitud.')
                solicitud.estado = 'rechazada'
                solicitud.observacion = str(datos.get('motivo') or 'La caja de origen rechazó la operación.')[:240]
                solicitud.save(update_fields=['estado', 'observacion'])
                return JsonResponse(_estado(solicitud))
            try:
                if (not cuenta or cuenta.get('pos_id') != str(solicitud.cuenta_id)
                        or huella_cuenta(solicitud.mesa, cuenta) != solicitud.cuenta_hash):
                    raise ValueError('La mesa cambió mientras se resolvía la solicitud.')
                _verificar_cobros(solicitud.cuenta_id, solicitud.mesa, cuenta)
            except ValueError as exc:
                if accion != 'tomar' or solicitud.estado != 'pendiente':
                    raise
                solicitud.estado = 'rechazada'
                solicitud.observacion = str(exc)[:240]
                solicitud.save(update_fields=['estado', 'observacion'])
                return JsonResponse(_estado(solicitud))
            if accion == 'tomar':
                if solicitud.estado == 'pendiente':
                    solicitud.estado = 'procesando'
                    solicitud.save(update_fields=['estado'])
                return JsonResponse(_estado(solicitud))
            if accion != 'confirmar' or solicitud.estado != 'procesando':
                raise ValueError('Operación de anulación inválida.')
            anulacion = datos['anulacion']
            if (datos.get('cuenta_hash') != solicitud.cuenta_hash
                    or anulacion.get('cuenta_id') != str(solicitud.cuenta_id)
                    or anulacion.get('mesa') != solicitud.mesa):
                raise ValueError('La respuesta de la caja corresponde a otra cuenta.')
            # Desktop product IDs are local; compare the commercially relevant
            # lines independently from IDs before accepting its durable record.
            def huella_comercial(items):
                return sorted((i['nombre'], int(i['cantidad']), Decimal(str(i['precio']))) for i in items)
            if huella_comercial(anulacion['items']) != huella_comercial(cuenta['items']):
                raise ValueError('Los consumos confirmados no coinciden con la mesa solicitada.')
            guardar_evento(anulacion)
            registro.datos.pop(solicitud.mesa, None)
            registro.version += 1
            registro.save(update_fields=['datos', 'version', 'modificado'])
            solicitud.estado = 'confirmada'
            solicitud.version_resultado = registro.version
            solicitud.observacion = 'Anulación confirmada por ' + solicitud.caja + '.'
            solicitud.save(update_fields=['estado', 'version_resultado', 'observacion'])
            return JsonResponse(_estado(solicitud))
    except RechazoCobro as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)}, status=exc.status)
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)[:240]}, status=409)


@never_cache
@require_http_methods(['GET', 'POST'])
def estado_web(request, solicitud_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Iniciá sesión en el POS.'}, status=403)
    if request.method == 'POST':
        try:
            if len(request.body) > 8192 or json.loads(request.body).get('accion') != 'retirar':
                raise ValueError('Acción inválida.')
        except (ValueError, AttributeError):
            return JsonResponse({'status': 'error', 'mensaje': 'Acción inválida.'}, status=400)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        from desktop6e.cobros_online_r52 import _conexion
        try:
            base, _, _, headers = _conexion()
            url = base + '/desktop/api/v1/anulaciones-salon/solicitud/' + str(solicitud_id) + '/'
            if request.method == 'POST':
                consulta = requests.post(url, headers=headers, json={'accion': 'retirar'},
                                         timeout=(4, 10), allow_redirects=False)
            else:
                consulta = requests.get(url, headers=headers, timeout=(4, 10), allow_redirects=False)
            with consulta as resp:
                return JsonResponse(resp.json(), status=resp.status_code)
        except (OSError, ValueError, requests.RequestException):
            return JsonResponse({'status': 'error', 'mensaje': 'No se pudo consultar la caja de origen.'}, status=503)
    with transaction.atomic():
        solicitud = SolicitudAnulacionSalon.objects.select_for_update().filter(pk=solicitud_id).first()
        if not solicitud:
            return JsonResponse({'status': 'error', 'mensaje': 'Solicitud desconocida.'}, status=404)
        if request.method == 'POST':
            return retirar_pendiente(solicitud)
        _vencer(solicitud)
        return JsonResponse(_estado(solicitud))


def procesar_en_desktop(base, token, headers, solicitudes, local_to_remote, equipo):
    """Apply one authorized request atomically in the owner's SQLite.

    The durable local cancellation can be acknowledged again after a dropped
    connection. No local payment or different bill is discarded.
    """
    if not solicitudes:
        return False
    solicitud = solicitudes[0]
    url = base + '/desktop/api/v1/anulaciones-salon/solicitud/' + solicitud['id'] + '/'
    headers = {'Authorization': 'Bearer ' + token, **headers}

    def enviar(datos):
        with requests.post(url, json=datos, headers=headers, timeout=(4, 12), allow_redirects=False) as r:
            respuesta = r.json()
            if r.status_code != 200:
                raise ValueError(respuesta.get('mensaje') or 'No se confirmó la solicitud de anulación.')
            return respuesta

    if enviar({'accion': 'tomar'}).get('status') != 'procesando':
        return True
    from .anulaciones_salon import _bloquear_pos, _operar, _serializar, _verificar_cobros
    try:
        with transaction.atomic():
            fila = AnulacionSalon.objects.filter(pk=solicitud['cuenta_id']).first()
            if fila is not None:
                anulacion = _serializar(fila)
            else:
                registro = RespaldoMesasLocal.objects.select_for_update().get(pk=1)
                _bloquear_pos()
                mesa = solicitud['mesa']
                cuenta = registro.datos.get(mesa)
                _verificar_cobros(UUID(solicitud['cuenta_id']), mesa, cuenta or {})
                if (not cuenta or cuenta.get('pos_id') != solicitud['cuenta_id']
                        or huella_cuenta(mesa, cuenta, local_to_remote, equipo) != solicitud['cuenta_hash']):
                    raise ValueError('Los consumos locales cambiaron. Revisá la cuenta en la caja de origen.')
                respuesta = _operar(
                    {'mesa': mesa, 'cuenta_id': solicitud['cuenta_id'], 'confirmar': True,
                     'version': registro.version, 'items': cuenta['items']},
                    solicitud['operador'][:150], registro, str(equipo),
                )
                anulacion = respuesta['anulacion']
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        enviar({'accion': 'rechazar', 'motivo': str(exc)[:240]})
        return True
    enviar({'accion': 'confirmar', 'cuenta_hash': solicitud['cuenta_hash'], 'anulacion': anulacion})
    return True
