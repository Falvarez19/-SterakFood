"""Anulaciones auditadas de cuentas de Salón que aún no se cobraron."""
import json
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from uuid import UUID

import requests
from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

from desktop6c.api import _authenticate, _denied
from desktop6e.capture import encolar
from desktop6e.cobros_6f12f import RechazoCobro, _identidad_registrada
from desktop6e.cobros_online_r52 import _conexion
from desktop6e.models import Desktop6eDevice, Desktop6f12ManagedDevice, Desktop6f12SyncCheckpoint, WebSharedSalon
from desktop6e.web_shared_salon_6f12d import _comprobar_espejos_desktop, activo

from . import anulaciones_remotas
from .models import (
    AnulacionSalon, BorradorFiscal, Configuracion, CorteHistorialVentas, DetallePedido, FacturaFiscal,
    OperacionCobroSalon, Pedido, RespaldoMesasLocal,
)


TIPO_EVENTO = 'anulacion.salon'


def _respuesta(data, status=200):
    return JsonResponse(data, status=status)


def _error(mensaje, status=409):
    return _respuesta({'status': 'error', 'mensaje': mensaje}, status)


def _corte():
    return CorteHistorialVentas.objects.filter(confirmado=True, mostrador__in=('', 'menu')).first()


def _jornada(dia=None):
    return AnulacionSalon.objects.filter(fecha__date=dia or timezone.localdate())


def _serializar(anulacion):
    return {
        'cuenta_id': str(anulacion.pk), 'mesa': anulacion.mesa, 'total': str(anulacion.total),
        'items': anulacion.items, 'mozo': anulacion.mozo, 'operador': anulacion.operador,
        'fecha': anulacion.fecha.isoformat(), 'turno': anulacion.turno, 'pedidos': anulacion.pedidos,
    }


def resumen(dia=None, *, todas=False):
    cuentas = AnulacionSalon.objects.all() if todas else _jornada(dia)
    totales = cuentas.aggregate(cantidad=Count('pk'), importe=Sum('total'))
    return {'cantidad': totales['cantidad'], 'importe': str(totales['importe'] or Decimal('0.00'))}


@never_cache
@require_GET
def detalle(request):
    if not request.session.get('dashboard_auth'):
        return _error('Iniciá sesión en el POS.', 403)
    try:
        pagina = min(max(int(request.GET.get('pagina', 1)), 1), 5000)
    except ValueError:
        return _error('Página inválida.', 400)
    inicio = (pagina - 1) * 20
    filas = list(_jornada()[inicio:inicio + 21])
    return _respuesta({'status': 'ok', 'anuladas': [_serializar(a) for a in filas[:20]], 'hay_mas': len(filas) > 20})


def _importe(valor):
    try:
        resultado = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('Precio inválido en la cuenta.') from exc
    if not resultado.is_finite() or not 0 <= resultado <= Decimal('99999999.99') or resultado != resultado.quantize(Decimal('.01')):
        raise ValueError('Precio fuera de rango en la cuenta.')
    return resultado


def _mesa(valor):
    if not isinstance(valor, str) or not valor.isascii() or not valor.isdecimal() or len(valor) > 3:
        raise ValueError('Mesa inválida.')
    if not 1 <= int(valor) <= 200 or valor != str(int(valor)):
        raise ValueError('Mesa inválida.')
    return valor


def _items(datos):
    if not isinstance(datos, list) or not 1 <= len(datos) <= 200:
        raise ValueError('La cuenta no tiene productos válidos.')
    items = []
    for item in datos:
        nombre = item['nombre']
        cantidad = item['cantidad']
        if not isinstance(nombre, str) or not nombre.strip() or type(cantidad) is not int or not 1 <= cantidad <= 1000:
            raise ValueError('Producto o cantidad inválidos.')
        precio = _importe(item['precio'])
        items.append({'nombre': nombre[:200], 'cantidad': cantidad, 'precio': str(precio.quantize(Decimal('.01'))),
                      'pedido_id': int(item.get('pedido_id') or 0), 'detalle_id': int(item.get('detalle_id') or 0),
                      'producto_id': int(item.get('producto_id') or 0)})
    _importe(sum(Decimal(i['precio']) * i['cantidad'] for i in items))
    return items


def _huella(items):
    return sorted((i['producto_id'], i['pedido_id'], i['detalle_id'], i['precio'], i['cantidad']) for i in items)


def _bloquear_pos():
    Configuracion.objects.select_for_update().get_or_create(pk=1)


def validar_cuenta_para_cobro(cuenta_id, *, operacion_remota=None):
    if cuenta_id is None:
        return
    _bloquear_pos()
    from .cobros_remotos import validar_cierre
    validar_cierre(cuenta_id, operacion_remota)
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        anulaciones_remotas.validar_cierre_pendiente(cuenta_id)
    if AnulacionSalon.objects.filter(pk=cuenta_id).exists():
        raise ValueError('La cuenta ya quedó anulada. Actualizá las mesas.')
    if OperacionCobroSalon.objects.filter(cuenta_pos_id=cuenta_id, respuesta__status='ok').filter(
            Q(respuesta__parcial=False) | Q(respuesta__parcial__isnull=True)).exists():
        raise ValueError('La cuenta ya está cobrada. Verificá el historial de cobros.')


def _verificar_cobros(cuenta_id, mesa, cuenta, *, operacion_id=None):
    cobros = OperacionCobroSalon.objects.filter(cuenta_pos_id=cuenta_id)
    if cuenta.get('pos_legada'):
        # Las comandas abiertas con versiones anteriores carecen de UUID de cobro.
        cobros = cobros | OperacionCobroSalon.objects.filter(cuenta_pos_id__isnull=True, mesa=mesa,
                                                              fecha__date=timezone.localdate())
    if operacion_id:
        cobros = cobros.exclude(pk=operacion_id)
    from desktop6e.models import Desktop6eInbox
    if Desktop6eInbox.objects.filter(tipo='venta.salon', payload__cuenta_pos_id=str(cuenta_id)).exists():
        raise ValueError('La cuenta tiene un cobro recibido de Desktop. Revisá el historial antes de corregirla.')
    if cuenta.get('pos_cobro_parcial') or cuenta.get('pagos_digitales') or cobros.exists():
        raise ValueError('La cuenta tiene un cobro total o parcial. Revisá el historial antes de corregirla.')
    if FacturaFiscal.objects.filter(borrador__mesa=mesa, origen='salon', origen_pedido__isnull=True,
                                   creado__date=timezone.localdate(), estado__in=('autorizada', 'incierto', 'pendiente')).exists():
        raise ValueError('La mesa tiene una solicitud fiscal anterior. Revisá el historial fiscal antes de anular.')


def _verificar_referencias_navegador(datos, mesa, cuenta_id):
    """Una marca de la interfaz solamente identifica una operación para consultar."""
    cobro_id = datos.get('cobro_pendiente_id')
    if isinstance(cobro_id, str) and len(cobro_id) <= 64:
        # A legacy charge may not yet have an account UUID. Keep its record
        # protected if it is the operation remembered by this browser.
        if OperacionCobroSalon.objects.filter(
            operacion_id=cobro_id, mesa=mesa,
        ).filter(Q(cuenta_pos_id=cuenta_id) | Q(cuenta_pos_id__isnull=True)).exists():
            raise ValueError('Existe un cobro anterior registrado para esta mesa. Revisá su historial.')
    try:
        borrador_id = UUID(str(datos.get('borrador_pendiente_id') or ''))
    except (ValueError, TypeError):
        return
    borrador = BorradorFiscal.objects.filter(operacion_id=borrador_id, mesa=mesa).first()
    if borrador is None:
        return
    if FacturaFiscal.objects.filter(borrador=borrador, estado__in=('autorizada', 'incierto', 'pendiente')).exists():
        raise ValueError('Hay una autorización fiscal o solicitud de ARCA registrada. Revisá el historial fiscal.')
    if borrador.estado == 'borrador':
        raise ValueError('Existe un borrador fiscal guardado desde el asterisco. Revisá el borrador antes de corregir la cuenta.')


def _cancelar_pedidos_web(mesa, items):
    pedidos_ids = sorted({i['pedido_id'] for i in items if i['pedido_id'] or i['detalle_id']})
    if not pedidos_ids:
        return []
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        raise ValueError('Resolvé los pedidos web de la mesa desde el POS web.')
    pedidos = list(Pedido.objects.select_for_update().filter(pk__in=pedidos_ids).order_by('pk'))
    if len(pedidos) != len(pedidos_ids) or FacturaFiscal.objects.filter(origen_pedido_id__in=pedidos_ids).exists():
        raise ValueError('Hay un pedido con factura o que ya cambió. Actualizá la cuenta.')
    for pedido in pedidos:
        if (pedido.tipo_entrega != 'mesa' or pedido.numero_mesa != mesa or pedido.tipo_pago != 'efectivo'
                or pedido.estado not in ('pendiente', 'preparacion', 'listo') or pedido.mercado_pago_id
                or (pedido.nombre_cliente or '').startswith('POS SALON')):
            raise ValueError('Un pedido ya tiene un pago o cambió de estado. Revisá el historial.')
        solicitados = {i['detalle_id']: i['cantidad'] for i in items if i['pedido_id'] == pedido.pk}
        actuales = dict(DetallePedido.objects.filter(pedido=pedido).values_list('id', 'cantidad'))
        if solicitados != actuales or len(solicitados) != sum(i['pedido_id'] == pedido.pk for i in items):
            raise ValueError('El pedido cambió o tiene un cobro parcial. Actualizá antes de anular.')
        if sum(Decimal(i['precio']) * i['cantidad'] for i in items if i['pedido_id'] == pedido.pk) != pedido.total:
            raise ValueError('El importe del pedido web cambió. Actualizá antes de anular.')
    Pedido.objects.filter(pk__in=pedidos_ids).update(estado='cancelado')
    return pedidos_ids


def _operar(datos, operador, registro=None, equipo=None, *, verificar_items=True):
    if not isinstance(datos, dict) or datos.get('confirmar') is not True:
        raise ValueError('Confirmá la anulación de la cuenta.')
    mesa, cuenta_id = _mesa(datos['mesa']), UUID(datos['cuenta_id'])
    _bloquear_pos()
    from .cobros_remotos import validar_cierre
    validar_cierre(cuenta_id)
    contingencia = (isinstance(registro, WebSharedSalon) and equipo is None
                   and datos.get('contingencia_confirmada') is True)
    if isinstance(registro, WebSharedSalon) and not contingencia:
        solicitud = anulaciones_remotas.solicitud_actual(cuenta_id)
        if solicitud and solicitud.mesa == mesa:
            return anulaciones_remotas._estado(solicitud)
    anterior = AnulacionSalon.objects.filter(pk=cuenta_id).first()
    if anterior:
        if anterior.mesa != mesa:
            raise ValueError('La cuenta ya está vinculada a otra mesa.')
        # Devolver versión sólo si el respaldo aún tiene esa cuenta o está libre.
        cuenta_actual = registro.datos.get(mesa) if registro else None
        if cuenta_actual and cuenta_actual.get('items') and cuenta_actual.get('pos_id') != str(cuenta_id):
            raise ValueError('La mesa ya tiene una cuenta nueva. Actualizá las mesas.')
        return {'status': 'ok', 'anulacion': _serializar(anterior), 'version': registro.version if registro else None}
    titular = None
    if registro:
        if type(datos.get('version')) is not int or registro.version != datos['version']:
            raise ValueError('La mesa cambió en otra ventana. Actualizá y revisá la cuenta.')
        cuenta = registro.datos.get(mesa)
        if not isinstance(cuenta, dict) or cuenta.get('pos_id') != str(cuenta_id):
            raise ValueError('La cuenta cambió de mesa o ya fue cerrada.')
        titular = cuenta.get('_sf12e_device')
        if titular and equipo != titular and not isinstance(registro, WebSharedSalon):
            raise ValueError('La mesa pertenece a otra caja. Abrí el Panel web para solicitar la anulación.')
        if isinstance(registro, WebSharedSalon):
            _comprobar_espejos_desktop(registro.datos, mesa_especifica=mesa)
    else:
        cuenta = datos
    items = _items(cuenta.get('items'))
    if verificar_items and _huella(items) != _huella(_items(datos.get('items'))):
        raise ValueError('Los consumos cambiaron. Volvé a revisar la mesa.')
    _verificar_cobros(cuenta_id, mesa, cuenta)
    _verificar_referencias_navegador(datos, mesa, cuenta_id)
    solicitud_contingencia = None
    if contingencia:
        solicitud_contingencia = anulaciones_remotas.verificar_contingencia(mesa, cuenta_id, cuenta)
    elif isinstance(registro, WebSharedSalon) and titular and equipo != titular:
        return anulaciones_remotas.solicitar(registro, mesa, cuenta_id, cuenta, operador)
    ids = _cancelar_pedidos_web(mesa, items)
    fecha = timezone.now()
    corte = _corte()
    turno = f'{timezone.localdate(fecha).isoformat()} / {corte.pk if corte else "inicio"}'
    from sterak_modules.stock import register_cancellation
    register_cancellation(f'Anulación mesa {mesa}', cuenta_id,
                          [(item['producto_id'], item['cantidad']) for item in items])
    fila = AnulacionSalon.objects.create(
        cuenta_id=cuenta_id, mesa=mesa, total=sum(Decimal(i['precio']) * i['cantidad'] for i in items), items=items,
        pedidos=ids, fecha=fecha, turno=turno, operador=operador, mozo=str(cuenta.get('mozo_nombre') or '')[:100],
    )
    if registro:
        registro.datos.pop(mesa, None)
        registro.version += 1
        registro.save(update_fields=['datos', 'version', 'modificado'])
    if contingencia:
        anulaciones_remotas.registrar_anulacion_contingencia(
            registro, mesa, cuenta_id, cuenta, operador, solicitud_contingencia)
    evento = _serializar(fila)
    encolar(TIPO_EVENTO, f'cuenta:{cuenta_id}', evento)
    return {'status': 'ok', 'anulacion': evento, 'version': registro.version if registro else None}


def guardar_evento(datos):
    cuenta_id, mesa = UUID(datos['cuenta_id']), _mesa(datos['mesa'])
    items = _items(datos['items'])
    total = _importe(datos['total'])
    fecha = parse_datetime(datos['fecha'])
    pedidos = datos['pedidos']
    if (total != sum(Decimal(i['precio']) * i['cantidad'] for i in items)
            or not fecha or timezone.is_naive(fecha) or not isinstance(pedidos, list)
            or any(type(p) is not int or p < 1 for p in pedidos)):
        raise ValueError('La anulación no coincide con el registro de la caja.')
    _verificar_cobros(cuenta_id, mesa, {})
    fila, creado = AnulacionSalon.objects.get_or_create(cuenta_id=cuenta_id, defaults=dict(
        mesa=mesa, total=total, items=items, pedidos=pedidos, fecha=fecha, turno=str(datos['turno'])[:48],
        mozo=str(datos['mozo'])[:100], operador=str(datos['operador'])[:150]))
    if not creado and (fila.mesa != mesa or fila.items != items or fila.total != total or fila.fecha != fecha):
        raise ValueError('La anulación ya existe con otros datos.')
    return fila


def _leer(request):
    if len(request.body) > 45 * 1024:
        raise ValueError('La cuenta supera el tamaño admitido.')
    datos = json.loads(request.body)
    if not isinstance(datos, dict):
        raise ValueError('Datos de anulación inválidos.')
    return datos


def _operador(request):
    if request.user.is_authenticated:
        return request.user.get_username()[:150]
    codigo = sha256((request.session.session_key or 'pos').encode()).hexdigest()[:12]
    return f'POS · sesión {codigo}'


def _anular_piloto(datos, operador):
    if datos.get('confirmar') is not True:
        raise ValueError('Confirmá la anulación de la cuenta.')
    mesa, cuenta_id = _mesa(datos['mesa']), UUID(datos['cuenta_id'])
    respaldo = RespaldoMesasLocal.objects.filter(pk=1).first()
    if respaldo is None or respaldo.datos.get(mesa, {}).get('pos_id') != str(cuenta_id):
        anterior = AnulacionSalon.objects.filter(pk=cuenta_id, mesa=mesa).first()
        if anterior and respaldo and not respaldo.datos.get(mesa, {}).get('items'):
            return {'status': 'ok', 'anulacion': _serializar(anterior), 'version': respaldo.version}
        raise ValueError('La cuenta ya cambió en esta PC. Revisá la mesa.')
    punto = Desktop6f12SyncCheckpoint.objects.filter(pk=1, inicializado=True, conflict=False).first()
    if not punto or punto.local_version != respaldo.version or datos.get('version') != respaldo.version:
        raise ValueError('Esperá que se sincronice la cuenta y volvé a intentar.')
    cuenta = respaldo.datos[mesa]
    if _huella(_items(cuenta['items'])) != _huella(_items(datos['items'])):
        raise ValueError('Los consumos cambiaron. Revisá la mesa.')
    _verificar_referencias_navegador(datos, mesa, cuenta_id)
    base, _, _, cabeceras = _conexion()
    with requests.post(base + '/desktop/api/v1/anulaciones-salon/', headers=cabeceras,
                       json={'mesa': mesa, 'cuenta_id': str(cuenta_id), 'version': punto.remote_version,
                             'confirmar': True, 'operador': operador,
                             'cobro_pendiente_id': datos.get('cobro_pendiente_id'),
                             'borrador_pendiente_id': datos.get('borrador_pendiente_id')}, timeout=(4, 18), allow_redirects=False) as resp:
        respuesta = resp.json()
        if resp.status_code == 200 and respuesta.get('status') in anulaciones_remotas.PENDIENTES:
            return respuesta
        if resp.status_code != 200 or respuesta.get('status') != 'ok':
            raise ValueError(respuesta.get('mensaje', 'El servidor central no confirmó la anulación.'))
    if respuesta['anulacion']['cuenta_id'] != str(cuenta_id):
        raise ValueError('La respuesta central corresponde a otra cuenta.')
    with transaction.atomic():
        respaldo = RespaldoMesasLocal.objects.select_for_update().get(pk=1)
        _bloquear_pos()
        fila = guardar_evento(respuesta['anulacion'])
        actual = respaldo.datos.get(mesa)
        if actual and actual.get('items') and (actual.get('pos_id') != str(cuenta_id) or _huella(_items(actual['items'])) != _huella(_items(cuenta['items']))):
            raise ValueError('La mesa ya tiene una cuenta nueva. Revisá el estado de la caja.')
        if actual and actual.get('items'):
            respaldo.datos.pop(mesa)
            respaldo.version += 1
            respaldo.save(update_fields=['datos', 'version', 'modificado'])
        return {'status': 'ok', 'anulacion': _serializar(fila), 'version': respaldo.version}


@never_cache
@require_http_methods(['POST'])
def anular(request):
    if not request.session.get('dashboard_auth'):
        return _error('Iniciá sesión en el POS.', 403)
    try:
        datos, operador = _leer(request), _operador(request)
        from .views import _usa_cobro_central_desktop
        if _usa_cobro_central_desktop():
            return _respuesta(_anular_piloto(datos, operador))
        equipo = None
        if getattr(settings, 'STERAK_DESKTOP_MODE', False):
            device = Desktop6eDevice.objects.filter(pk=1).first()
            equipo = str(device.uid) if device else None
            if getattr(settings, 'STERAK_6F12E_PILOTO', False):
                respaldo = RespaldoMesasLocal.objects.filter(pk=1).first()
                cuenta = respaldo.datos.get(datos.get('mesa'), {}) if respaldo else {}
                titular = cuenta.get('_sf12e_device')
                if titular and titular != equipo:
                    return _respuesta(_anular_piloto(datos, operador))
        with transaction.atomic():
            registro = None
            if activo():
                registro, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
            elif getattr(settings, 'SM_LOCAL_MODE', False):
                registro, _ = RespaldoMesasLocal.objects.select_for_update().get_or_create(pk=1)
            return _respuesta(_operar(datos, operador, registro, equipo))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return _error(str(exc)[:240])
    except (DatabaseError, requests.RequestException):
        return _error('No se pudo confirmar la anulación. Revisá el estado antes de reintentar.', 503)


@csrf_exempt
@never_cache
@require_http_methods(['POST'])
def anular_central(request):
    if not activo() or not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        return _error('Mesas compartidas no habilitadas.', 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        instalacion, equipo = _identidad_registrada(request, token)
        if not Desktop6f12ManagedDevice.objects.filter(device_id=equipo, installation_id=instalacion, activated=True).exists():
            return _error('La caja aún no está habilitada para mesas compartidas.', 403)
        datos = _leer(request)
        operador = f'{token.label} / {str(datos.get("operador") or "POS")}'[:150]
        with transaction.atomic():
            registro, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
            return _respuesta(_operar(datos, operador, registro, str(equipo), verificar_items=False))
    except RechazoCobro as exc:
        return _error(str(exc), exc.status)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return _error(str(exc)[:240])
