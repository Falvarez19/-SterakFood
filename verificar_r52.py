"""Tests de R5.2 en BD temporal. No realiza consultas ni POST a Neon."""
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    root = next((p for p in (HERE, *HERE.parents) if (p/'manage.py').is_file()), None)
    if root is None:
        print('Falta manage.py; extraer dentro de SterakFood.')
        return 1
    for p in (root/'.venv'/'Scripts'/'python.exe', root/'venv'/'Scripts'/'python.exe'):
        if p.is_file():
            exe = str(p)
            break
    else:
        exe = sys.executable
    env=dict(os.environ,DJANGO_SETTINGS_MODULE='SisPedidos.settings_desktop',PYTHONDONTWRITEBYTECODE='1')
    args=['test','desktop6e.tests_6f12f_r2','desktop6e.tests_6f12f_r3',
          'desktop6e.tests_historial_6f12f','desktop6e.tests_historial_ticket_r42',
          'desktop6e.tests_cobros_online_r52','--settings=SisPedidos.settings_desktop','--noinput']
    print('=== R5.2: PRUEBAS AISLADAS ===', flush=True)
    for cmd in (['check','--settings=SisPedidos.settings_desktop'],args):
        print('>>> python manage.py '+' '.join(cmd), flush=True)
        r=subprocess.run([exe,str(root/'manage.py'),*cmd],cwd=str(root),env=env)
        if r.returncode:
            print('R52_PRUEBAS_FALLARON',flush=True)
            return r.returncode
    print('R52_PRUEBAS_OK_SIN_COBROS_REALES',flush=True)
    return 0


if __name__=='__main__':
    sys.exit(main())
