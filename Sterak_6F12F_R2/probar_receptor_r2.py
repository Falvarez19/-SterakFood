#!/usr/bin/env python3
"""GET solamente. Verifica estado del receptor sin crear Pedido ni cerrar mesas."""
import os
from pathlib import Path
import sys


def run():
    root = Path(__file__).resolve().parent.parent
    if not (root / 'manage.py').is_file():
        raise RuntimeError('El archivo debe estar en Sterak_6F12F_R2/ dentro del proyecto.')
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    sys.path.insert(0, str(root))
    import django
    django.setup()
    import requests
    from desktop6c.models import DesktopLink
    from desktop6c.security import clean_server_url, decrypt_token
    from desktop6e.models import Desktop6eDevice
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not device:
        raise RuntimeError('Desktop no vinculado. Primero completar 6F.12E.')
    base = clean_server_url(link.server_url)
    headers = {'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
               'X-Sterak-Device': str(device.uid),
               'X-Sterak-Installation': str(link.web_instance_id),
               'Accept': 'application/json'}
    with requests.get(base + '/desktop/api/v1/cobros-6f12f/',
                      headers=headers, timeout=(6, 22), allow_redirects=False) as response:
        if response.status_code != 200:
            raise RuntimeError('Receptor 6F.12F no listo: HTTP ' + str(response.status_code))
        datos = response.json()
        if (datos.get('status') != 'ok' or datos.get('schema') != 1 or
                datos.get('device_id') != str(device.uid) or
                datos.get('installation_id') != str(link.web_instance_id) or
                datos.get('postgresql') is not True or
                datos.get('cobros_habilitados') is not False):
            raise RuntimeError('El receptor no está configurado de forma segura (sin cobros).')
    print('[OK] PostgreSQL en Neon y equipo autenticado')
    print('[OK] Receptor 6F.12F instalado - COBROS DESHABILITADOS')
    print('6F12F_R2_RECEPTOR_VERIFICADO')


if __name__ == '__main__':
    try:
        run()
    except Exception as e:
        print('ERROR: ' + str(e))
        sys.exit(1)
