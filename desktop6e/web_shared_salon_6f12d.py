"""6F.12D — Snapshot de mesas compartidas exclusivamente entre navegadores WEB.

Mantiene el protocolo actual de respaldo de Salon, pero respaldando en Neon.
Ediciones concurrentes: CAS global; ante 409 el cliente bloquea el uso y exige recarga.
Cobros WEB: bloqueo SQL, validacion de version y deduccion atomica de los items.
Desktop continua usando SU SQLite; la replica 6F.12A permanece de solo lectura.
"""
from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID
from django.conf import settings
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import WebSharedSalon, Desktop6f12ManagedDevice, Desktop6f12MesaMirror
from desktop6c.models import DesktopRegisteredDevice, WebInstallation
from pedidos.validacion_entrada import objeto_json

MAX_JSON_BYTES = 800_000
MAX_MESAS = 200
MAX_ITEMS = 250


def activo():
    return (not getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_WEB_MESAS_COMPARTIDAS', False)
            and connection.vendor == 'postgresql')


def _res(obj, status=200):
    response = JsonResponse(obj, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'no-store, private'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _validar_cuentas(cuentas):
    if not isinstance(cuentas, dict) or len(cuentas) > MAX_MESAS:
        raise ValueError('Estado de mesas inválido')
    for mesa, cuenta in cuentas.items():
        if not isinstance(mesa, str) or not mesa.isascii() or not mesa.isdecimal() or len(mesa) > 3 or not 1 <= int(mesa) <= 200 or str(int(mesa)) != mesa:
            raise ValueError('Número de mesa inválido')
        if not isinstance(cuenta, dict):
            raise ValueError('Cuenta inválida')
        lista = cuenta.get('items', [])
        if not isinstance(lista, list) or len(lista) > MAX_ITEMS:
            raise ValueError('Demasiados productos en una mesa')
        mozo = cuenta.get('mozo_nombre') or ''
        if not isinstance(mozo, str) or len(mozo) > 100:
            raise ValueError('Mozo inválido')
        for item in lista:
            if not isinstance(item, dict):
                raise ValueError('Producto inválido')
            nombre = item.get('nombre') or ''
            if not isinstance(nombre, str) or len(nombre) > 200:
                raise ValueError('Producto inválido')
            if 'cant_pagar' in item:
                cantidad_pago = item['cant_pagar']
                if type(cantidad_pago) is not int or not 0 <= cantidad_pago <= 1000:
                    raise ValueError('Cantidad para cobro parcial inválida')
            try:
                qty = Decimal(str(item.get('cantidad')))
                precio = Decimal(str(item.get('precio')))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError('Cantidad o precio inválido') from exc
            if not (qty.is_finite() and qty == qty.to_integral_value()
                    and 0 < qty <= 1000 and precio.is_finite()
                    and 0 <= precio <= Decimal('99999999.99')
                    and precio == precio.quantize(Decimal('.01'))):
                raise ValueError('Cantidad o precio fuera de rango')
    return cuentas


@never_cache
@require_http_methods(['GET', 'POST'])
def api(request):
    if not activo():
        return _res({'status': 'error', 'mensaje': 'Mesas compartidas no habilitadas'}, 404)
    if not request.session.get('dashboard_auth'):
        return _res({'status': 'error', 'mensaje': 'Acceso de POS requerido'}, 403)
    if request.method == 'GET':
        from pedidos.anulaciones_remotas import estado_grilla, cajas_desconectadas
        estado = WebSharedSalon.objects.filter(pk=1).first()
        return _res({'status': 'ok', 'version': estado.version if estado else 0,
                     'cuentas': estado.datos if estado else {}, 'anulaciones_pendientes': estado_grilla(),
                     'cajas_desconectadas': cajas_desconectadas(estado.datos if estado else {})})
    if len(request.body) > MAX_JSON_BYTES:
        return _res({'status': 'error', 'mensaje': 'Respaldo demasiado grande'}, 413)
    try:
        data = objeto_json(request.body)
        version = data['version']
        if type(version) is not int or not 0 <= version < 2**63 - 1:
            raise ValueError('Versión inválida')
        cuentas = _validar_cuentas(data['cuentas'])
    except (ValueError, TypeError, KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _res({'status': 'error', 'mensaje': str(exc)[:150]}, 400)
    with transaction.atomic():
        estado, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
        if estado.version != version:
            return _res({'status': 'conflicto', 'mensaje':
                         'Otra caja actualizó mesas. Recargá la página; no sobrescribimos las cuentas.'}, 409)
        try:
            from pedidos.anulaciones_remotas import validar_cambio_cuentas
            _comprobar_espejos_desktop(cuentas)
            validar_cambio_cuentas(estado.datos, cuentas)
        except ConflictoWeb as exc:
            return _res({'status': 'conflicto', 'mensaje': str(exc)}, 409)
        estado.datos = cuentas
        estado.version += 1
        estado.save(update_fields=['datos', 'version', 'modificado'])
    return _res({'status': 'ok', 'version': estado.version})



def _comprobar_espejos_desktop(cuentas, mesa_especifica=None):
    """No aceptar el mismo numero ocupado en el espejo Desktop.

    El espejo NO es autoridad de cobro y puede estar atrasado; bloquear ante
    duda es mas seguro que tener dos POS cobrando una mesa homonima.
    """
    instalacion, _ = WebInstallation.objects.get_or_create(pk=1)
    # SF_6F12E_PILOTO_SKIP_MIRRORS
    activos = set()
    if getattr(settings, 'STERAK_6F12E_PILOTO', False):
        activos = set(Desktop6f12ManagedDevice.objects.filter(
            activated=True).values_list('device_id', flat=True))
    for espejo in Desktop6f12MesaMirror.objects.filter(
            installation_id=instalacion.instance_id).only('snapshot'):
        if espejo.device_id in activos:
            continue
        if not isinstance(espejo.snapshot, dict):
            continue
        for numero, escritorio in espejo.snapshot.items():
            if mesa_especifica is not None and str(numero) != mesa_especifica:
                continue
            web = cuentas.get(str(numero))
            if (isinstance(web, dict) and any(
                    isinstance(x, dict) and isinstance(x.get('cantidad'), (int, float)) and x.get('cantidad', 0) > 0
                    for x in web.get('items', [])
                ) and isinstance(escritorio, dict) and escritorio.get('items')):
                raise ConflictoWeb(
                    'La mesa ' + str(numero) + ' también figura abierta en Desktop. '
                    'No se puede compartir ni cobrar hasta reconciliarla.')


def _item_key(item):
    """Identifica el renglón de la comanda, sin valores de UI de selección."""
    if not isinstance(item, dict):
        raise ValueError('Producto inválido')
    try:
        precio = Decimal(str(item.get('precio')))
        if not precio.is_finite():
            raise ValueError('Precio inválido')
    except (InvalidOperation, TypeError) as exc:
        raise ValueError('Precio inválido') from exc
    return (str(item.get('producto_id') or 0), str(item.get('codigo') or ''),
            str(precio.normalize()), str(item.get('origen') or ''),
            str(item.get('pedido_id') or 0), str(item.get('detalle_id') or 0))


def _unidades(item):
    try:
        qty = Decimal(str(item.get('cantidad')))
    except (TypeError, ValueError, InvalidOperation) as exc:
        raise ValueError('Cantidad inválida') from exc
    if qty != qty.to_integral_value() or not qty.is_finite() or qty <= 0 or qty > 1000:
        raise ValueError('Cantidad inválida')
    return int(qty)


def preparar_cobro(datos, mesa, items, *, solicitud_remota=None):
    """Llamar DENTRO de la misma transacción que crea el cobro. Bloqueo mantenido."""
    if not isinstance(items, list) or not items:
        raise ValueError('Cobro sin productos')
    v = datos.get('web_shared_version')
    if type(v) is not int or v < 0:
        raise ConflictoWeb('Falta versión de mesas compartidas. Actualizá el navegador.')
    if not datos.get('operacion_id'):
        raise ConflictoWeb('Falta el identificador único de cobro.')
    registro, _ = WebSharedSalon.objects.select_for_update().get_or_create(pk=1)
    if v != registro.version:
        raise ConflictoWeb('La mesa cambió desde otra caja. Recargá antes de cobrar.')
    estado = registro.datos or {}
    _comprobar_espejos_desktop(estado, mesa_especifica=mesa)
    cuenta = estado.get(mesa)
    if not isinstance(cuenta, dict):
        raise ConflictoWeb('Esa mesa ya no está abierta en Neon.')
    titular = cuenta.get('_sf12e_device')
    if titular:
        if solicitud_remota:
            if (solicitud_remota.estado != 'procesando' or str(solicitud_remota.device_id) != titular
                    or str(solicitud_remota.cuenta_id) != cuenta.get('pos_id')
                    or solicitud_remota.pk != datos['operacion_id']):
                raise ConflictoWeb('La confirmación no corresponde a esta cuenta.')
        elif datos.get('contingencia_confirmada') is True:
            if datos.get('parcial') or not cuenta.get('pos_id'):
                raise ConflictoWeb('En contingencia se cobra la cuenta completa.')
            from pedidos.anulaciones_salon import _bloquear_pos
            from pedidos.anulaciones_remotas import verificar_contingencia, retirar_pendiente
            _bloquear_pos()
            solicitud = verificar_contingencia(mesa, datos.get('cuenta_pos_id'), cuenta,
                                                operacion_id=datos['operacion_id'])
            if solicitud:
                retirar_pendiente(solicitud)
        else:
            _comprobar_cobro_cruzado(titular, cuenta, datos)
    disponibles = {}
    for item in cuenta.get('items', []):
        k = _item_key(item)
        disponibles[k] = disponibles.get(k, 0) + _unidades(item)
    solicitados = {}
    for item in items:
        k = _item_key(item)
        solicitados[k] = solicitados.get(k, 0) + _unidades(item)
    for k, cantidad in solicitados.items():
        if cantidad > disponibles.get(k, 0):
            raise ConflictoWeb('Los productos de la mesa cambiaron en otra caja. Actualizá antes de cobrar.')
    if titular and solicitados != disponibles:
        raise ConflictoWeb('El cobro cruzado requiere cobrar la cuenta completa.')
    return registro, solicitados


def _comprobar_cobro_cruzado(titular, cuenta, datos):
    if not getattr(settings, 'STERAK_COBRO_CRUZADO_WEB', False):
        raise ConflictoWeb('El cobro cruzado está deshabilitado.')
    if (not getattr(settings, 'STERAK_6F12E_PILOTO', False)
            or not getattr(settings, 'STERAK_6F12F_COBROS_SERVIDOR', False)
            or not getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False)):
        raise ConflictoWeb('El servidor de cobros compartidos aún no está disponible.')
    if any(item.get('origen') == 'web' and not item.get('qr_mesa') for item in cuenta.get('items', [])):
        raise ConflictoWeb('La mesa tiene un pedido QR pendiente de conciliación.')
    if (datos.get('parcial') is True or not cuenta.get('pos_id')
            or str(datos.get('cuenta_pos_id') or '') != cuenta['pos_id']):
        raise ConflictoWeb('Actualizá la mesa y seleccioná el cobro completo.')
    try:
        equipo = UUID(titular)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ConflictoWeb('La caja de origen no tiene una identidad válida.') from exc
    instalacion = WebInstallation.objects.get(pk=1).instance_id
    vigente = DesktopRegisteredDevice.objects.filter(
        device_uid=equipo, installation_id=instalacion, revoked_at__isnull=True, token__active=True,
    ).exists()
    central = Desktop6f12ManagedDevice.objects.filter(
        device_id=equipo, installation_id=instalacion, activated=True,
        cobro_central_verificado__gte=timezone.now() - timedelta(seconds=90),
    ).exists()
    if not (vigente and central):
        raise ConflictoWeb('La caja de origen debe estar conectada con Cobros online activado.')


def confirmar_cobro(registro, mesa, solicitados):
    """Modifica snapshot en la misma transacción que Pedido y CuentaCorriente."""
    estado = dict(registro.datos or {})
    cuenta = dict(estado[mesa])
    restantes = dict(solicitados)
    lineas = []
    total = Decimal('0')
    for item in cuenta['items']:
        k = _item_key(item)
        cantidad = _unidades(item)
        cobrar = min(cantidad, restantes.get(k, 0))
        restantes[k] = restantes.get(k, 0) - cobrar
        if cantidad > cobrar:
            linea = dict(item)
            linea['cantidad'] = cantidad - cobrar
            linea['seleccionado'] = False
            linea['cant_pagar'] = 1
            lineas.append(linea)
            total += Decimal(str(item['precio'])) * (cantidad - cobrar)
    if any(restantes.values()):
        raise ValueError('No se pudo conciliar el cobro compartido')
    cuenta['items'] = lineas
    cuenta['total'] = float(total)
    if lineas:
        cuenta['pos_cobro_parcial'] = True
    else:
        for campo in ('pos_id', 'pos_cobro_parcial', 'pos_legada', '_sf12e_device'):
            cuenta.pop(campo, None)
    if not lineas:
        cuenta['mozo_id'] = None
        cuenta['mozo_nombre'] = ''
        for field in ('ticket_estado', 'ticket_firma', 'ticket_id'):
            cuenta.pop(field, None)
    estado[mesa] = cuenta
    registro.datos = estado
    registro.version += 1
    registro.save(update_fields=['datos', 'version', 'modificado'])
    return registro.version


class ConflictoWeb(ValueError):
    """409 preventivo: no modificar ventas ante snapshot obsoleto."""
