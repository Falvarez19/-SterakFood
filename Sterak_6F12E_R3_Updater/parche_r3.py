# -*- coding: utf-8 -*-
"""SterakFood 6F12E R3: ajustes conservadores de latencia, sin tocar BD ni cobros.

Usar desde Sterak_6F12E_R3_Updater dentro de la carpeta que contiene manage.py.
Crea respaldos de los tres archivos, verifica marcadores, actualiza staticfiles.
Revertir es posible con 19_REVERTIR_R3.cmd.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from datetime import datetime

PATCH = Path(__file__).resolve().parent
ROOT = PATCH.parent
FILES = [
    Path('desktop6e/management/commands/desktop_mesas_sync_loop.py'),
    Path('pedidos/static/script/script.js'),
    Path('pedidos/templates/pedidos/base.html'),
]
BACKUP_DIR = PATCH / 'respaldos'
LATEST = PATCH / 'ultimo_respaldo_r3.txt'
MARKER = 'SF_6F12E_R3_LATENCIA_5S'


def fail(message):
    raise RuntimeError(message)


def count_one(text, needle, what):
    num = text.count(needle)
    if num != 1:
        fail(f'Versión inesperada ({what}): se esperaba 1 coincidencia, hay {num}. No se modifica nada.')


def decode_preserve(raw):
    bom = raw.startswith(b'\xef\xbb\xbf')
    newline = '\r\n' if b'\r\n' in raw else '\n'
    value = raw.decode('utf-8-sig').replace('\r\n', '\n')
    return value, bom, newline


def encode_preserve(value, bom, newline):
    data = value.replace('\n', newline).encode('utf-8')
    return (b'\xef\xbb\xbf' if bom else b'') + data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, content):
    tmp = path.with_name(path.name + '.r3tmp')
    try:
        tmp.write_bytes(content)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def ensure_root():
    if not (ROOT / 'manage.py').is_file() or not (ROOT / 'SisPedidos/settings_desktop.py').is_file():
        fail('Carpeta equivocada. Extraé Sterak_6F12E_R3_Updater dentro del proyecto, al lado de manage.py.')
    for rel in FILES:
        if not (ROOT / rel).is_file():
            fail(f'Falta el archivo {rel}; no se instaló nada.')


def require_stopped():
    # Nunca mezclar scripts de versiones distintas mientras el POS está abierto.
    try:
        with socket.create_connection(('127.0.0.1', 8765), timeout=0.5):
            fail('Desktop sigue abierto en 127.0.0.1:8765. Cerralo completamente y volvé a ejecutar el CMD.')
    except (ConnectionRefusedError, TimeoutError, OSError):
        pass


def collect_static():
    print('Actualizando archivos estáticos de Desktop (DEBUG=False)...', flush=True)
    result = subprocess.run([
        sys.executable, str(ROOT / 'manage.py'),
        'collectstatic', '--noinput', '--settings=SisPedidos.settings_desktop'
    ], cwd=ROOT, check=False)
    if result.returncode != 0:
        fail('collectstatic terminó con error, código ' + str(result.returncode))


def patch_content(blobs):
    texts, attrs = {}, {}
    for rel, raw in blobs.items():
        val, bom, newline = decode_preserve(raw)
        texts[rel], attrs[rel] = val, (bom, newline)

    rel = FILES[0]
    loop = texts[rel]
    if MARKER in loop:
        fail('R3 ya figura en el sincronizador. Usá el restaurador antes de volver a instalar.')
    count_one(loop, '        while True:\n            close_old_connections()', 'bucle del sincronizador')
    count_one(loop, '            time.sleep(15)', 'espera 15 segundos')
    count_one(loop, '            except (ValueError, requests.RequestException, RuntimeError) as exc:', 'errores de red')
    count_one(loop, '            except Exception as exc:', 'error local')
    loop = loop.replace('        while True:\n            close_old_connections()',
        '        while True:\n'
        '            # ' + MARKER + ': 5 s en piloto; 15 s para espejo legado.\n'
        "            intervalo = 5 if getattr(settings, 'STERAK_6F12E_PILOTO', False) else 15\n"
        '            close_old_connections()')
    loop = loop.replace('            except (ValueError, requests.RequestException, RuntimeError) as exc:',
        '            except (ValueError, requests.RequestException, RuntimeError) as exc:\n'
        '                intervalo = 30  # Sin red: backoff, no golpear Render cada 5 s.')
    loop = loop.replace('            except Exception as exc:',
        '            except Exception as exc:\n'
        '                intervalo = 30  # Error inesperado: bajar la frecuencia.')
    loop = loop.replace('            time.sleep(15)', '            time.sleep(intervalo)')
    texts[rel] = loop

    rel = FILES[1]
    js = texts[rel]
    count_one(js, 'SF_6F12E_R2_DESKTOP_LIVE_POLL', 'componente de refresco R2')
    count_one(js, 'window.setInterval(sf12eRefrescarDesdeSQLite, 4500);', 'poll de Desktop R2')
    count_one(js, '// Neon -> proceso Desktop (15 s) -> SQLite -> vista (4,5 s). Sin WebSocket.', 'comentario del flujo')
    # Acelerar WEB sin alterar código interno de control de versiones o sesiones.
    web_start = js.find('    // SF_6F12D_WEB_SHARED:')
    r2_start = js.find('    // SF_6F12E_R2_DESKTOP_LIVE_POLL:', web_start + 1)
    legacy_start = js.find('    // SF_6F12E_PILOTO_DESKTOP_POLL:', web_start + 1)
    if min(web_start, r2_start) < 0 or web_start >= r2_start:
        fail('No se encontró el refresco compartido y R2. No se modificó nada.')
    if legacy_start != -1 and not (web_start < legacy_start < r2_start):
        fail('El sondeo antiguo apareció en una posición inesperada. No se modificó nada.')
    web_end = legacy_start if legacy_start != -1 else r2_start
    web = js[web_start:web_end]
    count_one(web, '    }, 9000);', 'intervalo del refresco web')
    web = web.replace('    }, 9000);', '    }, 5000);')
    if legacy_start != -1:
        legacy = js[legacy_start:r2_start]
        if not (550 < len(legacy) < 2600 and legacy.count('    }, 9000);') == 1
                and 'fetch(respaldoUrl' in legacy and 'modalEstaAbierto()' in legacy):
            fail('Refresco antiguo distinto del esperado. No se modificó nada.')
        replace_legacy_note = ('    // ' + MARKER +
                               ': sondeo antiguo retirado; R2 evita consultas duplicadas.\n')
    else:
        replace_legacy_note = ('    // ' + MARKER +
                               ': sondeo R2 exclusivo de Desktop; no se agregó otro.\n')
    js = js[:web_start] + web + replace_legacy_note + js[r2_start:]
    js = js.replace('window.setInterval(sf12eRefrescarDesdeSQLite, 4500);',
                    'window.setInterval(sf12eRefrescarDesdeSQLite, 2000);')
    js = js.replace('// Neon -> proceso Desktop (15 s) -> SQLite -> vista (4,5 s). Sin WebSocket.',
                    '// Neon -> proceso Desktop (5 s) -> SQLite -> vista (2 s). Sin WebSocket.')
    texts[rel] = js

    rel = FILES[2]
    base = texts[rel]
    count_one(base, '?v=sterak-6f12e-live-r2', 'versión de caché de JS')
    base = base.replace('?v=sterak-6f12e-live-r2', '?v=sterak-6f12e-fast-r3')
    texts[rel] = base

    # Comprobar sintaxis Python antes de escribir nada.
    compile(texts[FILES[0]], str(FILES[0]), 'exec')
    result = {}
    for rel, val in texts.items():
        bom, newline = attrs[rel]
        result[rel] = encode_preserve(val, bom, newline)
    return result


def install():
    ensure_root()
    require_stopped()
    original = {rel: (ROOT / rel).read_bytes() for rel in FILES}
    new = patch_content(original)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    backup.mkdir()
    manifest = {'files': [], 'project': str(ROOT), 'created': datetime.now().isoformat()}
    for index, rel in enumerate(FILES):
        name = f'file_{index}.bak'
        (backup / name).write_bytes(original[rel])
        manifest['files'].append({'path': str(rel).replace('\\', '/'), 'backup': name,
                                  'original_sha': sha(original[rel]), 'patched_sha': sha(new[rel])})
    (backup / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('Respaldo de archivos:', backup)
    try:
        for rel in FILES:
            atomic_write(ROOT / rel, new[rel])
        collect_static()
        LATEST.write_text(str(backup), encoding='utf-8')
    except BaseException:
        print('ERROR: restaurando los originales antes de salir...')
        for rel in FILES:
            atomic_write(ROOT / rel, original[rel])
        try:
            collect_static()
        except Exception:
            print('AVISO: revisá la restauración de los estáticos manualmente.')
        raise
    print('\n6F12E_R3_DELAY_LISTO')
    print('Reiniciá SterakFood Desktop. Ctrl+F5 una sola vez en Web y Desktop.')
    print('El piloto mantiene la conciliación por versiones, sin habilitar cobros cruzados.')


def revert():
    ensure_root()
    require_stopped()
    if not LATEST.exists():
        fail('No se encontró un respaldo R3 creado por esta herramienta.')
    backup = Path(LATEST.read_text(encoding='utf-8').strip())
    if not backup.is_dir() or BACKUP_DIR.resolve() not in backup.resolve().parents:
        fail('Ruta de respaldo inesperada; no se modificó nada.')
    manifest = json.loads((backup / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('project') != str(ROOT):
        fail('El respaldo pertenece a otra carpeta de proyecto.')
    # No sobreescribir cambios nuevos incorporados a mano o desde Git.
    for entry in manifest['files']:
        rel = Path(entry['path'])
        current = (ROOT / rel).read_bytes()
        if sha(current) != entry['patched_sha']:
            fail('El archivo ' + entry['path'] + ' cambió después de R3. No se sobrescribió nada.')
        old = (backup / entry['backup']).read_bytes()
        if sha(old) != entry['original_sha']:
            fail('El respaldo ' + entry['path'] + ' no pasa su comprobación de integridad.')
    for entry in manifest['files']:
        atomic_write(ROOT / entry['path'], (backup / entry['backup']).read_bytes())
    collect_static()
    LATEST.unlink(missing_ok=True)
    print('\n6F12E_R3_REVERTIDO: archivos y staticfiles restaurados.')


if __name__ == '__main__':
    try:
        (revert if '--revert' in sys.argv else install)()
    except Exception as exc:
        print('\nERROR R3:', exc)
        sys.exit(1)
