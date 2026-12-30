"""SterakFood 6F.12F R2: receptor de cobro Desktop ONLINE en Neon.

IMPORTANTE: solo servidor PostgreSQL, DESACTIVADO por defecto. Esta etapa
NO cambia UI, no cobra offline, no emite CAE y no habilita cuenta corriente.

Un unico transaction.atomic() confirma: Pedido, DetallePedido, estado de mesa y
acuse idempotente. version global CAS en WebSharedSalon bloquea otra caja.
"""
from __future__ import annotations

import hashlib
import json
import logging
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desktop6c.api import _authenticate, _denied
from desktop6c.models import WebInstallation, DesktopRegisteredDevice
from desktop6e.models import Desktop6f12ManagedDevice, WebSharedSalon
from pedidos.models import Pedido, DetallePedido, Producto, OperacionCobroSalon

LOG = logging.getLogger(__name__)
SCHEMA = 1
MAX_BODY = 8_192
MAX_LINEAS = 250
CENTAVOS = Decimal('0.01')
MEDIOS = {'efectivo', 'debito', 'mercadopago'}
PAYLOAD_KEYS = {'schema', 'installation_id', 'device_id', 'operacion_id', 'mesa',
                'expected_version', 'tipo_pago', 'total_esperado'}


class RechazoCobro(ValueError):
    def __init__(self, mensaje, status=409):
        self.status = status
        super().__init__(mensaje)


def _respuesta(datos, status=200):
    resp = JsonResponse(datos, status=status)
    resp['Cache-Control'] = 'no-store, private'
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


def _disponible():
    return (not getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and connection.vendor == 'postgresql'
            and bool(getattr(settings, 'STERAK_WEB_MESAS_COMPARTIDAS', False))
            and bool(getattr(settings, 'STERAK_6F12E_PILOTO', False))
            and bool(getattr(settings, 'STERAK_6F12F_COBROS_SERVIDOR', False)))


# SF_6F12F_R53_GUARDAS: permite cobros SOLO para un equipo y mesa piloto.
def _piloto_r53():
    equipo = str(getattr(settings, 'STERAK_6F12F_R53_PILOTO_EQUIPO', '') or '').strip().lower()
    mesa = str(getattr(settings, 'STERAK_6F12F_R53_PILOTO_MESA', '') or '').strip()
    try:
        if str(UUID(equipo)) != equipo:
            return None
    except (TypeError, AttributeError, ValueError):
        return None
    if (not mesa.isascii() or not mesa.isdecimal() or
            str(int(mesa)) != mesa or not 1 <= int(mesa) <= 200):
        return None
    return equipo, mesa


def _disponible_r53(equipo, mesa=None):
    """Only authenticated, registered and managed Desktop identities reach here.

    Direct mode is explicitly enabled in Render; the original single-table
    pilot remains the default until deployment and health checks succeed.
    """
    if not _disponible():
        return False
    if getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False):
        return mesa is None or (isinstance(mesa, str) and mesa.isascii() and
            mesa.isdecimal() and str(int(mesa)) == mesa and 1 <= int(mesa) <= 200)
    piloto = _piloto_r53()
    return bool(piloto and str(equipo) == piloto[0] and
                (mesa is None or str(mesa) == piloto[1]))


# SF_R7_COBROS_MESA_COMPARTIDA_SIN_DUENO
# Una mesa compartida sin titular puede cobrarse desde una PC autorizada SOLO
# con cobros directos activos. Mesas de otra PC siguen protegidas siempre.
def _mesa_cobrable_por_dispositivo(cuenta, equipo, *, admitir_sin_dueno=False):
    if not isinstance(cuenta, dict):
        return False
    titular = cuenta.get('_sf12e_device')
    if titular == str(equipo):
        return True
    return admitir_sin_dueno is True and titular in (None, '')


def _uuid(valor):
    if not isinstance(valor, str):
        raise RechazoCobro('Identificador UUID inválido.', 400)
    try:
        uid = UUID(valor)
    except (ValueError, AttributeError):
        raise RechazoCobro('Identificador UUID inválido.', 400)
    if str(uid) != valor.lower():
        raise RechazoCobro('Identificador UUID no canónico.', 400)
    return uid


def _importe(valor):
    if not isinstance(valor, str) or len(valor) > 30:
        raise RechazoCobro('El importe debe enviarse como texto decimal.', 400)
    try:
        result = Decimal(valor)
    except (InvalidOperation, ValueError):
        raise RechazoCobro('Importe inválido.', 400)
    if (not result.is_finite() or result <= 0 or result > Decimal('999999999.99')
            or result != result.quantize(CENTAVOS)):
        raise RechazoCobro('Importe fuera de rango o con más de dos decimales.', 400)
    return result


def _validar_solicitud(data):
    if not isinstance(data, dict) or set(data) != PAYLOAD_KEYS:
        raise RechazoCobro('Estructura de cobro incompatible.', 400)
    if type(data['schema']) is not int or data['schema'] != SCHEMA:
        raise RechazoCobro('Protocolo de cobro incompatible.', 400)
    instalacion = _uuid(data['installation_id'])
    equipo = _uuid(data['device_id'])
    op_id = _uuid(data['operacion_id'])
    mesa = data['mesa']
    if (not isinstance(mesa, str) or not mesa.isdecimal() or
            not 1 <= int(mesa) <= 200 or mesa != str(int(mesa))):
        raise RechazoCobro('Mesa inválida.', 400)
    version = data['expected_version']
    if type(version) is not int or version < 0 or version >= 2**63 - 1:
        raise RechazoCobro('Versión de mesas inválida.', 400)
    medio = data['tipo_pago']
    if not isinstance(medio, str) or medio not in MEDIOS:
        raise RechazoCobro('R2 solo admite efectivo, débito y Mercado Pago.', 400)
    total = _importe(data['total_esperado'])
    firma = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                 separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()
    return instalacion, equipo, op_id, mesa, version, medio, total, firma


def _lineas_mesa(cuenta):
    """Validar importes desde Neon, nunca confiar en precios enviados por Desktop."""
    if not isinstance(cuenta, dict):
        raise RechazoCobro('La mesa no está abierta en Neon.')
    items = cuenta.get('items')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINEAS:
        raise RechazoCobro('La comanda está vacía o tiene demasiados productos.')
    lineas = []
    total = Decimal('0')
    for item in items:
        if not isinstance(item, dict) or (item.get('qr_mesa') is not True and
                                          (item.get('origen') == 'web' or item.get('detalle_id'))):
            raise RechazoCobro('Pedido QR o renglón inválido: requiere conciliación manual.')
        pid = item.get('producto_id')
        qty = item.get('cantidad')
        if type(pid) is not int or pid < 1 or type(qty) is not int or not 1 <= qty <= 1000:
            raise RechazoCobro('El producto o su cantidad no es válido.')
        try:
            precio = Decimal(str(item.get('precio')))
        except (InvalidOperation, TypeError, ValueError):
            raise RechazoCobro('Precio inválido.')
        if (not precio.is_finite() or precio < 0 or precio > Decimal('99999999.99')
                or precio != precio.quantize(CENTAVOS)):
            raise RechazoCobro('Precio inválido o con más de dos decimales.')
        lineas.append((pid, str(item.get('codigo') or '')[:80], qty, precio))
        total += qty * precio
    if total <= 0 or total > Decimal('99999999.99'):
        raise RechazoCobro('Total de la comanda inválido.')
    return lineas, total


def _identidad_registrada(request, credencial):
    """Identidad de equipo vinculado, sin otorgar permisos de cobro ni de piloto."""
    try:
        equipo = _uuid(request.headers.get('X-Sterak-Device'))
        instalacion = _uuid(request.headers.get('X-Sterak-Installation'))
    except RechazoCobro:
        raise RechazoCobro('Faltan identificadores de equipo.', 403)
    web = WebInstallation.objects.filter(pk=1).first()
    if not web or web.instance_id != instalacion:
        raise RechazoCobro('Equipo de otro restaurante o instalación no configurada.', 403)
    reg = DesktopRegisteredDevice.objects.filter(
        token=credencial, device_uid=equipo, installation_id=instalacion,
        revoked_at__isnull=True).first()
    if not reg:
        raise RechazoCobro('Equipo no registrado o credencial revocada.', 403)
    return instalacion, equipo


def _identidad(request, credencial):
    instalacion, equipo = _identidad_registrada(request, credencial)
    gestionado = Desktop6f12ManagedDevice.objects.filter(
        device_id=equipo, installation_id=instalacion, token_label=credencial.label,
        activated=True).exists()
    if not gestionado:
        raise RechazoCobro('Equipo aún no incorporado al piloto de mesas.', 403)
    return instalacion, equipo


def _cobrar(data, instalacion, equipo):
    ins, dev, op_id, mesa, esperado, medio, total_esperado, firma = _validar_solicitud(data)
    if ins != instalacion or dev != equipo:
        raise RechazoCobro('La identidad de la operación no coincide.', 403)

    with transaction.atomic():
        # La primera consulta permite recuperar el acuse cuando se perdió HTTP 200.
        previa = OperacionCobroSalon.objects.select_for_update().filter(
            operacion_id=str(op_id)).first()
        if previa:
            if previa.firma != firma or not previa.respuesta:
                raise RechazoCobro('UUID reutilizado o cobro pendiente de verificar.')
            return {**previa.respuesta, 'reintento': True}

        # Bloqueo global: serializa cobros web, cobros Desktop y ediciones de mesa.
        estado = WebSharedSalon.objects.select_for_update().filter(pk=1).first()
        if not estado:
            raise RechazoCobro('No existe estado compartido de mesas.')
        # Releer después del bloqueo para el caso de dos reintentos simultáneos.
        previa = OperacionCobroSalon.objects.select_for_update().filter(
            operacion_id=str(op_id)).first()
        if previa:
            if previa.firma != firma or not previa.respuesta:
                raise RechazoCobro('UUID reutilizado o cobro pendiente de verificar.')
            return {**previa.respuesta, 'reintento': True}
        if estado.version != esperado:
            raise RechazoCobro('Otra caja modificó la comanda. No se realizó el cobro.')
        snapshot = estado.datos or {}
        cuenta = snapshot.get(mesa)
        # Propiedad con guarda: el cobro de mesa sin dueno es atomico.
        # Nunca permite cobrar una mesa asignada a otra PC.
        aceptar_sin_dueno = (
            bool(getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False))
            and _disponible_r53(equipo, mesa)
        )
        if not _mesa_cobrable_por_dispositivo(
                cuenta, equipo, admitir_sin_dueno=aceptar_sin_dueno):
            raise RechazoCobro('Mesa de otra PC, cerrada o sin autorizacion de cobro directo.')
        from pedidos.anulaciones_salon import validar_cuenta_para_cobro
        try:
            cuenta_pos_id = UUID(cuenta['pos_id']) if cuenta.get('pos_id') else None
            validar_cuenta_para_cobro(cuenta_pos_id)
        except (ValueError, TypeError) as exc:
            raise RechazoCobro(str(exc)) from exc
        lineas, total = _lineas_mesa(cuenta)
        if total != total_esperado:
            raise RechazoCobro('El total cambió. Comprobá los productos antes de cobrar.')

        # Validar que los ID son del catálogo WEB (no los ID SQLite Desktop).
        productos = Producto.objects.in_bulk([pid for pid, _, _, _ in lineas])
        # SF_R53C_VALIDAR_CODIGO_FALLBACK_NEON
        # Salón usa str(PK local) si el producto no tiene codigo_rapido. Cuando
        # Neon tampoco tiene codigo, el PK local NO debe compararse como si
        # fuese un código oficial: el ID Neon ya fue traducido por 6F.12E.
        # Para aceptar este caso exigimos ademas código numérico canónico y
        # el mismo nombre que el producto oficial; códigos definidos en Neon
        # siempre siguen requiriendo coincidencia exacta.
        for (pid, codigo, _, precio), item in zip(lineas, cuenta['items']):
            producto = productos.get(pid)
            if not producto:
                raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
            if precio != producto.precio:
                raise RechazoCobro('El precio del catálogo cambió. Revisá la comanda antes de cobrar.')
            codigo_web = str(producto.codigo_rapido or '')
            if codigo_web and codigo and codigo_web != codigo:
                raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
            if not codigo_web and codigo and not item.get('qr_mesa'):
                # Sin código en Neon, solo tolerar el fallback numérico local.
                # El nombre protege frente a un mapeo de ID accidentalmente errado.
                mismo_nombre = (str(item.get('nombre') or '').strip().casefold() ==
                                str(producto.nombre or '').strip().casefold())
                if not (codigo.isascii() and codigo.isdecimal() and
                        str(int(codigo)) == codigo and mismo_nombre):
                    raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
        from sterak_modules.qr_mesas import cerrar_desde_escritorio
        try:
            cerrar_desde_escritorio(cuenta, mesa, medio, str(cuenta.get('mozo_nombre') or '')[:100])
        except (ValueError, KeyError, TypeError) as exc:
            raise RechazoCobro('Revisá los pedidos QR antes de cobrar.') from exc
        # Si una fila falla, no se crean ni Pedido ni acuse.
        op = OperacionCobroSalon.objects.create(
            operacion_id=str(op_id), mesa=mesa, tipo_pago=medio, firma=firma, cuenta_pos_id=cuenta_pos_id)
        pedido = Pedido.objects.create(
            estado='listo', total=total, nombre_cliente='POS SALON',
            tipo_entrega='mesa', numero_mesa=mesa,
            mozo=str(cuenta.get('mozo_nombre') or '')[:100],
            tipo_pago=medio, punto_venta=None, impreso_caja=True)
        DetallePedido.objects.bulk_create([
            DetallePedido(pedido=pedido, producto=productos[pid], cantidad=qty,
                          precio_unitario=precio)
            for pid, _, qty, precio in lineas
        ])
        from sterak_modules.stock import register_sale
        register_sale(pedido)
        # Cierre total de la mesa. La siguiente sincronización 6F.12E la libera
        # en Desktop; si hubo edición simultánea, su merge disparará conflicto.
        nuevo_estado = dict(snapshot)
        nuevo_estado.pop(mesa, None)
        estado.datos = nuevo_estado
        estado.version += 1
        estado.save(update_fields=['datos', 'version', 'modificado'])
        # The GET sync publishes a signed-by-server closure marker (only hash).
        # Stale Desktop snapshots matching this exact paid bill cannot reopen it.
        from desktop6e.bidirectional_client_6f12e import _ocupadas
        cuenta_normalizada = _ocupadas({mesa: cuenta}).get(mesa)
        hash_cuenta = hashlib.sha256(json.dumps(cuenta_normalizada, sort_keys=True,
                            ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
        respuesta = {'status': 'ok', 'operacion_id': str(op_id),
                     'device_id': str(equipo), 'cuenta_hash': hash_cuenta,
                     'pedido_id': pedido.pk, 'mesa': mesa, 'total': str(total),
                     'tipo_pago': medio, 'web_shared_version': estado.version,
                     'contabilizado_en_neon': True, 'reintento': False}
        op.respuesta = respuesta
        op.save(update_fields=['respuesta'])
    return respuesta


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def api(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _respuesta({'status': 'error', 'mensaje': 'Solo servidor web.'}, 404)
    credencial = _authenticate(request)
    if not credencial:
        return _denied()
    try:
        instalacion, equipo = _identidad(request, credencial)
    except RechazoCobro as exc:
        return _respuesta({'status': 'error', 'mensaje': str(exc)}, exc.status)

    # SF_6F12F_R53_GUARDAS: un solo equipo y una sola mesa autorizados.
    habilitado = _disponible_r53(equipo)
    if request.method == 'GET':
        # Diagnóstico sin cobros; indica disponibilidad efectiva PARA este equipo.
        directos = bool(getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False))
        return _respuesta({'status': 'ok', 'schema': SCHEMA,
                          'installation_id': str(instalacion),
                          'device_id': str(equipo),
                          'postgresql': connection.vendor == 'postgresql',
                          'r53_guardas': 'equipos_vinculados' if directos else 'equipo_y_mesa',
                          'cobros_directos': bool(habilitado and directos),
                          'cobros_habilitados': bool(habilitado),
                          'modo': 'COBROS DIRECTOS ONLINE' if habilitado and directos else
                                  ('R5.3 PILOTO AUTORIZADO' if habilitado else 'COBROS BLOQUEADOS')})

    if not habilitado:
        return _respuesta({'status': 'error', 'mensaje':
                          'Cobros R5.3 deshabilitados o equipo fuera del piloto.'}, 409)
    if request.content_type != 'application/json' or len(request.body) > MAX_BODY:
        return _respuesta({'status': 'error', 'mensaje': 'Tipo o tamaño de solicitud inválido.'}, 400)
    try:
        data = json.loads(request.body.decode('utf-8'))
        if not _disponible_r53(equipo, data.get('mesa') if isinstance(data, dict) else ''):
            return _respuesta({'status': 'error', 'mensaje':
                              'Esta mesa o equipo no está autorizado para cobros online.'}, 409)
        resultado = _cobrar(data, instalacion, equipo)
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        if isinstance(exc, RechazoCobro):
            return _respuesta({'status': 'error', 'mensaje': str(exc)}, exc.status)
        return _respuesta({'status': 'error', 'mensaje': 'Solicitud inválida.'}, 400)
    except Exception:
        LOG.exception('Fallo en cobro 6F.12F R2 (no se confirma la operación)')
        return _respuesta({'status': 'error', 'mensaje':
                          'No se pudo confirmar el cobro. Conservá el mismo UUID y verificá el estado.'}, 500)
    return _respuesta(resultado)
