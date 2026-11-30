"""SterakFood 6F12F: limpieza deliberada de MESAS FICTICIAS únicamente.

NO borra base de datos ni ventas. Escribe solo:
- WebSharedSalon.datos a {} mediante la API oficial de sincronización 6F12E,
  con compare-and-swap por expected_version.
- RespaldoMesasLocal.datos a {} y version+1 de ESTE perfil SQLite.
- Desktop6f12SyncCheckpoint base/version/conflict para dejarlo coherente.

Los otros equipos deben ejecutar modo 'otra-pc' ANTES de reabrir Desktop.
No altera Pedidos/Detalles, catálogo, caja, usuarios, facturación ni credenciales.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys

from comparar_conflicto import (
    BloqueoSeguro, raiz_proyecto, perfil, copia_sqlite, db_readonly, tabla,
    json_dict, credenciales, obtener_neon, guardar_json_seguro,
    formato_ocupadas,
)
from control_exclusividad import DesktopAunActivo, exigir_desktop_cerrado

MARCADOR = '6F12F_MESAS_FICTICIAS'
EXPECTED_PRINCIPAL = {'1', '2', '3', '4', '7'}
MAX_RESPONSE = 16000


def exigir_desactivacion(prof: Path, info: dict):
    conf = prof / 'config.json'
    if not conf.is_file():
        raise BloqueoSeguro('No existe config.json de este perfil. No limpiar.')
    config = json_dict(conf.read_text(encoding='utf-8'), 'config.json')
    if config.get('cobros_online_r52') is True:
        raise BloqueoSeguro('Cobros online Desktop ACTIVADOS: no limpiar mesas.')
    import requests
    h = {'Authorization': 'Bearer ' + info['token'],
         'X-Sterak-Device': info['equipo'],
         'X-Sterak-Installation': info['instalacion'], 'Accept': 'application/json'}
    try:
        with requests.get(info['server'] + '/desktop/api/v1/cobros-6f12f/',
                          headers=h, timeout=(5, 18), allow_redirects=False) as r:
            if r.status_code != 200 or len(r.content) > MAX_RESPONSE:
                raise BloqueoSeguro('No se pudo verificar el bloqueo de cobros en Render.')
            dato = r.json()
    except (requests.RequestException, ValueError) as exc:
        raise BloqueoSeguro('Fallo al verificar las protecciones de cobro central.') from exc
    if (dato.get('status') != 'ok' or
            dato.get('postgresql') is not True or
            dato.get('cobros_habilitados') is not False or
            dato.get('installation_id') != info['instalacion'] or
            dato.get('device_id') != info['equipo']):
        raise BloqueoSeguro('Cobros habilitados o identidad del receptor incompatible. Cancelado.')
    print('[OK] Cobros Desktop y servidor central deshabilitados.', flush=True)


def rutas_y_backup(root: Path):
    prof = perfil(root)
    db = prof / 'desktop.sqlite3'
    if not db.is_file():
        raise BloqueoSeguro('No existe SQLite original del perfil Windows. No se creara ninguna base.')
    destino = prof / 'resguardos_conflicto_6f12f' / ('limpieza_ficticias_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + secrets.token_hex(4))
    destino.mkdir(parents=True, exist_ok=False)
    snapshot = destino / 'desktop_ANTES_limpieza.sqlite3'
    copia_sqlite(db, snapshot)
    return prof, db, destino, snapshot


def leer_estado_sqlite(sqlite_path, prof):
    with db_readonly(sqlite_path) as db:
        mesa = tabla(db, 'pedidos_respaldomesaslocal')
        ck = tabla(db, 'desktop6e_desktop6f12synccheckpoint')
        if mesa is None or ck is None:
            raise BloqueoSeguro('Falta el respaldo de mesas o checkpoint. No limpiar.')
        cuentas = json_dict(mesa['datos'], 'mesas SQLite')
        snapshot = json_dict(ck['base_snapshot'], 'checkpoint')
        server, instalacion, equipo, token = credenciales(db, prof)
        return {
            'version_local': mesa['version'],
            'raw_local': mesa['datos'],
            'mesas': cuentas,
            'ck_local': ck['local_version'],
            'ck_remoto': ck['remote_version'],
            'ck_conflicto': ck['conflict'],
            'ck_inicializado': ck['inicializado'],
            'ck_raw_base': ck['base_snapshot'],
            'ck_base': snapshot,
            'ck_id': ck['id'],
            'mesa_id': mesa['id'],
            'server': server, 'instalacion': instalacion, 'equipo': equipo, 'token': token,
        }


def neon_estable(info):
    a = (info['server'], info['instalacion'], info['equipo'], info['token'])
    uno = obtener_neon(*a)
    dos = obtener_neon(*a)
    if uno['version'] != dos['version'] or uno['cuentas'] != dos['cuentas']:
        raise BloqueoSeguro('Neon cambio entre 2 lecturas; cerrar las otras cajas/web antes de seguir.')
    return dos


def ocupadas(datos):
    return set(formato_ocupadas(datos))


def imprimir_resumen(info, remote):
    print('Mesas SQLite:', ', '.join(sorted(ocupadas(info['mesas']), key=int)) or 'ninguna')
    print('Mesas Neon:', ', '.join(sorted(ocupadas(remote['cuentas']), key=int)) or 'ninguna')
    print('Version SQLite=%s | checkpoint=%s/%s | Neon=%s | conflicto=%s' % (
        info['version_local'], info['ck_local'], info['ck_remoto'], remote['version'],
        'SI' if info['ck_conflicto'] else 'NO'))
    print('[ALCANCE] Se borra UNICAMENTE el estado de mesas abiertas. No pedidos, pagos, facturas o catalogo.')


def asegurar_sqlite_igual(db, base):
    with db_readonly(db) as con:
        r = tabla(con, 'pedidos_respaldomesaslocal')
        ck = tabla(con, 'desktop6e_desktop6f12synccheckpoint')
        if not r or not ck or not _filas_iguales(r,ck,base):
            raise BloqueoSeguro('SQLite cambio desde el respaldo. No escribir; ejecutar previsualizacion nuevamente.')


def _filas_iguales(r, ck, base):
    return (
        r['id'] == base['mesa_id'] and r['version'] == base['version_local'] and r['datos'] == base['raw_local'] and
        ck['id'] == base['ck_id'] and ck['local_version'] == base['ck_local'] and
        ck['remote_version'] == base['ck_remoto'] and ck['base_snapshot'] == base['ck_raw_base'] and
        ck['conflict'] == base['ck_conflicto'] and ck['inicializado'] == base['ck_inicializado']
    )


def limpiar_sqlite(db_path, info, remote_version):
    """Transacción local con verificación exacta de snapshot bajo BEGIN IMMEDIATE."""
    if type(remote_version) is not int or remote_version < 0:
        raise BloqueoSeguro('Versión Neon inválida. No se escribió SQLite.')
    connection = sqlite3.connect(str(db_path), timeout=12, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA busy_timeout=12000')
        connection.execute('BEGIN IMMEDIATE')
        r = tabla(connection,'pedidos_respaldomesaslocal')
        c = tabla(connection,'desktop6e_desktop6f12synccheckpoint')
        if not r or not c or not _filas_iguales(r,c,info):
            raise BloqueoSeguro('Cambio local detectado DENTRO de la transaccion. Limpieza local cancelada.')
        nuevo = r['version'] + 1
        ahora = datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S.%f')
        n1 = connection.execute('''UPDATE pedidos_respaldomesaslocal
                   SET datos=?, version=?, modificado=? WHERE id=? AND version=? AND datos=?''',
                  ('{}', nuevo, ahora, r['id'], r['version'], r['datos']))
        n2 = connection.execute('''UPDATE desktop6e_desktop6f12synccheckpoint
                   SET base_snapshot=?, remote_version=?, local_version=?,
                       inicializado=1, conflict=0, last_error='', last_success=?
                   WHERE id=? AND local_version=? AND remote_version=? AND base_snapshot=?''',
                  ('{}', remote_version, nuevo, ahora, c['id'], c['local_version'], c['remote_version'], c['base_snapshot']))
        if n1.rowcount != 1 or n2.rowcount != 1:
            raise BloqueoSeguro('No se pudieron actualizar las dos filas localmente. Rollback.')
        connection.execute('COMMIT')
        return nuevo
    except BaseException:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    finally:
        connection.close()


def post_neon_vacio(info, expected):
    """Solo API de mesas y CAS; no toca tablas de ventas en Neon."""
    import requests
    headers = {'Authorization': 'Bearer ' + info['token'],
               'X-Sterak-Device': info['equipo'],
               'X-Sterak-Installation': info['instalacion'],
               'Accept': 'application/json', 'Content-Type': 'application/json'}
    payload = {'schema': 1, 'expected_version': expected, 'cuentas': {}}
    try:
        with requests.post(info['server'] + '/desktop/api/v1/mesas-sync-6f12e/',
                           headers=headers, json=payload, timeout=(6, 27),
                           allow_redirects=False) as res:
            if res.status_code == 409:
                raise BloqueoSeguro('Neon devolvio HTTP 409. Otra PC o un espejo legado bloqueo la limpieza. NO reintentar.')
            if res.status_code != 200 or len(res.content) > MAX_RESPONSE:
                raise BloqueoSeguro('Neon NO confirmo la limpieza (HTTP %s). No limpiar SQLite.' % res.status_code)
            answer = res.json()
    except BloqueoSeguro:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise BloqueoSeguro('POST sin acuse confiable. Podria haber cambiado Neon: NO reintentar sin diagnostico.') from exc
    if not isinstance(answer,dict) or answer.get('status') != 'ok' or type(answer.get('version')) is not int:
        raise BloqueoSeguro('Acuse incompleto. No limpiar SQLite; verificar Neon antes de actuar.')
    return answer['version']


def verificar_neon_vacio(info, version=None):
    remoto = neon_estable(info)
    if remoto['cuentas'] != {}:
        raise BloqueoSeguro('Neon no esta vacio. No continuar ni iniciar las PCs.')
    if version is not None and remoto['version'] != version:
        raise BloqueoSeguro('La version Neon cambio despues del POST. Revisar otra caja antes de seguir.')
    return remoto


def verificar_local_vacio(db, remote_version):
    with db_readonly(db) as con:
        r = tabla(con,'pedidos_respaldomesaslocal')
        c = tabla(con,'desktop6e_desktop6f12synccheckpoint')
        if not r or not c or json_dict(r['datos'],'mesas') != {} or json_dict(c['base_snapshot'],'checkpoint') != {}:
            raise BloqueoSeguro('SQLite/Checkpoint no vacios despues de la limpieza.')
        if (c['conflict'] or not c['inicializado'] or c['local_version'] != r['version'] or
                c['remote_version'] != remote_version or r['version'] <= 0):
            raise BloqueoSeguro('Checkpoint no coincide con SQLite/Neon, no reabrir.')
        return r['version']


def confirmacion(texto):
    answer = input('Para AUTORIZAR este borrado escribi exactamente VACIAR MESAS FICTICIAS: ').strip()
    if answer != 'VACIAR MESAS FICTICIAS':
        raise BloqueoSeguro('Cancelado. No se modificaron las mesas.')
    print('[OK] Confirmacion explicita recibida.', flush=True)


def flujo(modo):
    if os.name != 'nt':
        raise BloqueoSeguro('Este paquete solo ejecuta borrado operativo en Windows.')
    print('=== STERAKFOOD 6F12F · LIMPIAR MESAS FICTICIAS · %s ===' % modo.upper(),flush=True)
    print('IMPORTANTE: TODAS LAS PCs Desktop, navegadores POS web y procesos deben estar cerrados.',flush=True)
    root=raiz_proyecto()
    exigir_desktop_cerrado()
    prof, db, destino, copiado = rutas_y_backup(root)
    print('[OK] Respaldo SQLite consistente:', destino,flush=True)
    info = leer_estado_sqlite(copiado,prof)
    remote = neon_estable(info)
    guardar_json_seguro(destino / 'neon_mesas_ANTES.json', {'version':remote['version'], 'cuentas':remote['cuentas'], 'installation_id':remote['installation_id']})
    exigir_desactivacion(prof,info)
    imprimir_resumen(info,remote)
    if modo == 'previsualizar':
        print('[OK] Solo lectura: no se envio ningun POST y no se cambio SQLite.')
        print('6F12F_LIMPIEZA_PREVISUALIZADA_SIN_ESCRIBIR')
        return
    if modo == 'principal':
        if ocupadas(info['mesas']) != EXPECTED_PRINCIPAL:
            raise BloqueoSeguro('La PC principal NO tiene exactamente las mesas ficticias esperadas 1,2,3,4,7. No se borro nada.')
        if ocupadas(remote['cuentas']) != EXPECTED_PRINCIPAL - {'2'}:
            raise BloqueoSeguro('Neon NO tiene exactamente las mesas ficticias esperadas 1,3,4,7. No se borro nada.')
        print('Se VACIARA el estado de TODAS las mesas en Neon y en ESTA PC.', flush=True)
        print('No se borrara ningun registro de pagos ni ninguna cuenta corriente.', flush=True)
    elif modo == 'otra-pc':
        if remote['cuentas'] != {}:
            raise BloqueoSeguro('Neon no esta vacio. Ejecutar PRIMERO la limpieza central desde PC principal.')
        print('Se vaciaran las mesas de ESTA otra PC, sin POST a Neon.',flush=True)
    elif modo == 'verificar':
        if remote['cuentas'] != {}:
            raise BloqueoSeguro('Neon aun contiene mesas. No abrir SterakFood.')
        version=verificar_local_vacio(db,remote['version'])
        print('[OK] SQLite y Neon vacios, versiones conciliadas. Version SQLite:',version)
        print('6F12F_LIMPIEZA_MESAS_VALIDADA')
        return
    else:
        raise BloqueoSeguro('Modo no reconocido.')
    confirmacion(modo)
    exigir_desktop_cerrado()
    asegurar_sqlite_igual(db,info)
    fresh=neon_estable(info)
    if fresh['version'] != remote['version'] or fresh['cuentas'] != remote['cuentas']:
        raise BloqueoSeguro('Neon cambio durante la confirmacion. No se realizo ninguna escritura.')
    exigir_desactivacion(prof,info)
    if modo == 'principal':
        acuse=post_neon_vacio(info,fresh['version'])
        # No tocar SQLite si el acuse remoto no se pudo comprobar por dos GET.
        verificar_neon_vacio(info,acuse)
        nueva=limpiar_sqlite(db,info,acuse)
        print('[OK] Neon vacio confirmado y SQLite principal vaciada. Version local:',nueva)
    else:
        confirmar_vacia=verificar_neon_vacio(info,fresh['version'])
        nueva=limpiar_sqlite(db,info,confirmar_vacia['version'])
        print('[OK] OTRA PC SQLite vaciada sin enviar POST. Version local:',nueva)
    fin=verificar_neon_vacio(info)
    verificar_local_vacio(db,fin['version'])
    print('6F12F_LIMPIEZA_%s_OK_SIN_VENTAS' % ('CENTRAL_Y_PRINCIPAL' if modo=='principal' else 'OTRA_PC'))
    print('[AVISO] NO reabras ninguna PC hasta vaciar/verificar las demas.')
    print('[AVISO] El navegador debe entrar nuevamente al POS tras abrir Desktop; la version SQLite positiva reemplazara copias antiguas.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('modo',choices=['previsualizar','principal','otra-pc','verificar'])
    args=parser.parse_args()
    try:
        flujo(args.modo)
    except (BloqueoSeguro,DesktopAunActivo) as exc:
        print('[BLOQUEADO] '+str(exc),file=sys.stderr,flush=True)
        sys.exit(1)
    except (OSError, sqlite3.Error):
        print('[BLOQUEADO] Fallo de disco/SQLite. NO volver a abrir POS hasta verificar; conservar respaldos.',file=sys.stderr,flush=True)
        sys.exit(1)
    except KeyboardInterrupt:
        print('[CANCELADO] No continuar hasta revisar el estado de ambas bases.',file=sys.stderr,flush=True)
        sys.exit(1)
    except Exception as exc:
        print('[BLOQUEADO] Error inesperado (%s). No reintentar sin diagnostico.'%type(exc).__name__,file=sys.stderr,flush=True)
        sys.exit(1)
