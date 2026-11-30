"""SterakFood 6F12F: inspección de solo lectura de SQLite y versiones de mesas.

No importa Django, no ejecuta migraciones, no crea ventas y no hace peticiones
HTTP. Usa mode=ro y PRAGMA query_only=ON para evitar alterar la base.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys


def find_project():
    here = Path(__file__).resolve().parent
    for path in (here, *here.parents):
        if (path / 'manage.py').is_file() and (path / 'SisPedidos' / 'settings_desktop.py').is_file():
            return path
    raise RuntimeError('No encuentro manage.py y settings_desktop.py. Extrae la carpeta dentro del proyecto.')


def value(conn, table, columns):
    check = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    if not check:
        print('[AVISO] Todavia no existe la tabla:', table)
        return None
    cols = {row[1] for row in conn.execute('PRAGMA table_info("' + table + '")')}
    needed = [c for c in columns if c in cols]
    if not needed:
        print('[AVISO] La tabla no tiene las columnas esperadas:', table)
        return None
    selected = ','.join('"' + c + '"' for c in needed)
    record = conn.execute('SELECT ' + selected + ' FROM "' + table + '" ORDER BY id LIMIT 1').fetchone()
    if record is None:
        print('[AVISO] Sin registros en:', table)
        return None
    return dict(zip(needed, record))


def main():
    root = find_project()
    base_profile = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    pid = hashlib.sha256(str(root.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
    directory = base_profile / 'SterakFood' / 'Desktop' / pid
    db = directory / 'desktop.sqlite3'
    print('=== 6F12F: GUARDADO DE MESAS / SOLO LECTURA ===')
    print('Proyecto:', root)
    print('Perfil Desktop:', directory)
    print('Base SQLite presente:', 'SI' if db.is_file() else 'NO')
    config = directory / 'config.json'
    if config.is_file():
        try:
            flags = json.loads(config.read_text(encoding='utf-8'))
            print('Piloto sincronizacion:', bool(flags.get('mesas_bidireccionales_piloto', False)))
            print('Cobro online Desktop activado:', flags.get('cobros_online_r52', False) is True)
        except (OSError, ValueError, TypeError):
            print('[AVISO] No se pudo leer el estado de los flags de Desktop.')
    else:
        print('[AVISO] No se encontro config.json del perfil Desktop.')

    if not db.is_file():
        raise RuntimeError('No encuentro la base de datos local en el perfil esperado. No cree otra.')
    # SQLite abierto explícitamente en modo lectura. Ningún comando de escritura.
    uri = db.resolve().as_uri() + '?mode=ro'
    con = sqlite3.connect(uri, uri=True, timeout=3)
    try:
        con.execute('PRAGMA query_only = ON')
        print('SQLite: abierto en modo SOLO LECTURA')
        respaldo = value(con, 'pedidos_respaldomesaslocal', ('id', 'version', 'datos', 'modificado'))
        checkpoint = value(con, 'desktop6e_desktop6f12synccheckpoint',
                           ('id', 'inicializado', 'remote_version', 'local_version',
                            'conflict', 'last_error', 'last_success'))
        if respaldo:
            print('Version de comandas SQLite:', respaldo.get('version'))
            print('Ultimo guardado SQLite:', respaldo.get('modificado') or 'No disponible')
            try:
                cuentas = json.loads(respaldo.get('datos') or '{}')
                if not isinstance(cuentas, dict):
                    raise ValueError('formato no diccionario')
                ocupadas = sorted((str(n) for n,c in cuentas.items() if isinstance(c, dict)
                                   and any(isinstance(it, dict) and float(it.get('cantidad') or 0) > 0
                                           for it in c.get('items', []))), key=lambda x: int(x) if x.isdigit() else 0)
                print('Cantidad de mesas ocupadas en SQLite:', len(ocupadas))
                print('Numeros de mesas ocupadas:', ', '.join(ocupadas) or 'ninguna')
            except (ValueError, TypeError, AttributeError):
                print('[AVISO] Los datos de mesas no tienen el formato esperado; NO alterarlos.')
        if checkpoint:
            print('Checkpoint inicializado:', bool(checkpoint.get('inicializado')))
            print('Checkpoint version local:', checkpoint.get('local_version'))
            print('Checkpoint version Neon:', checkpoint.get('remote_version'))
            print('Checkpoint en conflicto:', bool(checkpoint.get('conflict')))
            print('Ultimo exito de sincronizacion:', checkpoint.get('last_success') or 'No disponible')
            print('Ultimo error del sincronizador:', checkpoint.get('last_error') or '(ninguno)')
        if respaldo and checkpoint:
            print('Versiones de respaldo/checkpoint coinciden:',
                  'SI' if respaldo.get('version') == checkpoint.get('local_version') else 'NO')
            if checkpoint.get('conflict'):
                print('[ALERTA] El sincronizador marco un conflicto: no forzar guardado ni reiniciar cuentas.')
            elif respaldo.get('version') != checkpoint.get('local_version'):
                print('[ALERTA] Hay un cambio local aun no reflejado en checkpoint.')
            else:
                print('[INFO] Checkpoint local coherente. El bloqueo puede venir del navegador, HTTP 409 o un fallo transitorio.')
    finally:
        con.close()
    print('6F12F_DIAGNOSTICO_LECTURA_TERMINADO')
    print('No hubo POST, migraciones, cobros, cambios de versiones ni escritura SQLite.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('[ERROR DE DIAGNOSTICO] ' + type(exc).__name__ + ': ' + str(exc), file=sys.stderr)
        sys.exit(1)
