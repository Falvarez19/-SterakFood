"""Coordinate payment of an open table with its SQLite owner.

The originating register first locks the exact local account. Only then may
the central POS record its payment. A lost acknowledgement is recovered with
the same operation ID; a locally reserved account cannot be paid twice.
"""
import json
from collections import Counter
from datetime import timedelta
from uuid import UUID

import requests
from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desktop6c.api import _authenticate, _denied
from desktop6c.models import DesktopRegisteredDevice, WebInstallation
from desktop6e.cobros_6f12f import RechazoCobro, _identidad
from desktop6e.models import Desktop6f12ManagedDevice, SolicitudCobroSalon, WebSharedSalon
from desktop6e.web_shared_salon_6f12d import ConflictoWeb, activo, _item_key, _unidades
from .anulaciones_remotas import huella_cuenta, solicitud_actual
from .models import AnulacionSalon, OperacionCobroSalon, RespaldoMesasLocal

ACTIVOS = ('pendiente', 'procesando')


def _activas():
    from django.db.models import Q
    return SolicitudCobroSalon.objects.filter(
        Q(estado='procesando') | Q(estado='pendiente', vence__gt=timezone.now())
    )


def validar_cierre(cuenta_id, operacion_permitida=None):
    activas = _activas().filter(cuenta_id=cuenta_id)
    if operacion_permitida:
        activas = activas.exclude(pk=operacion_permitida)
    if activas.exists():
        raise ValueError('La mesa tiene un cobro en confirmación. Esperá el resultado.')
    if SolicitudCobroSalon.objects.filter(cuenta_id=cuenta_id, estado='confirmada').exists():
        raise ValueError('La mesa ya fue cobrada. Actualizá las mesas.')


def validar_snapshot(actuales, nuevas):
    ids = [c.get('pos_id') for c in nuevas.values() if c.get('items') and c.get('pos_id')]
    ids_validos = []
    for uid in ids:
        try:
            ids_validos.append(UUID(str(uid)))
        except ValueError:
            continue
    if SolicitudCobroSalon.objects.filter(cuenta_id__in=ids_validos, estado='confirmada').exists():
        raise ConflictoWeb('Una mesa ya fue cobrada. Actualizá las mesas.')
    for solicitud in _activas():
        anterior = actuales.get(solicitud.mesa, {})
        if anterior.get('pos_id') != str(solicitud.cuenta_id):
            continue
        nuevo = nuevas.get(solicitud.mesa)
        try:
            coincide = bool(nuevo and huella_cuenta(solicitud.mesa, nuevo) == solicitud.cuenta_hash)
        except ValueError:
            coincide = False
        if not coincide:
            raise ConflictoWeb('La mesa ' + solicitud.mesa + ' está confirmando un cobro.')


def _vencer(solicitud):
    if solicitud.estado == 'pendiente' and solicitud.vence <= timezone.now():
        solicitud.estado = 'vencida'
        solicitud.observacion = 'La caja ' + solicitud.caja + ' no recibió la solicitud. Abrí o actualizá esa caja.'
        solicitud.save(update_fields=['estado', 'observacion'])


def _datos_estado(solicitud):
    if solicitud.estado == 'confirmada':
        return {**solicitud.respuesta, 'cobro_remoto': True}
    return {'status': solicitud.estado, 'operacion_id': solicitud.pk, 'caja': solicitud.caja,
            'mensaje': solicitud.observacion or 'Esperando confirmación de ' + solicitud.caja + '.'}


def estado_consulta(operacion_id):
    with transaction.atomic():
        solicitud = SolicitudCobroSalon.objects.select_for_update().filter(pk=operacion_id).first()
        if not solicitud:
            return None
        _vencer(solicitud)
        estado = _datos_estado(solicitud)
        return {'status': 'ok', 'confirmado': solicitud.estado == 'confirmada',
                'cobro': estado if solicitud.estado == 'confirmada' else None,
                'solicitud_estado': solicitud.estado, 'mensaje': estado.get('mensaje', ''),
                'caja': solicitud.caja}


def _lineas(items):
    cantidades = Counter()
    for item in items:
        cantidades[_item_key(item)] += _unidades(item)
    return cantidades


def solicitar_si_necesario(datos, mesa, cuenta_id, operacion_id):
    """Called only for a web POS with validated input, before recording a sale."""
    if not operacion_id or cuenta_id is None:
        return None
    from .anulaciones_salon import _bloquear_pos, validar_cuenta_para_cobro
    with transaction.atomic():
        registro, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
        _bloquear_pos()
        previa = SolicitudCobroSalon.objects.select_for_update().filter(pk=operacion_id).first()
        if previa:
            # The snapshot version may have advanced on an unrelated table.
            if previa.cuenta_id != cuenta_id or previa.mesa != mesa or any(
                    datos.get(campo) != previa.datos.get(campo)
                    for campo in ('tipo_pago', 'cuenta_corriente_id', 'items', 'parcial', 'mozo', 'facturar_despues')):
                raise ConflictoWeb('El identificador de cobro corresponde a otra operación.')
            _vencer(previa)
            return _datos_estado(previa)
        if OperacionCobroSalon.objects.filter(pk=operacion_id).exists():
            return None
        cuenta = registro.datos.get(mesa)
        if not cuenta or not cuenta.get('_sf12e_device'):
            return None
        if datos.get('contingencia_confirmada') is True:
            # The central transaction independently verifies origin, exact account, and payments.
            return None
        if not (getattr(settings, 'STERAK_COBRO_CRUZADO_WEB', False)
                and getattr(settings, 'STERAK_6F12E_PILOTO', False)
                and getattr(settings, 'STERAK_6F12F_COBROS_SERVIDOR', False)
                and getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False)):
            return None  # Preserve the existing feature gate.
        try:
            equipo = UUID(cuenta['_sf12e_device'])
        except (ValueError, TypeError):
            raise ConflictoWeb('Caja de origen inválida.')
        instalacion = WebInstallation.objects.get(pk=1).instance_id
        credencial = DesktopRegisteredDevice.objects.filter(
            device_uid=equipo, installation_id=instalacion, revoked_at__isnull=True, token__active=True,
        ).first()
        terminal = Desktop6f12ManagedDevice.objects.filter(
            device_id=equipo, installation_id=instalacion, activated=True,
        ).first()
        if not credencial or not terminal:
            raise ConflictoWeb('La caja de origen no está vinculada.')
        if terminal.cobro_central_verificado and terminal.cobro_central_verificado >= timezone.now() - timedelta(seconds=90):
            return None  # Existing direct central payment already provides exclusivity.
        if registro.version != datos.get('web_shared_version') or cuenta.get('pos_id') != str(cuenta_id):
            raise ConflictoWeb('La mesa cambió. Actualizá antes de cobrar.')
        if datos.get('parcial') or any((i.get('origen') == 'web' or i.get('pedido_id') or i.get('detalle_id'))
                                       and not i.get('qr_mesa') for i in cuenta['items']):
            raise ConflictoWeb('Para una mesa de otra caja, seleccioná el cobro completo de sus consumos.')
        if _lineas(datos['items']) != _lineas(cuenta['items']):
            raise ConflictoWeb('Los consumos cambiaron. Actualizá la cuenta.')
        validar_cuenta_para_cobro(cuenta_id)
        if not terminal.last_seen_at or terminal.last_seen_at < timezone.now() - timedelta(seconds=90):
            raise ConflictoWeb('La caja ' + credencial.label + ' está desconectada. Abrila para confirmar el cobro.')
        for anterior in SolicitudCobroSalon.objects.select_for_update().filter(cuenta_id=cuenta_id, estado__in=ACTIVOS):
            _vencer(anterior)
            if anterior.estado in ACTIVOS:
                raise ConflictoWeb('Ya hay una operación de cobro pendiente para esta mesa.')
        solicitud = SolicitudCobroSalon.objects.create(
            operacion_id=operacion_id, cuenta_id=cuenta_id, mesa=mesa, device_id=equipo,
            installation_id=instalacion, cuenta_hash=huella_cuenta(mesa, cuenta),
            caja=credencial.label, datos=datos, vence=timezone.now() + timedelta(seconds=45),
        )
        return _datos_estado(solicitud)


def pendientes_equipo(instalacion, equipo):
    return [{'id': s.pk, 'mesa': s.mesa, 'cuenta_id': str(s.cuenta_id), 'cuenta_hash': s.cuenta_hash}
            for s in _activas().filter(installation_id=instalacion, device_id=equipo).order_by('creada')[:8]]


@csrf_exempt
@never_cache
@require_http_methods(['POST'])
def api_equipo(request, operacion_id):
    if not activo() or not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        return JsonResponse({'status': 'error', 'mensaje': 'Mesas compartidas deshabilitadas.'}, status=404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        instalacion, equipo = _identidad(request, token)
        if len(request.body) > 8192:
            raise ValueError('Solicitud demasiado grande.')
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise ValueError('Solicitud inválida.')
        accion = datos.get('accion')
        from .anulaciones_salon import _bloquear_pos
        with transaction.atomic():
            registro = WebSharedSalon.objects.select_for_update().get(pk=1)
            _bloquear_pos()
            solicitud = SolicitudCobroSalon.objects.select_for_update().filter(
                pk=operacion_id, installation_id=instalacion, device_id=equipo,
            ).first()
            if not solicitud:
                return JsonResponse({'status': 'error', 'mensaje': 'Solicitud de otra caja o desconocida.'}, status=404)
            _vencer(solicitud)
            if solicitud.estado not in ACTIVOS:
                return JsonResponse(_datos_estado(solicitud))
            if accion == 'rechazar' and solicitud.estado == 'procesando':
                solicitud.estado = 'rechazada'
                solicitud.observacion = str(datos.get('motivo') or 'La caja de origen no pudo confirmar.')[:240]
                solicitud.save(update_fields=['estado', 'observacion'])
                return JsonResponse(_datos_estado(solicitud))
            cuenta = registro.datos.get(solicitud.mesa)
            if (not cuenta or cuenta.get('pos_id') != str(solicitud.cuenta_id)
                    or huella_cuenta(solicitud.mesa, cuenta) != solicitud.cuenta_hash):
                raise ConflictoWeb('La cuenta cambió durante el cobro.')
            if accion == 'tomar':
                if solicitud.estado == 'pendiente':
                    solicitud.estado = 'procesando'
                    solicitud.save(update_fields=['estado'])
                return JsonResponse(_datos_estado(solicitud))
            if accion != 'confirmar' or solicitud.estado != 'procesando' or datos.get('cuenta_hash') != solicitud.cuenta_hash:
                raise ValueError('La caja no confirmó la cuenta exacta.')
            # The authorized originating device has persisted its exclusive
            # local reservation. Reuse the normal web POS transaction.
            from .views import cobrar_mesa_salon
            resultado = cobrar_mesa_salon(request, solicitud_remota=solicitud,
                                          version_remota=registro.version)
            respuesta = json.loads(resultado.content)
            if resultado.status_code >= 500:
                return JsonResponse(respuesta, status=resultado.status_code)
            if respuesta.get('status') != 'ok':
                solicitud.estado = 'rechazada'
                solicitud.observacion = respuesta.get('mensaje', 'El servidor rechazó el cobro.')[:240]
                solicitud.save(update_fields=['estado', 'observacion'])
                return JsonResponse(_datos_estado(solicitud))
            solicitud.estado = 'confirmada'
            solicitud.respuesta = respuesta
            solicitud.save(update_fields=['estado', 'respuesta'])
            return JsonResponse(_datos_estado(solicitud))
    except RechazoCobro as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)}, status=exc.status)
    except (ValueError, KeyError, TypeError) as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)[:240]}, status=409)


def procesar_en_desktop(base, token, headers, solicitudes, local_to_remote, equipo, instalacion):
    """Persist a local lock before asking the server to register the payment."""
    reserva = SolicitudCobroSalon.objects.filter(estado='procesando').order_by('creada').first()
    if reserva:
        solicitud = {'id': reserva.pk, 'mesa': reserva.mesa, 'cuenta_id': str(reserva.cuenta_id),
                     'cuenta_hash': reserva.datos['huella_remota']}
    elif solicitudes:
        solicitud = solicitudes[0]
    else:
        return False
    url = base + '/desktop/api/v1/cobros-salon/solicitud/' + solicitud['id'] + '/'
    headers = {'Authorization': 'Bearer ' + token, **headers}

    def enviar(datos):
        with requests.post(url, json=datos, headers=headers, timeout=(4, 15), allow_redirects=False) as resp:
            respuesta = resp.json()
            if resp.status_code != 200:
                raise ValueError(respuesta.get('mensaje') or 'No se pudo verificar el cobro.')
            return respuesta

    respuesta = enviar({'accion': 'tomar'})
    from .anulaciones_salon import _bloquear_pos, validar_cuenta_para_cobro
    if respuesta.get('status') == 'procesando' and reserva is None:
        try:
            with transaction.atomic():
                registro = RespaldoMesasLocal.objects.select_for_update().get(pk=1)
                _bloquear_pos()
                cuenta = registro.datos.get(solicitud['mesa'])
                validar_cuenta_para_cobro(UUID(solicitud['cuenta_id']))
                if (not cuenta or cuenta.get('pos_id') != solicitud['cuenta_id']
                        or huella_cuenta(solicitud['mesa'], cuenta, local_to_remote, equipo) != solicitud['cuenta_hash']):
                    raise ValueError('La cuenta cambió en la caja de origen. Revisá sus consumos y cobros.')
                reserva = SolicitudCobroSalon.objects.create(
                    operacion_id=solicitud['id'], cuenta_id=solicitud['cuenta_id'], mesa=solicitud['mesa'],
                    device_id=equipo, installation_id=instalacion, cuenta_hash=huella_cuenta(solicitud['mesa'], cuenta),
                    caja='Esta caja', datos={'huella_remota': solicitud['cuenta_hash']},
                    estado='procesando', vence=timezone.now() + timedelta(seconds=45),
                )
        except (ValueError, KeyError, TypeError, RespaldoMesasLocal.DoesNotExist) as exc:
            enviar({'accion': 'rechazar', 'motivo': str(exc)[:240]})
            return True
    if respuesta.get('status') == 'procesando' and reserva:
        respuesta = enviar({'accion': 'confirmar', 'cuenta_hash': solicitud['cuenta_hash']})
    estado = respuesta.get('status')
    if reserva and estado in ('ok', 'rechazada', 'vencida'):
        with transaction.atomic():
            registro = RespaldoMesasLocal.objects.select_for_update().get(pk=1)
            _bloquear_pos()
            reserva = SolicitudCobroSalon.objects.select_for_update().get(pk=reserva.pk)
            if estado == 'ok':
                if (respuesta.get('cuenta_hash') != solicitud['cuenta_hash']
                        or respuesta.get('contabilizado_en_neon') is not True):
                    raise ValueError('La confirmación central del cobro es incompatible.')
                actual = registro.datos.get(reserva.mesa)
                if actual and actual.get('items'):
                    if actual.get('pos_id') != str(reserva.cuenta_id) or huella_cuenta(reserva.mesa, actual) != reserva.cuenta_hash:
                        raise ValueError('La mesa local cambió. Revisá el estado confirmado en Neon.')
                    registro.datos.pop(reserva.mesa)
                    registro.version += 1
                    registro.save(update_fields=['datos', 'version', 'modificado'])
                reserva.estado = 'confirmada'
                reserva.respuesta = respuesta
            else:
                reserva.estado = estado
                reserva.observacion = respuesta.get('mensaje', '')[:240]
            reserva.save(update_fields=['estado', 'respuesta', 'observacion'])
    return True
