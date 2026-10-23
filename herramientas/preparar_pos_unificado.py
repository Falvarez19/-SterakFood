"""Prepara backup local, migraciones y estáticos en una ventana de consola controlada."""
import os,sys,subprocess,sqlite3,datetime,shutil
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
LOCAL=BASE/'datos_locales'
DB=LOCAL/'sanmartin_local.sqlite3'
KEY=LOCAL/'django_secret.txt'

def ejecutar(args):
    p=subprocess.run([sys.executable,'manage.py',*args],env=env,cwd=BASE)
    if p.returncode:raise RuntimeError('Falló '+' '.join(args))

if not DB.exists() or not KEY.exists():
    raise SystemExit('No se puede preparar el POS: falta la base de datos histórica o clave local. NO se creó una caja vacía.')
# Evitar alterar DB en uso
import socket
for port in [8080,8090]:
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=.7):
            raise SystemExit('El POS local está abierto. Cerralo fuera del servicio antes de instalar.')
    except OSError: pass
backups=LOCAL/'copias_seguridad';backups.mkdir(exist_ok=True)
out=backups/('sanmartin_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.sqlite3')
with sqlite3.connect(DB) as source, sqlite3.connect(out) as target:source.backup(target)
print('Copia de seguridad de SQLite:',out)
env=os.environ.copy();env['SM_LOCAL_MODE']='1';env['SM_LOCAL_IP']='127.0.0.1';env.pop('DATABASE_URL',None)
# Si Django encuentra una migración cruzada la ejecución aborta (no crea datos ficticios).
ejecutar(['check'])
ejecutar(['migrate','--noinput'])
ejecutar(['collectstatic','--noinput'])
print('BASE LOCAL PREPARADA. Ninguna venta fue enviada a Render.')
