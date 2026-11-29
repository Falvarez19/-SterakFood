#!/usr/bin/env python3
"""SterakFood 6F.12F R1: diagnostico NO destructivo, respaldo consistente SQLite.

No registra, borra ni transmite ventas. No cambia banderas ni claves.
Solo consulta APIs autenticadas via GET. Esas consultas pueden actualizar
metadatos tecnicos de ultimo acceso en el servidor.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import uuid4

MARCA = '6F12F_R1_AUDITORIA'


def raiz_proyecto():
    here = Path(__file__).resolve().parent
    for candidate in (here, here.parent):
        if (candidate / 'manage.py').is_file() and (candidate / 'SisPedidos').is_dir():
            return candidate
    raise RuntimeError('Ubicacion invalida: coloca esta carpeta dentro del proyecto junto a manage.py.')


def verificar_respaldo(source: Path) -> dict:
    """SQLite Online Backup API: replica consistente aun con WAL; nunca copia en caliente por shutil."""
    if not source.is_file() or source.stat().st_size <= 0:
        raise RuntimeError('SQLite local no existe o esta vacia. No se genero respaldo.')
    destdir = source.parent / 'respaldos_6f12f'
    destdir.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime('pre_cobros_%Y%m%d_%H%M%S_') + uuid4().hex[:8] + '.sqlite3'
    target = destdir / name
    src = None
    dst = None
    try:
        src = sqlite3.connect(str(source), timeout=15)
        src.execute('PRAGMA query_only=ON')
        dst = sqlite3.connect(str(target), timeout=15)
        src.backup(dst, pages=256, sleep=0.2)
        integrity = dst.execute('PRAGMA integrity_check').fetchone()
        if not integrity or integrity[0] != 'ok':
            raise RuntimeError('Respaldo no supera PRAGMA integrity_check.')
        dst.close()
        dst = None
        src.close()
        src = None
        if target.stat().st_size <= 0:
            raise RuntimeError('Respaldo vacio: se cancelo la auditoria.')
        return {'ok': True, 'archivo': target.name, 'bytes': target.stat().st_size,
                'integridad': 'ok', 'ubicacion': str(destdir)}
    except Exception:
        if target.exists():
            try:
                target.unlink()
            except OSError:
                pass
        raise
    finally:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()


def datos_remotos(link, device_id):
    """SOLO GET; nunca enviar datos contables o cambiar snapshots remotos."""
    import requests
    from desktop6c.security import clean_server_url, decrypt_token

    url = clean_server_url(link.server_url)
    token = decrypt_token(link.token_ciphertext)
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json',
               'X-Sterak-Device': str(device_id),
               'X-Sterak-Installation': str(link.web_instance_id)}
    endpoints = [
        ('receptor_6e', '/desktop/api/v1/operaciones/'),
        ('mesas_6f12e', '/desktop/api/v1/mesas-sync-6f12e/'),
    ]
    resultados = {}
    for key, path in endpoints:
        try:
            with requests.get(url + path, headers=headers, timeout=(6, 20),
                              allow_redirects=False) as resp:
                if len(resp.content) > 1_000_000:
                    resultados[key] = {'ok': False, 'error': 'respuesta_excesiva'}
                    continue
                if resp.status_code != 200:
                    resultados[key] = {'ok': False, 'http': resp.status_code}
                    continue
                body = resp.json()
                if not isinstance(body, dict):
                    resultados[key] = {'ok': False, 'error': 'json_invalido'}
                    continue
                if key == 'receptor_6e':
                    resultados[key] = {
                        'ok': bool(body.get('persistent_storage') is True and
                                   body.get('operations_receiver') is True and
                                   body.get('installation_id') == str(link.web_instance_id)),
                        'postgresql_persistente': body.get('persistent_storage') is True,
                        'receptor_eventos_6e': body.get('operations_receiver') is True,
                        'restaurante_coincide': body.get('installation_id') == str(link.web_instance_id),
                        'advertencia': '6E almacena eventos espejo; NO ventas contables',
                    }
                else:
                    cuentas = body.get('cuentas')
                    resultados[key] = {
                        'ok': bool(body.get('status') == 'ok' and
                                   type(body.get('version')) is int and
                                   isinstance(cuentas, dict) and
                                   body.get('installation_id') == str(link.web_instance_id)),
                        'version': body.get('version') if type(body.get('version')) is int else None,
                        'mesas_ocupadas': sum(bool(v.get('items')) for v in cuentas.values()
                                              if isinstance(v, dict)) if isinstance(cuentas, dict) else None,
                        'restaurante_coincide': body.get('installation_id') == str(link.web_instance_id),
                    }
        except (requests.RequestException, ValueError, UnicodeError) as exc:
            resultados[key] = {'ok': False, 'error': type(exc).__name__}
    return resultados


def ejecutar():
    root = raiz_proyecto()
    sys.path.insert(0, str(root))
    os.chdir(root)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    import django
    django.setup()
    from django.conf import settings
    from django.db import connection
    from django.db.models import Count
    from pedidos.models import (Pedido, OperacionCobroSalon, RespaldoMesasLocal,
                                MovimientoCuentaCorriente)
    from desktop6c.models import DesktopLink, RemoteObjectMap
    from desktop6e.models import (Desktop6eDevice, Desktop6eOutbox,
                                  Desktop6f12SyncCheckpoint)

    print('\n=== SterakFood 6F.12F R1 - AUDITORIA NO DESTRUCTIVA ===')
    informe = {'fase': MARCA, 'fecha_local': datetime.now().isoformat(timespec='seconds'),
               'recomendacion': 'NO HABILITAR COBROS CRUZADOS TODAVIA', 'revisiones': {},
               'alertas': []}
    r = informe['revisiones']
    r['desktop'] = bool(getattr(settings, 'STERAK_DESKTOP_MODE', False))
    r['6f12e_piloto'] = bool(getattr(settings, 'STERAK_6F12E_PILOTO', False))
    r['sqlite_local'] = connection.vendor == 'sqlite'
    if not r['desktop'] or not r['sqlite_local']:
        raise RuntimeError('Abortado: se esperaban settings_desktop y SQLite.')
    source = Path(settings.DATABASES['default']['NAME'])
    r['respaldo_sqlite'] = verificar_respaldo(source)
    print('[OK] Respaldo SQLite verificado: {} ({} bytes)'.format(
        r['respaldo_sqlite']['archivo'], r['respaldo_sqlite']['bytes']))

    pago_local = (root / 'pedidos' / 'views.py').read_text(encoding='utf-8')
    web_pago = (root / 'desktop6e' / 'web_shared_salon_6f12d.py').read_text(encoding='utf-8')
    r['bloqueo_cobro_piloto_desktop'] = (
        'SF_6F12E_PILOTO_COBROS_BLOQUEADOS' in pago_local and
        'cobros locales deshabilitados' in pago_local)
    r['bloqueo_cobro_desktop_en_web'] = 'SF_6F12E_PILOTO_BLOCK_WEB_CHARGE' in web_pago
    if not r['bloqueo_cobro_piloto_desktop']:
        informe['alertas'].append('CRITICO: no se encontro el bloqueo de cobros locales del piloto.')
    if not r['bloqueo_cobro_desktop_en_web']:
        informe['alertas'].append('CRITICO: no se encontro el bloqueo de cobros cruzados web.')

    links = list(DesktopLink.objects.all()[:2]); r['vinculo_unico'] = len(links) == 1
    devices = list(Desktop6eDevice.objects.all()[:2]); r['dispositivo_unico'] = len(devices) == 1
    if not r['vinculo_unico']:
        informe['alertas'].append('Se esperaba exactamente una vinculacion activa.')
    if not r['dispositivo_unico']:
        informe['alertas'].append('La identidad del dispositivo no es unica/estable.')

    control = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    r['checkpoint'] = {
        'existe': control is not None,
        'inicializado': bool(control and control.inicializado),
        'conflicto': bool(control and control.conflict),
        'ultima_sync': control.last_success.isoformat() if control and control.last_success else None,
        'version_remota': control.remote_version if control else None,
    }
    if not control or not control.inicializado or control.conflict:
        informe['alertas'].append('Sincronizacion de mesas no conciliada; no cobrar.')

    row = RespaldoMesasLocal.objects.filter(pk=1).first()
    data = row.datos if row and isinstance(row.datos, dict) else {}
    def tiene_consumos(cuenta):
        if not isinstance(cuenta, dict) or not isinstance(cuenta.get('items'), list):
            return False
        for item in cuenta['items']:
            if not isinstance(item, dict):
                continue
            try:
                cantidad = Decimal(str(item.get('cantidad') or 0))
                if cantidad.is_finite() and cantidad > 0:
                    return True
            except (InvalidOperation, ValueError, TypeError):
                continue
        return False

    ocupadas = {str(k): v for k, v in data.items() if tiene_consumos(v)}
    r['snapshot_local'] = {'version': row.version if row else None, 'mesas_ocupadas': len(ocupadas)}
    mapeados = set(RemoteObjectMap.objects.filter(kind='producto').values_list('local_id', flat=True))
    faltan = 0
    for cuenta in ocupadas.values():
        for item in cuenta.get('items', []):
            if not isinstance(item, dict):
                continue
            try:
                pid = int(item.get('producto_id') or 0)
            except (ValueError, TypeError):
                pid = 0
            if pid not in mapeados:
                faltan += 1
    r['items_sin_mapeo_producto'] = faltan
    if faltan:
        informe['alertas'].append('Hay items sin mapeo de producto a Neon: {}'.format(faltan))

    r['pagos_locales'] = {
        'operaciones_idempotentes': OperacionCobroSalon.objects.count(),
        'pedidos_salon': Pedido.objects.filter(tipo_entrega='mesa', nombre_cliente__startswith='POS SALON').count(),
        'movimientos_cuenta_corriente': MovimientoCuentaCorriente.objects.count(),
    }
    out = Desktop6eOutbox.objects.values('tipo', 'status').annotate(n=Count('event_id'))
    r['cola_6e_resumen'] = [dict(x) for x in out]
    ventas_capturadas = Desktop6eOutbox.objects.filter(tipo='venta.salon').count()
    r['eventos_venta_salon_en_cola'] = ventas_capturadas
    if ventas_capturadas:
        informe['alertas'].append('6E contiene {} eventos venta.salon; Neon 6E NO los contabiliza como Pedido.'.format(ventas_capturadas))

    r['neon'] = (datos_remotos(links[0], devices[0].uid)
                 if r['vinculo_unico'] and r['dispositivo_unico'] else {'error': 'sin_identidad'})
    for endpoint in ('receptor_6e', 'mesas_6f12e'):
        if not r['neon'].get(endpoint, {}).get('ok'):
            informe['alertas'].append('No se pudo verificar {} en Neon (puede ser temporal).'.format(endpoint))

    ok = (r['6f12e_piloto'] and r['vinculo_unico'] and r['dispositivo_unico']
          and r['bloqueo_cobro_piloto_desktop'] and r['bloqueo_cobro_desktop_en_web']
          and bool(control and control.inicializado and not control.conflict)
          and not faltan and not ventas_capturadas
          and all(r['neon'].get(k,{}).get('ok') for k in ('receptor_6e','mesas_6f12e')))
    r['apto_para_desarrollar_fase_r2'] = bool(ok)
    print('[{}] Conexion Neon y PostgreSQL'.format('OK' if r['neon'].get('receptor_6e',{}).get('ok') else 'PENDIENTE'))
    print('[{}] Comandas compartidas'.format('OK' if r['neon'].get('mesas_6f12e',{}).get('ok') else 'PENDIENTE'))
    print('[{}] Protecciones contra cobros cruzados'.format('OK' if r['bloqueo_cobro_piloto_desktop'] and r['bloqueo_cobro_desktop_en_web'] else 'ATENCION'))
    print('Cola 6E: {} eventos de venta.salon; todavia NO son ventas contables de Neon.'.format(ventas_capturadas))
    if informe['alertas']:
        for a in informe['alertas']:
            print('ATENCION:', a)
    print('Resultado: ' + ('DIAGNOSTICO APTO PARA DESARROLLO R2' if ok else 'REQUISITOS PENDIENTES PARA R2'))
    print('COBROS COMPARTIDOS: BLOQUEADOS (seguro).')

    output_dir = root / 'diagnosticos_6f12f'
    output_dir.mkdir(exist_ok=True)
    filename = output_dir / ('auditoria_6f12f_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '.json')
    with filename.open('w', encoding='utf-8') as fh:
        json.dump(informe, fh, ensure_ascii=False, indent=2, default=str)
    print('Informe: ' + str(filename))
    print(MARCA + '_TERMINADO')
    return 0 if ok else 3


if __name__ == '__main__':
    try:
        sys.exit(ejecutar())
    except Exception as exc:
        # Nunca imprimir tokens, cadenas de conexion ni el cuerpo de respuestas remotas.
        print('ERROR DE AUDITORIA (no se activo ningun cobro): ' + type(exc).__name__)
        print('Detalle general: revisa que Desktop y sus migraciones esten instalados.')
        sys.exit(2)
