"""Verificación portátil desde cualquiera de las carpetas del ZIP."""
import subprocess
import sys
from pathlib import Path


def main():
    base=Path(__file__).resolve().parent
    for candidato in (base,*base.parents):
        if (candidato/'manage.py').is_file():
            root=candidato
            break
    else:
        raise RuntimeError('No se encontró manage.py')
    for args in (
        ('check','--settings=SisPedidos.settings_desktop'),
        ('test','desktop6e.tests_historial_6f12f','--settings=SisPedidos.settings_desktop','--noinput'),
    ):
        print('>>>',sys.executable,'manage.py',*args,flush=True)
        subprocess.run([sys.executable,str(root/'manage.py'),*args],cwd=root,check=True)
    print('6F12F_R4_PRUEBAS_OK')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('ERROR:',exc,file=sys.stderr)
        sys.exit(1)
