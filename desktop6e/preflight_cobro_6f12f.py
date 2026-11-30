"""6F.12F R3: comprobación NO DESTRUCTIVA antes de construir el cliente de cobros.

No hace POST, no crea UUID de cobro, no registra Pedido, ni cierra mesas.
El cliente real de cobro y las operaciones offline NO se activan en R3.
"""
from __future__ import annotations

from decimal import Decimal

import requests
from django.conf import settings
from django.db import close_old_connections

from desktop6c.models import DesktopLink, RemoteObjectMap
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
from desktop6e.bidirectional_client_6f12e import _ocupadas, ConflictoSync
from desktop6e.cobros_6f12f import _lineas_mesa, _mesa_cobrable_por_dispositivo, RechazoCobro
from pedidos.models import RespaldoMesasLocal


class PreflightNoListo(RuntimeError):
    """No se permite cobrar: el diagnóstico detectó un estado no conciliado."""


def _mesa(numero):
    numero = str(numero)
    if not numero.isascii() or not numero.isdecimal() or numero != str(int(numero)) or not 1 <= int(numero) <= 200:
        raise PreflightNoListo('Ingresá una mesa entre 1 y 200, sin ceros iniciales.')
    return numero


def _snapshot_mesa(mesa, cuenta, mapeo=None):
    """Comparación con las reglas del sincronizador 6F.12E, sin campos de UI."""
    try:
        proyeccion = _ocupadas({mesa: cuenta}, mapeo)
    except (ValueError, TypeError, ConflictoSync) as exc:
        raise PreflightNoListo('No se pudo conciliar el catálogo o los renglones de la mesa.') from exc
    actual = proyeccion.get(mesa)
    if actual is None:
        raise PreflightNoListo('La mesa no tiene consumos para cobrar.')
    actual.pop('_sf12e_device', None)
    return actual


def _consultar_json(url, headers):
    try:
        with requests.get(url, headers=headers, timeout=(5, 15), allow_redirects=False) as resp:
            if resp.status_code != 200:
                raise PreflightNoListo('Render no respondió el diagnóstico (HTTP %s).' % resp.status_code)
            if len(resp.content) > 900_000:
                raise PreflightNoListo('Respuesta demasiado grande de Render.')
            data = resp.json()
    except requests.RequestException as exc:
        raise PreflightNoListo('Sin conexión confirmada con Render; no habilitar cobros.') from exc
    except (UnicodeError, ValueError) as exc:
        raise PreflightNoListo('Respuesta de Render inválida.') from exc
    if not isinstance(data, dict):
        raise PreflightNoListo('El servidor devolvió un formato inesperado.')
    return data


def revisar_mesa(numero, *, exigir_cobros_habilitados=False):
    # SF_6F12F_R52_ONLINE: el diagnóstico R3 sigue esperando False por defecto.
    """Lee únicamente SQLite local y las dos API GET protegidas de Render."""
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        raise PreflightNoListo('Este diagnóstico se ejecuta solo en Desktop.')
    if not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        raise PreflightNoListo('El piloto 6F.12E no está activo en esta PC.')
    mesa = _mesa(numero)
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    checkpoint = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    registro = RespaldoMesasLocal.objects.filter(pk=1).first()
    if not link or not device:
        raise PreflightNoListo('Vinculá Desktop antes de comprobar cobros.')
    if not checkpoint or not checkpoint.inicializado or checkpoint.conflict:
        raise PreflightNoListo('Sincronización 6F.12E pendiente o en conflicto.')
    if not registro or not isinstance(registro.datos, dict) or mesa not in registro.datos:
        raise PreflightNoListo('Mesa no disponible en SQLite local.')
    if checkpoint.local_version != registro.version:
        raise PreflightNoListo('Comanda local todavía no sincronizada con Neon.')

    server = clean_server_url(link.server_url)
    bearer = 'Bearer ' + decrypt_token(link.token_ciphertext)
    cabeceras = {'Authorization': bearer, 'X-Sterak-Device': str(device.uid),
                 'X-Sterak-Installation': str(link.web_instance_id),
                 'Accept': 'application/json'}
    status = _consultar_json(server + '/desktop/api/v1/cobros-6f12f/', cabeceras)
    if (status.get('status') != 'ok' or status.get('schema') != 1
            or status.get('installation_id') != str(link.web_instance_id)
            or status.get('device_id') != str(device.uid)
            or status.get('postgresql') is not True):
        raise PreflightNoListo('El receptor R2 no verificó identidad o PostgreSQL.')
    if status.get('cobros_habilitados') is not bool(exigir_cobros_habilitados):
        raise PreflightNoListo('La activación del receptor de cobros no coincide con el modo requerido.')

    remoto = _consultar_json(server + '/desktop/api/v1/mesas-sync-6f12e/', cabeceras)
    if (remoto.get('status') != 'ok' or remoto.get('installation_id') != str(link.web_instance_id)
            or type(remoto.get('version')) is not int or not isinstance(remoto.get('cuentas'), dict)):
        raise PreflightNoListo('La respuesta compartida 6F.12E es incompatible.')
    if remoto['version'] != checkpoint.remote_version:
        raise PreflightNoListo('Neon cambió; esperá la siguiente sincronización de comandas.')
    remota = remoto['cuentas'].get(mesa)
    # SF_R7_COBROS_MESA_COMPARTIDA_SIN_DUENO
    # El servidor debe anunciar explicitamente el modo directo. Una mesa
    # sin duenio NO es cobrable en el piloto anterior.
    aceptar_sin_dueno = (
        exigir_cobros_habilitados is True
        and status.get('cobros_directos') is True
    )
    if not _mesa_cobrable_por_dispositivo(
            remota, device.uid, admitir_sin_dueno=aceptar_sin_dueno):
        raise PreflightNoListo('Mesa asignada a otra PC, cerrada o sin cobros directos.')

    mapeo = dict(RemoteObjectMap.objects.filter(kind='producto').values_list('local_id', 'remote_id'))
    cuenta_local = _snapshot_mesa(mesa, registro.datos[mesa], mapeo)
    cuenta_remota = _snapshot_mesa(mesa, remota)
    if cuenta_local != cuenta_remota:
        raise PreflightNoListo('Desktop y Neon no tienen exactamente la misma comanda.')
    try:
        lineas, total = _lineas_mesa(remota)
    except RechazoCobro as exc:
        raise PreflightNoListo('El receptor no admite esta comanda: ' + str(exc)) from exc
    # Verificar que los datos no cambiaron mientras esperábamos HTTP.
    close_old_connections()
    checkpoint_nuevo = Desktop6f12SyncCheckpoint.objects.get(pk=checkpoint.pk)
    registro_nuevo = RespaldoMesasLocal.objects.get(pk=registro.pk)
    if (checkpoint_nuevo.conflict or checkpoint_nuevo.local_version != registro_nuevo.version
            or checkpoint_nuevo.remote_version != remoto['version']
            or registro_nuevo.version != registro.version):
        raise PreflightNoListo('Se modificó SQLite durante el diagnóstico. Reintentá.')
    return {'mesa': mesa, 'cantidad_renglones': len(lineas), 'total': format(total, '.2f'),
            'version_neon': remoto['version'], 'version_sqlite': registro.version,
            'cobros_habilitados': bool(exigir_cobros_habilitados), 'ventas_creadas': 0}
