"""Checks no destructivos de historial R4.2."""
from pathlib import Path
import os
import subprocess
import sys

here = Path(__file__).resolve().parent
root = next((x for x in (here, *here.parents) if (x / 'manage.py').is_file()), None)
if not root:
    sys.exit('No encuentro manage.py, extraé el paquete dentro del proyecto.')
for args in (
    ('check', '--settings=SisPedidos.settings_desktop'),
    ('test', 'desktop6e.tests_historial_6f12f', 'desktop6e.tests_historial_ticket_r42',
     '--settings=SisPedidos.settings_desktop', '--noinput'),
):
    print('>>> python manage.py', ' '.join(args), flush=True)
    subprocess.run([sys.executable, str(root / 'manage.py'), *args], cwd=root,
                   env={**os.environ, 'DJANGO_SETTINGS_MODULE': 'SisPedidos.settings_desktop'},
                   check=True)
print('6F12F_R42_PRUEBAS_OK')
