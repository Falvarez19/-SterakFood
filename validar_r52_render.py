"""R5.2 GET-only: comprueba receptor y nuevo endpoint de acuse en Render.

No POST, no escribe datos, no cambia flags ni migra. Usa credenciales Desktop
cifradas desde BD local sin mostrarlas en consola.
"""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent

def root():
    for p in (HERE,*HERE.parents):
        if (p/'manage.py').is_file() and (p/'SisPedidos'/'settings_desktop.py').is_file():
            return p
    raise RuntimeError('Extrae este paquete al lado de manage.py.')

def python_env(path):
    for f in (path/'.venv'/'Scripts'/'python.exe',path/'venv'/'Scripts'/'python.exe'):
        if f.is_file(): return str(f)
    return sys.executable

def check():
    import django
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
    django.setup()
    import requests
    from uuid import uuid4
    from django.conf import settings
    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eDevice
    from desktop6c.security import clean_server_url, decrypt_token
    if not getattr(settings,'STERAK_DESKTOP_MODE',False):
        raise RuntimeError('No esta seleccionado Desktop.')
    if getattr(settings,'STERAK_6F12F_R52_DESKTOP', False):
        raise RuntimeError('R5.2 Desktop aparece ACTIVO. Detener, no cobrar.')
    link=DesktopLink.objects.first()
    dev=Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not dev:
        raise RuntimeError('Desktop no esta vinculado o no tiene identificador.')
    base=clean_server_url(link.server_url)
    headers={
       'Authorization':'Bearer '+decrypt_token(link.token_ciphertext),
       'X-Sterak-Device':str(dev.uid),
       'X-Sterak-Installation':str(link.web_instance_id),
       'Accept':'application/json',
    }
    def get(uri):
        with requests.get(base+uri,headers=headers,timeout=(5,18),allow_redirects=False) as r:
            if r.status_code!=200:
                raise RuntimeError('Render GET HTTP '+str(r.status_code)+' (puede faltar deploy).')
            if len(r.content)>20000:
                raise RuntimeError('Respuesta excesiva de Render.')
            data=r.json()
            if not isinstance(data,dict):
                raise RuntimeError('Respuesta JSON inesperada.')
            return data
    receptor=get('/desktop/api/v1/cobros-6f12f/')
    if (receptor.get('status')!='ok' or receptor.get('schema')!=1 or
        receptor.get('postgresql') is not True or
        receptor.get('cobros_habilitados') is not False or
        receptor.get('installation_id')!=str(link.web_instance_id) or
        receptor.get('device_id')!=str(dev.uid)):
        raise RuntimeError('Receptor de cobros invalido o habilitado: NO avanzar.')
    print('[OK] Receptor Neon autenticado, PostgreSQL y flag cobros APAGADO.',flush=True)
    random_op=uuid4()
    estado=get('/desktop/api/v1/cobros-6f12f/estado/'+str(random_op)+'/')
    if (estado.get('status')!='ok' or estado.get('confirmado') is not False or 'cobro' in estado):
        raise RuntimeError('Endpoint de consulta R5.2 inesperado. Detener.')
    print('[OK] Nuevo endpoint de estado R5.2 responde GET 200 / confirmado=False.',flush=True)
    print('[OK] No se envio POST ni se genero venta, deuda o factura.',flush=True)
    print('6F12F_R52_RENDER_GET_OK_COBROS_BLOQUEADOS',flush=True)

if __name__=='__main__':
    try:
        if '--interno' in sys.argv:
            check()
        else:
            r=root()
            rc=subprocess.run([python_env(r),str(Path(__file__).resolve()),'--interno'],cwd=r,
                              env={**os.environ,'DJANGO_SETTINGS_MODULE':'SisPedidos.settings_desktop'})
            sys.exit(rc.returncode)
    except Exception as e:
        print('[BLOQUEADO] GET R5.2:',type(e).__name__,str(e),file=sys.stderr,flush=True)
        sys.exit(1)
