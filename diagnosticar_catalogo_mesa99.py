"""Diagnóstico no destructivo de códigos de productos en la mesa piloto 99.

No procesa cobros, no modifica bases ni edita archivos. Consulta SQLite y
Neon por GET autenticado; el servidor puede registrar la última consulta.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MESA = '99'
MAX_REMOTE_BYTES = 4 * 1024 * 1024


class Bloqueado(RuntimeError):
    pass


def _proyecto():
    aqui = Path(__file__).resolve().parent
    for p in (aqui, *aqui.parents):
        if (p / 'manage.py').is_file() and (p / 'SisPedidos' / 'settings_desktop.py').is_file():
            return p
    raise Bloqueado('Extraé esta carpeta dentro del proyecto de SterakFood, donde está manage.py.')


def _get(link, device, path):
    import requests
    from desktop6c.security import clean_server_url, decrypt_token
    try:
        base = clean_server_url(link.server_url)
        cabeceras = {
            'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
            'X-Sterak-Device': str(device.uid),
            'X-Sterak-Installation': str(link.web_instance_id),
            'Accept': 'application/json',
        }
        with requests.get(base + path, headers=cabeceras, timeout=(8, 65), allow_redirects=False) as resp:
            if resp.status_code != 200:
                raise Bloqueado('Render respondió HTTP %d en la consulta %s.' % (resp.status_code, path.split('/')[-2]))
            if len(resp.content) > MAX_REMOTE_BYTES:
                raise Bloqueado('Respuesta remota demasiado extensa; no se analizaron sus datos.')
            try:
                data = resp.json()
            except ValueError as exc:
                raise Bloqueado('Render no devolvió JSON válido.') from exc
            if not isinstance(data, dict):
                raise Bloqueado('Formato remoto inválido.')
            return data
    except requests.RequestException as exc:
        raise Bloqueado('No se pudo consultar Render: %s. No reintentes pagos.' % type(exc).__name__) from exc


def _clean_text(x):
    if x is None:
        return ''
    return str(x).strip()


def _linea_code(x):
    return _clean_text((x or {}).get('codigo'))


def clasificar(pid, code_mesa, products):
    p = products.get(pid)
    if p is None:
        return 'FALLA: el ID remoto no existe en el catálogo de Neon'
    catalogo_code = _clean_text(p.get('codigo'))
    if code_mesa and catalogo_code != code_mesa:
        if not catalogo_code:
            return 'FALLA: la mesa tiene un código, pero Neon no tiene código rápido'
        return 'FALLA: código de mesa distinto al código de producto en Neon'
    return 'OK: ID remoto y código de producto compatibles'


def diagnostico():
    raiz = _proyecto()
    sys.path.insert(0, str(raiz))
    os.chdir(raiz)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    import django
    django.setup()
    from django.conf import settings
    from control_exclusividad import exigir_desktop_cerrado
    exigir_desktop_cerrado()
    from desktop6c.models import DesktopLink, RemoteObjectMap
    from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
    from pedidos.models import RespaldoMesasLocal

    print('=== STERAKFOOD R5.3B - DIAGNÓSTICO CATÁLOGO MESA 99 ===', flush=True)
    print('SOLO LECTURA. Ningún POST, cobro, cambio de mesa, producto o configuración.', flush=True)
    if not settings.STERAK_DESKTOP_MODE:
        raise Bloqueado('Ejecutar exclusivamente en la PC con SterakFood Desktop.')
    link = DesktopLink.objects.first()
    dev = Desktop6eDevice.objects.filter(pk=1).first()
    ck = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    row = RespaldoMesasLocal.objects.filter(pk=1).first()
    if not all((link, dev, ck, row)):
        raise Bloqueado('Falta vínculo, equipo, checkpoint o respaldo local.')
    if not isinstance(row.datos, dict):
        raise Bloqueado('El respaldo SQLite no es un diccionario válido.')
    if ck.conflict or not ck.inicializado:
        raise Bloqueado('El checkpoint tiene conflicto o no está inicializado.')
    if ck.local_version != row.version:
        raise Bloqueado('SQLite cambió sin conciliarse. No pagar.')
    cuenta = row.datos.get(MESA)
    if not isinstance(cuenta, dict) or not isinstance(cuenta.get('items'), list):
        raise Bloqueado('La mesa 99 no está respaldada en SQLite con productos.')
    print('[OK] Mesa 99 encontrada en SQLite; %s productos.' % len(cuenta['items']), flush=True)
    print('[INFO] Versiones SQLite=%s / checkpoint Neon=%s.' % (row.version, ck.remote_version), flush=True)
    print('[INFO] GET autenticado del catálogo y mesas compartidas; sin imprimir URL/token.', flush=True)

    catalogo = _get(link, dev, '/desktop/api/v1/catalogo/')
    mesas = _get(link, dev, '/desktop/api/v1/mesas-sync-6f12e/')
    if catalogo.get('schema') != 1 or str(catalogo.get('installation_id')) != str(link.web_instance_id):
        raise Bloqueado('Catálogo de otra instalación o protocolo incompatible.')
    if mesas.get('status') != 'ok' or str(mesas.get('installation_id')) != str(link.web_instance_id):
        raise Bloqueado('Mesas compartidas incompatibles o de otra instalación.')
    if type(mesas.get('version')) is not int or mesas['version'] != ck.remote_version:
        raise Bloqueado('Neon cambió desde el checkpoint. No cobrar hasta conciliar.')
    remoto = mesas.get('cuentas')
    if not isinstance(remoto, dict) or not isinstance(remoto.get(MESA), dict):
        raise Bloqueado('La mesa 99 no existe en el snapshot actual de Neon.')
    remota = remoto[MESA]
    if str(remota.get('_sf12e_device') or '') != str(dev.uid):
        raise Bloqueado('La mesa 99 no está asignada a esta computadora.')
    remote_items = remota.get('items')
    if not isinstance(remote_items, list):
        raise Bloqueado('La mesa remota no trae productos compatibles.')
    if not isinstance(catalogo.get('productos'), list):
        raise Bloqueado('El catálogo no contiene la lista de productos.')
    historial = _get(link, dev, '/desktop/api/v1/historial-ventas-6f12f/')
    if (historial.get('status') != 'ok' or historial.get('origen') != 'neon'
            or not isinstance(historial.get('ventas'), list)):
        raise Bloqueado('Historial central no disponible. No repetir cobros.')
    ventas99 = [x for x in historial['ventas'] if isinstance(x, dict) and str(x.get('mesa')) == MESA]
    if ventas99:
        print('[ALERTA] El historial visible de Neon contiene %d venta(s) de mesa 99.' % len(ventas99), flush=True)
        print('  IDs centrales recientes de mesa 99: %s' % ', '.join(str(x.get('id')) for x in ventas99[:5]), flush=True)
        print('  NO repetir pago hasta conciliar venta(s) y UUID de operación.', flush=True)
    else:
        print('[INFO] No hay venta de mesa 99 en las últimas %d entradas visibles del historial.' % len(historial['ventas']), flush=True)
        print('       Esto NO prueba por sí solo que no exista un cobro pendiente.', flush=True)
    products = {p['id']: p for p in catalogo['productos'] if isinstance(p, dict) and type(p.get('id')) is int}
    links = list(RemoteObjectMap.objects.filter(kind='producto').values_list('local_id', 'remote_id'))
    maps = dict(links)
    if len(links) != len(maps):
        raise Bloqueado('Hay mapeos locales duplicados. No se pueden comparar los productos.')
    problemas = 0
    if len(cuenta['items']) != len(remote_items):
        print('[ALERTA] Cantidad de renglones distinta entre SQLite y Neon.', flush=True)
        problemas += 1
    for i, item in enumerate(cuenta['items'], start=1):
        if not isinstance(item, dict):
            problemas += 1
            print('[FALLA] Línea %d: formato inválido.' % i)
            continue
        pid = item.get('producto_id')
        code = _linea_code(item)
        try:
            pid_int = int(pid)
        except (ValueError, TypeError):
            pid_int = 0
        mapped = maps.get(pid_int)
        rem_item = remote_items[i - 1] if i <= len(remote_items) else {}
        r_pid = rem_item.get('producto_id') if isinstance(rem_item, dict) else None
        r_code = _linea_code(rem_item) if isinstance(rem_item, dict) else ''
        if type(r_pid) is not int:
            r_pid = None
        product = products.get(r_pid)
        estado = clasificar(r_pid, r_code, products)
        wrong_map = mapped is None or mapped != r_pid
        if wrong_map:
            estado = 'FALLA: mapeo SQLite/Neon ausente o distinto al snapshot de mesa'
        if code != r_code:
            estado = 'FALLA: código guardado en SQLite no coincide con la mesa de Neon'
        if estado.startswith('FALLA'):
            problemas += 1
        nombre = _clean_text(item.get('nombre'))[:70] or 'Sin nombre'
        catalogo_code = _clean_text(product.get('codigo')) if product else '<no existe>'
        print('\nLÍNEA %d: %s' % (i, nombre), flush=True)
        print('  ID SQLite=%s | ID mapeado Neon=%s | ID mesa Neon=%s' % (pid_int, mapped, r_pid), flush=True)
        print('  Código SQLite=%r | Código mesa Neon=%r | Código catálogo Neon=%r' % (code, r_code, catalogo_code), flush=True)
        print('  %s' % estado, flush=True)

    if problemas:
        print('\n[DIAGNÓSTICO] %s línea(s) con incompatibilidad. No realizar cobros.' % problemas, flush=True)
        print('6F12F_R53B_CATALOGO_INCOMPATIBLE', flush=True)
    else:
        print('\n[OK] ID y códigos compatibles entre mesa y catálogo en estas líneas.', flush=True)
        print('6F12F_R53B_CATALOGO_COMPATIBLE', flush=True)
    print('[IMPORTANTE] Se requiere CMD 56 OK antes del PRIMER cobro de prueba.', flush=True)
    print('[IMPORTANTE] El piloto admite un solo producto, una unidad y hasta ARS 30.000.', flush=True)
    if problemas or ventas99:
        raise Bloqueado('Diagnóstico con alertas: conservar mesa y no cobrar. Compartir resultado.')


if __name__ == '__main__':
    try:
        diagnostico()
    except Bloqueado as exc:
        print('[BLOQUEADO] ' + str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
    except Exception as exc:
        print('[BLOQUEADO] Fallo de diagnóstico (%s). No reintentar cobros.' % type(exc).__name__, file=sys.stderr, flush=True)
        sys.exit(1)
