"""Instalador 6F12F R3: copia únicamente lógica de preflight, sin cobros.

No modifica views de pago, URL, modelos, migraciones, settings o tablas de negocio.
Al fallar una verificación restaura los archivos instalados en esta ejecución.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

FILES = (
    'desktop6e/preflight_cobro_6f12f.py',
    'desktop6e/management/commands/preflight_cobro_6f12f.py',
    'desktop6e/tests_6f12f_r3.py',
)


def same(a, b):
    return hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest()


def main():
    script_folder = Path(__file__).resolve().parent
    project = script_folder.parent if (script_folder.parent / 'manage.py').is_file() else Path.cwd()
    if not (project / 'manage.py').is_file() or not (project / 'desktop6e' / 'cobros_6f12f.py').is_file():
        raise RuntimeError('Proyecto incorrecto: R3 debe extraerse al lado de manage.py, con R2 instalado.')
    srcroot = script_folder / 'archivos'
    for filename in FILES:
        if not (srcroot / filename).is_file() or not (project / Path(filename).parent).is_dir():
            raise RuntimeError('Estructura incompleta del ZIP: falta ' + filename)
        destiny = project / filename
        if destiny.exists() and not same(destiny, srcroot / filename):
            raise RuntimeError('Ya existe una versión diferente de ' + filename + '. No se reemplazó.')
    created = []
    try:
        for filename in FILES:
            destiny = project / filename
            if not destiny.exists():
                destiny.write_bytes((srcroot / filename).read_bytes())
                created.append(destiny)
                print('[OK] Instalado:', filename)
            else:
                print('[OK] Ya instalado:', filename)
        env = os.environ.copy()
        env['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
        for arguments in (
            ['check', '--settings=SisPedidos.settings_desktop'],
            ['test', 'desktop6e.tests_6f12f_r3', '--settings=SisPedidos.settings_desktop', '--noinput'],
        ):
            print('\n>>>', sys.executable, 'manage.py', ' '.join(arguments), flush=True)
            rc = subprocess.run([sys.executable, str(project / 'manage.py'), *arguments],
                                cwd=str(project), env=env, check=False).returncode
            if rc:
                raise RuntimeError('Django devolvió código ' + str(rc))
    except Exception:
        for p in reversed(created):
            p.unlink(missing_ok=True)
        print('ERROR: Se retiraron los archivos NUEVOS de esta ejecución. No se tocó SQLite.')
        raise
    print('\n6F12F_R3_PREFLIGHT_INSTALADO')
    print('NO HABILITA COBROS, NI CREA VENTAS, NI CAMBIA SQLITE/NEON.')
    print('Prueba de mesa existente: python manage.py preflight_cobro_6f12f --mesa 7 --settings=SisPedidos.settings_desktop')


if __name__ == '__main__':
    print('=== 6F.12F R3 - Preflight seguro Desktop ===', flush=True)
    try:
        main()
    except Exception as exc:
        print('R3_NO_INSTALADO:', exc)
        sys.exit(1)
