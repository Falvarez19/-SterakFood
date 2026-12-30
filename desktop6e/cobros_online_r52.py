"""SterakFood 6F12F R5.2: puente protegido de cobro ONLINE desde Desktop.

La venta se crea SOLO en Neon. SQLite conserva comandas; nunca crea Pedidos
locales ni marca dinero en caja local. Reintentos consultan el acuse remoto con
el MISMO identificador antes de intentar otro POST.

Requiere consentimiento de activacion posterior: flags Desktop y servidor.
"""
from __future__ import annotations

import json
import logging
import re
from decimal import Decimal, InvalidOperation
from uuid import UUID

import requests
import time
from django.conf import settings
from django.http import JsonResponse

from desktop6c.models import DesktopLink
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.models import Desktop6eDevice
from desktop6e.cobros_6f12f import _validar_solicitud, RechazoCobro
from desktop6e.preflight_cobro_6f12f import revisar_mesa, PreflightNoListo
from pedidos.models import RespaldoMesasLocal

LOG = logging.getLogger(__name__)
MEDIOS = ('efectivo', 'debito', 'mercadopago')
MAX_BODY = 45000
MAX_RESPONSE = 16000


class CobroR52Bloqueado(ValueError):
    def __init__(self, mensaje, status=409):
        self.status = status
        super().__init__(mensaje)


def _json(data, status=200):
    response = JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _identificador(valor):
    if not isinstance(valor, str) or not re.fullmatch(r'[a-fA-F0-9]{32}|[a-fA-F0-9-]{36}', valor):
        raise CobroR52Bloqueado('Identificador de cobro inválido; no se envió el pago.', 400)
    try:
        uid = str(UUID(valor))
    except (ValueError, AttributeError) as exc:
        raise CobroR52Bloqueado('Identificador de cobro inválido.', 400) from exc
    if valor.lower() not in (uid, uid.replace('-', '')):
        raise CobroR52Bloqueado('Identificador de cobro no canónico.', 400)
    return uid


def _centavos(precio):
    try:
        valor = Decimal(str(precio))
    except (TypeError, ValueError, InvalidOperation) as exc:
        raise CobroR52Bloqueado('Precio inválido en la cuenta.') from exc
    if not valor.is_finite() or valor < 0 or valor > Decimal('99999999.99') or valor.as_tuple().exponent < -2:
        raise CobroR52Bloqueado('Precio inválido en la cuenta.')
    return format(valor, '.2f')


def _filas(items):
    """Compara íntegra la mesa del navegador y del respaldo; no admite parciales."""
    if not isinstance(items, list) or not 1 <= len(items) <= 250:
        raise CobroR52Bloqueado('Mesa vacía o demasiados productos.')
    result = []
    for item in items:
        if not isinstance(item, dict) or (item.get('qr_mesa') is not True and
                                          (item.get('origen') == 'web' or item.get('detalle_id'))):
            raise CobroR52Bloqueado('Pedidos QR o parciales no habilitados en R5.2.')
        pid, qty = item.get('producto_id'), item.get('cantidad')
        if type(pid) is not int or pid <= 0 or type(qty) is not int or qty <= 0 or qty > 1000:
            raise CobroR52Bloqueado('Renglón o cantidad no válida.')
        result.append((pid, str(item.get('codigo') or '')[:80], qty, _centavos(item.get('precio'))))
    return sorted(result)


def _datos_pago(request):
    if request.content_type != 'application/json' or len(request.body) > MAX_BODY:
        raise CobroR52Bloqueado('Solicitud de cobro demasiado grande o incompatible.', 400)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeError) as exc:
        raise CobroR52Bloqueado('Solicitud de cobro inválida.', 400) from exc
    if not isinstance(data, dict):
        raise CobroR52Bloqueado('Datos de cobro inválidos.', 400)
    mesa = data.get('mesa')
    if not isinstance(mesa, str) or not mesa.isascii() or not mesa.isdecimal() or str(int(mesa)) != mesa or not 1 <= int(mesa) <= 200:
        raise CobroR52Bloqueado('Mesa inválida.', 400)
    medio = data.get('tipo_pago')
    if medio not in MEDIOS:
        raise CobroR52Bloqueado('R5.2 solo permite efectivo, débito y Mercado Pago; cuentas corrientes después.')
    if data.get('modo_fiscal') is not False or data.get('cuenta_corriente_id') not in (None, 0, ''):
        raise CobroR52Bloqueado('R5.2 no permite cuentas corrientes ni emisión fiscal.')
    op_id = _identificador(data.get('operacion_id'))
    filas = _filas(data.get('items'))
    return data, mesa, medio, op_id, filas


def _conexion():
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not device:
        raise CobroR52Bloqueado('Este equipo no está vinculado con Neon.')
    try:
        base = clean_server_url(link.server_url)
        token = decrypt_token(link.token_ciphertext)
    except (ValueError, OSError) as exc:
        raise CobroR52Bloqueado('Vinculación de Desktop inválida.') from exc
    return base, link, device, {
        'Authorization': 'Bearer ' + token,
        'X-Sterak-Device': str(device.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
        'Accept': 'application/json',
    }


def _respuesta_remota(resp):
    if len(resp.content) > MAX_RESPONSE:
        raise CobroR52Bloqueado('Respuesta de Neon demasiado grande.', 503)
    try:
        obj = resp.json()
    except ValueError as exc:
        raise CobroR52Bloqueado('Neon devolvió una respuesta inválida.', 503) from exc
    if not isinstance(obj, dict):
        raise CobroR52Bloqueado('Formato remoto incompatible.', 503)
    return obj


def _estado(base, headers, op_id):
    """GET de confirmacion idempotente. Nunca realiza POST ni genera otra venta.

    # SF_R8_ESTADO_COBRO_GET_RESILIENTE
    Un timeout no demuestra cobro ausente. Intentar de nuevo el MISMO UUID
    (solo GET) ayuda si Render arranco tras un periodo de inactividad.
    """
    url = base + '/desktop/api/v1/cobros-6f12f/estado/' + op_id + '/'
    ultimo_fallo = None
    # Estos plazos son exclusivamente para el GET protegido de solo lectura.
    for intento, timeout in enumerate(((8, 35), (8, 45))):
        try:
            with requests.get(url, headers=headers, timeout=timeout,
                              allow_redirects=False) as resp:
                if resp.status_code == 200:
                    estado = _respuesta_remota(resp)
                    if estado.get('status') != 'ok' or type(estado.get('confirmado')) is not bool:
                        raise CobroR52Bloqueado('Acuse remoto incompatible.', 503)
                    return estado
                # Solo respuestas temporales del servidor justifican repetir un GET.
                if resp.status_code in (502, 503, 504):
                    ultimo_fallo = 'HTTP %s' % resp.status_code
                else:
                    raise CobroR52Bloqueado(
                        'Render rechazo la consulta de cobro (HTTP %s). '
                        'Revisa autorizacion, version web e historial.' % resp.status_code, 503)
        except requests.exceptions.SSLError as exc:
            LOG.warning('R8: fallo de certificado TLS al consultar acuse: %s', type(exc).__name__)
            raise CobroR52Bloqueado(
                'Error de certificado HTTPS con Neon. Revisar historial antes de reintentar.', 503) from exc
        except requests.exceptions.ProxyError as exc:
            LOG.warning('R8: error de proxy consultando acuse: %s', type(exc).__name__)
            raise CobroR52Bloqueado(
                'El proxy impide consultar Neon. Revisa proxy, VPN o antivirus.', 503) from exc
        except requests.exceptions.RequestException as exc:
            ultimo_fallo = type(exc).__name__
            LOG.warning('R8: GET estado de cobro fallido: %s (intento %d/2)',
                        ultimo_fallo, intento + 1)
        if intento == 0:
            # Solo lectura. Nunca se repite un POST ni cambia el UUID.
            time.sleep(1)
    raise CobroR52Bloqueado(
        'No se pudo verificar el estado del cobro en Neon (%s). '
        'Podria estar registrado: revisa historial antes de reintentar.' % (ultimo_fallo or 'sin respuesta'), 503)


def _validar_ack(ack, op_id, mesa, medio, total):
    if (not isinstance(ack, dict) or ack.get('status') != 'ok' or
            ack.get('contabilizado_en_neon') is not True or
            ack.get('operacion_id') != op_id or
            ack.get('mesa') != mesa or ack.get('tipo_pago') != medio or
            type(ack.get('pedido_id')) is not int or ack['pedido_id'] <= 0 or
            type(ack.get('web_shared_version')) is not int):
        raise CobroR52Bloqueado('Confirmación remota no coincide; revisar el historial.', 503)
    try:
        valor = Decimal(str(ack.get('total')))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise CobroR52Bloqueado('Total de acuse inválido.', 503) from exc
    if not valor.is_finite() or valor != total:
        raise CobroR52Bloqueado('Total remoto no coincide; revisar el historial.', 503)
    return ack


def _caja_confirmada(ack):
    """Explicitar que el registro central nunca agrega venta en SQLite."""
    return {**ack, 'caja_origen': 'neon', 'cobro_desktop_r52': True}


def estado_cobro_desktop_r52(operacion):
    try:
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CobroR52Bloqueado('Solo disponible en Desktop.', 403)
        op_id = _identificador(operacion)
        base, _, _, headers = _conexion()
        remoto = _estado(base, headers, op_id)
        if remoto['confirmado']:
            cobro = remoto.get('cobro')
            # El GET solo retorna un acuse central probado, nunca un resultado inventado.
            if not isinstance(cobro, dict) or cobro.get('operacion_id') != op_id or cobro.get('contabilizado_en_neon') is not True:
                raise CobroR52Bloqueado('Acuse remoto incompleto.', 503)
            return _json({'status': 'ok', 'confirmado': True, 'cobro': _caja_confirmada(cobro)})
        return _json({'status': 'ok', 'confirmado': False})
    except CobroR52Bloqueado as exc:
        return _json({'status': 'error', 'mensaje': str(exc)}, exc.status)


def cobrar_desktop_r52(request):
    try:
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False) or not getattr(settings, 'STERAK_6F12E_PILOTO', False):
            raise CobroR52Bloqueado('Cobro central R5.2 solo en Desktop piloto.', 403)
        if not getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False):
            raise CobroR52Bloqueado('R5.2 instalado en modo protegido; cobros online todavía deshabilitados.')
        data, mesa, medio, op_id, filas_navegador = _datos_pago(request)
        base, link, device, headers = _conexion()
        total_navegador = sum(Decimal(p) * q for _, _, q, p in filas_navegador)

        # Antes de todo POST, recuperar acuse tras caída de red de una venta
        # YA confirmada: no volver a ejecutar preflight sobre una mesa cerrada.
        consulta = _estado(base, headers, op_id)
        if consulta['confirmado']:
            ack = _validar_ack(consulta.get('cobro'), op_id, mesa, medio, total_navegador)
            return _json(_caja_confirmada(ack))

        try:
            apto = revisar_mesa(mesa, exigir_cobros_habilitados=True)
        except PreflightNoListo as exc:
            raise CobroR52Bloqueado(str(exc)) from exc
        if apto['total'] != format(total_navegador, '.2f'):
            raise CobroR52Bloqueado('El total del navegador difiere del comprobado en Neon.')
        registro = RespaldoMesasLocal.objects.filter(pk=1).first()
        if not registro or not isinstance(registro.datos, dict):
            raise CobroR52Bloqueado('Mesa sin respaldo local.')
        cuenta = registro.datos.get(mesa)
        if not isinstance(cuenta, dict) or _filas(cuenta.get('items')) != filas_navegador:
            raise CobroR52Bloqueado('La mesa del navegador no coincide con SQLite. Sin cobros.')
        if apto['version_sqlite'] != registro.version:
            raise CobroR52Bloqueado('La mesa cambió mientras se validaba; no se cobró.')

        payload = {
            'schema': 1, 'installation_id': str(link.web_instance_id),
            'device_id': str(device.uid), 'operacion_id': op_id,
            'mesa': mesa, 'expected_version': apto['version_neon'],
            'tipo_pago': medio, 'total_esperado': apto['total'],
        }
        try:
            _validar_solicitud(payload)
        except RechazoCobro as exc:
            raise CobroR52Bloqueado('El contrato de cobro fue rechazado: ' + str(exc)) from exc
        headers = {**headers, 'Content-Type': 'application/json'}
        try:
            with requests.post(base + '/desktop/api/v1/cobros-6f12f/', json=payload,
                               headers=headers, timeout=(5, 14), allow_redirects=False) as resp:
                answer = _respuesta_remota(resp)
                if resp.status_code == 200:
                    return _json(_caja_confirmada(_validar_ack(
                        answer, op_id, mesa, medio, total_navegador)))
                if resp.status_code in (400, 403, 404, 409, 413):
                    # El receptor rechazó la solicitud; no se libera la mesa.
                    raise CobroR52Bloqueado(str(answer.get('mensaje') or 'Cobro remoto bloqueado.')[:190],
                                             409 if resp.status_code == 409 else resp.status_code)
        except requests.RequestException:
            # Timeout no demuestra que el cobro NO ocurrió. Consultar UUID.
            LOG.warning('R5.2: conexión interrumpida durante confirmación central')
        # Si el servidor falló con 5xx también consultar el mismo UUID.
        consulta = _estado(base, headers, op_id)
        if consulta['confirmado']:
            return _json(_caja_confirmada(_validar_ack(
                consulta.get('cobro'), op_id, mesa, medio, total_navegador)))
        raise CobroR52Bloqueado('Cobro sin confirmación central. NO repitas con otro ID; revisá el historial.', 503)
    except CobroR52Bloqueado as exc:
        return _json({'status': 'error', 'mensaje': str(exc)}, exc.status)
    except (ValueError, TypeError, OSError) as exc:
        LOG.warning('R5.2: fallo de validación (%s)', exc.__class__.__name__)
        return _json({'status': 'error', 'mensaje': 'No se confirmó el cobro. Revisá el historial.'}, 503)
