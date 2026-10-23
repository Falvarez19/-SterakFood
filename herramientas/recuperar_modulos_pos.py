# -*- coding: utf-8 -*-
"""Restaura unicamente modulos pedidos faltantes; no modifica bases ni ventas."""
import ast
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(__file__).resolve().parent / 'recuperacion_modulos' / 'pedidos'
DST = ROOT / 'pedidos'


def main():
    print('SAN MARTIN - Revision de modulos Django')
    print('Proyecto:', ROOT)
    if not (ROOT / 'manage.py').is_file() or not (DST / 'urls.py').is_file():
        print('ERROR: Ejecuta el instalador desde la raiz correcta de SisteMaSM.')
        return 2
    for name in ('views.py', 'pos_sync_views.py'):
        target = DST / name
        reference = SRC / name
        if target.is_file():
            print('EXISTE:', target.relative_to(ROOT), '- se conserva sin cambios.')
            continue
        if target.exists():
            print('ERROR: destino existente no es archivo:', target)
            return 3
        if not reference.is_file():
            print('ERROR: falta referencia incluida en el paquete:', reference)
            return 4
        source_code = reference.read_bytes()
        try:
            ast.parse(source_code.decode('utf-8-sig'), filename=str(reference))
        except Exception as error:
            print('ERROR: modulo de respaldo invalido:', error)
            return 5
        tmp = target.with_suffix('.py.restauracion_temporal')
        tmp.write_bytes(source_code)
        try:
            os.replace(str(tmp), str(target))
        finally:
            if tmp.exists():
                tmp.unlink()
        print('RESTAURADO:', target.relative_to(ROOT))
    print('Modulos revisados. Ninguna migracion ni dato fue modificado.')
    return 0

if __name__ == '__main__':
    sys.exit(main())
