"""SterakFood 6F12F: diagnóstico seguro POST intento fallido de recuperar mesa 2.

No escribe SQLite operativa, checkpoint ni comandas Neon. NO invoca sincronizador.
Solo sqlite3.backup desde URI mode=ro y GET autenticados del mismo endpoint existente.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import time

from comparar_conflicto import (
    BloqueoSeguro, raiz_proyecto, perfil, copia_sqlite, db_readonly,
    tabla, json_dict, credenciales, obtener_neon, proyectar,
    clasificar, formato_ocupadas,
)


def snapshot_local(path: Path):
    with db_readonly(path) as con:
        respaldo = tabla(con, 'pedidos_respaldomesaslocal')
        ck = tabla(con, 'desktop6e_desktop6f12synccheckpoint')
        if respaldo is None or ck is None:
            raise BloqueoSeguro('No existe la copia local o el checkpoint esperado.')
        mapa = dict(con.execute(
            "SELECT local_id, remote_id FROM desktop6c_remoteobjectmap WHERE kind='producto'"))
        return {
            'datos': json_dict(respaldo['datos'], 'Comandas'),
            'base': json_dict(ck['base_snapshot'], 'Base checkpoint'),
            'version': int(respaldo['version']),
            'ck_local': int(ck['local_version']),
            'ck_remoto': int(ck['remote_version']),
            'ck_conflict': bool(ck['conflict']),
            'ck_inicializado': bool(ck['inicializado']),
            'last_error': str(ck['last_error'] or ''),
            'mapa': mapa,
        }


def merge_simulado(base, local, remoto, device):
    """Equivalente sin escrituras de _merge de 6F12E; prueba conflicto por mesa."""
    candidato = {}
    conflictos = []
    for mesa in sorted(set(base) | set(local) | set(remoto), key=int):
        b, l, r = base.get(mesa), local.get(mesa), remoto.get(mesa)
        if l == r:
            final = l
        elif l == b:
            final = r
        elif r == b:
            final = dict(l) if l else None
            if final and not final.get('_sf12e_device'):
                final['_sf12e_device'] = device
        else:
            conflictos.append(mesa)
            continue
        if final:
            candidato[mesa] = final
    return candidato, conflictos


def motivo_error(mensaje):
    if not mensaje:
        return 'Sin mensaje guardado'
    m = mensaje.casefold()
    if 'neon recibió otros cambios' in m or 'neon recibio otros cambios' in m:
        return 'Neon cambió durante un POST (HTTP 409)'
    if 'cambios simultáneos en mesa' in m or 'cambios simultaneos en mesa' in m:
        return 'Dos copias editaron una misma mesa'
    if 'operador cambió las mesas' in m or 'operador cambio las mesas' in m:
        return 'SQLite cambió durante la descarga (CAS local)'
    if 'producto sin mapeo' in m:
        return 'Falta mapeo de productos'
    if 'se conserva la cuenta local' in m:
        return 'Conflicto por cambio simultáneo de Neon'
    if 'conexión' in m or 'conexion' in m:
        return 'Error de red (revisar conexión)'
    return 'Otro motivo (no se imprimen datos privados)'


def main():
    print('=== 6F12F · DIAGNÓSTICO DESPUÉS DE CONFLICTOSYNC · SOLO LECTURA ===', flush=True)
    print('SIN POST, SIN CAMBIOS EN MESAS, SIN PAGOS NI REINTENTOS', flush=True)
    root = raiz_proyecto()
    prof = perfil(root)
    db = prof / 'desktop.sqlite3'
    config_path = prof / 'config.json'
    if not config_path.is_file():
        raise BloqueoSeguro('No se encontró configuración del perfil Desktop.')
    conf = json_dict(config_path.read_text(encoding='utf-8'), 'Configuración')
    if conf.get('cobros_online_r52') is True:
        raise BloqueoSeguro('Cobros online Desktop activos: no ejecutar diagnóstico de rescate.')
    if conf.get('mesas_bidireccionales_piloto') is not True:
        raise BloqueoSeguro('Piloto de mesas no está activo; diagnóstico detenido.')
    lugar = prof / 'resguardos_conflicto_6f12f' / (
        'post_conflicto_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + secrets.token_hex(3))
    lugar.mkdir(parents=True, exist_ok=False)
    copia = lugar / 'desktop_snapshot.sqlite3'
    copia_sqlite(db, copia)
    inicio = snapshot_local(copia)
    print('[OK] Respaldo consistente SQLite (fuera del repositorio):', lugar)
    print('SQLite versión=%s | checkpoint local=%s | checkpoint remoto=%s' % (
        inicio['version'], inicio['ck_local'], inicio['ck_remoto']))
    print('Checkpoint conflict=%s | inicializado=%s' % (
        'SI' if inicio['ck_conflict'] else 'NO',
        'SI' if inicio['ck_inicializado'] else 'NO'))
    print('Último error registrado:', motivo_error(inicio['last_error']))
    with db_readonly(copia) as con:
        url, instalacion, device, token = credenciales(con, prof)
    print('>>> Consultando Neon dos veces (GET, sin escribir comandas)...', flush=True)
    a = obtener_neon(url, instalacion, device, token)
    time.sleep(2)
    b = obtener_neon(url, instalacion, device, token)
    estable = (a['version'] == b['version'] and a['cuentas'] == b['cuentas'])
    print('Neon versión lectura 1=%s | lectura 2=%s | estable=%s' % (
        a['version'], b['version'], 'SI' if estable else 'NO'))
    base = proyectar(inicio['base'])
    local = proyectar(inicio['datos'], inicio['mapa'])
    rem = proyectar(b['cuentas'])
    print('Mesas ocupadas SQLite:', ', '.join(formato_ocupadas(local)) or 'ninguna')
    print('Mesas ocupadas Neon:', ', '.join(formato_ocupadas(rem)) or 'ninguna')
    clases = clasificar(base, local, rem)
    for mesa, clase in clases.items():
        print('Mesa %s: %s' % (mesa, clase))
    cand, conflictos = merge_simulado(base, local, rem, device)
    print('Fusión 3 vías simulada:', 'CONFLICTO' if conflictos else 'SIN CONFLICTOS POR MESA')
    if conflictos:
        print('Mesas con conflicto simultáneo:', ', '.join(conflictos))
    else:
        afectadas = [m for m in sorted(set(cand)|set(rem), key=int) if cand.get(m) != rem.get(m)]
        print('Mesas que necesitarían sincronizarse a Neon:', ', '.join(afectadas) or 'ninguna')
    with db_readonly(db) as con:
        actual = snapshot_local(db)
    cambios_locales = (actual['version'] != inicio['version'] or
                       actual['ck_local'] != inicio['ck_local'] or
                       actual['ck_remoto'] != inicio['ck_remoto'] or
                       actual['ck_conflict'] != inicio['ck_conflict'] or
                       actual['datos'] != inicio['datos'] or
                       actual['base'] != inicio['base'])
    print('SQLite/checkpoint cambió durante el diagnóstico:', 'SI' if cambios_locales else 'NO')
    if not estable or cambios_locales:
        print('[BLOQUEADO] Se detectó movimiento durante la lectura; no recuperar.')
    elif conflictos:
        print('[BLOQUEADO] Existen conflictos de mesa que deben revisarse antes de fusionar.')
    elif '2' in rem and '2' in local and local['2'] == rem['2']:
        print('[INFO] Mesa 2 ya está en Neon. NO reintentar POST; checkpoint pendiente de revisar.')
    elif clases.get('2') == 'CAMBIO_SOLO_SQLITE':
        print('[INFO] Solo la mesa 2 parece pendiente; posible carrera de sincronización.')
        print('[INFO] La recuperación requerirá detener temporalmente el bucle de sync y revalidar CAS.')
    else:
        print('[INFO] La situación actual es distinta. Analizar antes de reparar.')
    print('6F12F_POST_CONFLICTO_DIAGNOSTICADO_SIN_ESCRITURAS')
    print('Pasame este texto solamente; NO envíes la copia SQLite ni los JSON de resguardo.')


if __name__ == '__main__':
    try:
        main()
    except BloqueoSeguro as exc:
        print('[BLOQUEADO] ' + str(exc), file=sys.stderr)
        sys.exit(1)
    except (sqlite3.Error, OSError) as exc:
        print('[BLOQUEADO] Falló el acceso local (' + exc.__class__.__name__ + ').', file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print('[BLOQUEADO] Diagnóstico interrumpido (' + exc.__class__.__name__ + ').', file=sys.stderr)
        sys.exit(1)
