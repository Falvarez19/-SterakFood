#!/usr/bin/env python3
"""Instalador de archivos R2. NO realiza cobros, migraciones ni deploy."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
from datetime import datetime
from uuid import uuid4

MARCA = '6F12F_R2_RECEPTOR_INSTALADO'
URL_MARK = '# SF_6F12F_R2_COBROS_ENDPOINT'
SET_MARK = '# SF_6F12F_R2_COBROS_FLAGS'
URL_ADD = '''\n\n# SF_6F12F_R2_COBROS_ENDPOINT\nfrom desktop6e.cobros_6f12f import api as _sf12f_cobros_api\nurlpatterns.append(path('api/v1/cobros-6f12f/', _sf12f_cobros_api, name='cobros_6f12f'))\n'''
SET_ADD = '''\n\n# SF_6F12F_R2_COBROS_FLAGS\n# Predeterminado: SIEMPRE desactivado. No habilitar durante pruebas de R2.\nSTERAK_6F12F_COBROS_SERVIDOR = os.environ.get('STERAK_6F12F_COBROS_SERVIDOR', '0').strip() == '1'\n'''


def root_path():
    here = Path(__file__).resolve().parent
    for p in (here, here.parent):
        if (p / 'manage.py').is_file() and (p / 'SisPedidos').is_dir():
            return p
    raise RuntimeError('Carpeta incorrecta: colocar Sterak_6F12F_R2 dentro del proyecto junto a manage.py.')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply(root):
    pack = Path(__file__).resolve().parent / 'files'
    items = {
        'desktop6e/cobros_6f12f.py': pack / 'desktop6e/cobros_6f12f.py',
        'desktop6e/tests_6f12f_r2.py': pack / 'desktop6e/tests_6f12f_r2.py',
    }
    # Evitar introducir archivos distintos si ya había código personal.
    for relative, source in items.items():
        target = root / relative
        if not source.is_file():
            raise RuntimeError('El paquete ZIP está incompleto: ' + relative)
        if target.exists() and sha(source) != sha(target):
            raise RuntimeError('Hay una versión diferente de ' + relative + '. No se sobreescribió.')

    path_url = root / 'desktop6c/urls.py'
    path_set = root / 'SisPedidos/settings.py'
    urls = path_url.read_text(encoding='utf-8')
    settings = path_set.read_text(encoding='utf-8')
    if URL_MARK not in urls:
        if "path('api/v1/mesas-sync-6f12e/'" not in urls:
            raise RuntimeError('Falta 6F12E en desktop6c/urls.py. Abortado.')
        urls += URL_ADD
    elif 'cobros-6f12f/' not in urls:
        raise RuntimeError('Marca R2 incompleta en urls.py. No se modificó.')
    if SET_MARK not in settings:
        if 'STERAK_6F12E_PILOTO' not in settings:
            raise RuntimeError('Falta la bandera 6F12E en settings.py. Abortado.')
        settings += SET_ADD
    elif 'STERAK_6F12F_COBROS_SERVIDOR' not in settings:
        raise RuntimeError('Marca R2 incompleta en settings.py. No se modificó.')

    # Comprobaciones sintácticas ANTES de escribir en el proyecto.
    for p in items.values():
        py_compile.compile(str(p), doraise=True)
    compile(urls, str(path_url), 'exec')
    compile(settings, str(path_set), 'exec')
    dest = root / 'respaldos_6f12f' / ('r2_codigo_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:6])
    dest.mkdir(parents=True, exist_ok=False)
    copia = [path_url, path_set]
    for path in copia:
        shutil.copy2(path, dest / path.name.replace('.py', '_' + path.parent.name + '.py'))
    record = {'version': '6F12F_R2', 'archivo_original': [], 'cobros_habilitados': False}
    for p in copia:
        record['archivo_original'].append({'ruta': str(p.relative_to(root)), 'sha256': sha(p)})
    (dest / 'MANIFEST.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    try:
        for relative, source in items.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(source, target)
        if path_url.read_text(encoding='utf-8') != urls:
            path_url.write_text(urls, encoding='utf-8', newline='\n')
        if path_set.read_text(encoding='utf-8') != settings:
            path_set.write_text(settings, encoding='utf-8', newline='\n')
        # check no entra en DB ni requiere migraciones. Desktop: SQLite configurado localmente.
        env = os.environ.copy()
        env['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
        print('\n=== Validacion Django Desktop ===', flush=True)
        code = subprocess.run([sys.executable, str(root / 'manage.py'), 'check',
                               '--settings=SisPedidos.settings_desktop'], cwd=root, env=env, check=False)
        if code.returncode != 0:
            raise RuntimeError('Django check no pasó. Revisa dependencias antes de publicar.')
    except Exception:
        # Restaurar original (backup ya verificado) para no dejar rutas con archivos incompletos.
        for orig in copia:
            back = dest / orig.name.replace('.py', '_' + orig.parent.name + '.py')
            shutil.copy2(back, orig)
        raise

    print('\nR2 instalado para DESARROLLO. No hay cobros habilitados.')
    print('Respaldo archivos: ' + str(dest))
    print('Proxima prueba: python manage.py test desktop6e.tests_6f12f_r2 --settings=SisPedidos.settings_desktop')
    print(MARCA)


def main():
    print('=== STERAKFOOD 6F.12F R2 - RECEPTOR ATOMICO (BLOQUEADO) ===', flush=True)
    try:
        root = root_path()
        print('Proyecto: ' + str(root))
        apply(root)
    except Exception as exc:
        print('ERROR R2: ' + str(exc))
        print('6F12F_R2_NO_INSTALADO')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
