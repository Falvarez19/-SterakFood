"""R5.3 GET sin modificar ventas, valida despliegue y bloqueos."""
from __future__ import annotations
import os,sys,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent

def project():
    for p in (HERE,*HERE.parents):
        if (p/'manage.py').is_file():return p
    raise RuntimeError('No se encontró manage.py.')

def python_exec(p):
    for n in ('.venv/Scripts/python.exe','venv/Scripts/python.exe'):
        f=p/n
        if f.is_file():return str(f)
    return sys.executable

def check():
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
    import django
    django.setup()
    import requests
    from django.conf import settings
    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eDevice
    from desktop6c.security import clean_server_url,decrypt_token
    if not settings.STERAK_DESKTOP_MODE:raise RuntimeError('El chequeo debe ejecutarse desde Desktop.')
    if getattr(settings,'STERAK_6F12F_R52_DESKTOP',False):
        raise RuntimeError('El cobro Desktop figura activo, NO continuar.')
    link=DesktopLink.objects.first()
    dev=Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not dev:raise RuntimeError('Desktop no está vinculado con Neon.')
    headers={'Authorization':'Bearer '+decrypt_token(link.token_ciphertext),
      'X-Sterak-Device':str(dev.uid),'X-Sterak-Installation':str(link.web_instance_id),
      'Accept':'application/json'}
    url=clean_server_url(link.server_url)+'/desktop/api/v1/cobros-6f12f/'
    with requests.get(url,headers=headers,timeout=(5,18),allow_redirects=False) as r:
        if r.status_code!=200 or len(r.content)>17000:
            raise RuntimeError('Render no devolvió R5.3 por GET: HTTP '+str(r.status_code))
        data=r.json()
    if not isinstance(data,dict):raise RuntimeError('Respuesta remota incompatible.')
    if data.get('r53_guardas')!='equipo_y_mesa':
        raise RuntimeError('Render NO tiene las guardas R5.3 desplegadas o visibles.')
    if data.get('installation_id')!=str(link.web_instance_id) or data.get('device_id')!=str(dev.uid):
        raise RuntimeError('Identidad remota no coincide.')
    if data.get('postgresql') is not True:raise RuntimeError('Render no confirmó PostgreSQL.')
    if data.get('cobros_habilitados') is not False:
        raise RuntimeError('¡Cobros aparecen ACTIVOS! Detener y revisar variables antes de probar.')
    print('[OK] R5.3 publicada con restricción por equipo y mesa.',flush=True)
    print('[OK] Este equipo aún no puede cobrar; ninguno de sus pagos se activó.',flush=True)
    print('[INFO] UUID equipo piloto (NO es contraseña):',dev.uid,flush=True)
    print('[INFO] Instancias de servidor y equipo validadas por GET.',flush=True)
    print('6F12F_R53_GET_OK_COBROS_BLOQUEADOS',flush=True)

if __name__=='__main__':
    try:
        if '--interno' in sys.argv:check()
        else:
            base=project()
            rc=subprocess.run([python_exec(base),str(Path(__file__).resolve()),'--interno'],cwd=base,
                env={**os.environ,'DJANGO_SETTINGS_MODULE':'SisPedidos.settings_desktop'})
            sys.exit(rc.returncode)
    except Exception as e:
        print('[BLOQUEADO]:',type(e).__name__,str(e),file=sys.stderr,flush=True)
        sys.exit(1)
