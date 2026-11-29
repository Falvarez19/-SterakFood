"""SterakFood 6F12F R5.1: auditoría estrictamente de lectura.

No instala código, no migra, no escribe en BD, no envía POST a Render,
no usa el endpoint de cobro para otra cosa que GET. Las pruebas Django
crean su propia base de TEST según la configuración del proyecto.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # No escribir __pycache__ durante la auditoría.
TESTS = (
    'desktop6e.tests_6f12f_r2',
    'desktop6e.tests_6f12f_r3',
    'desktop6e.tests_historial_6f12f',
    'desktop6e.tests_historial_ticket_r42',
)


def proyecto():
    for folder in (HERE, *HERE.parents):
        if (folder / 'manage.py').is_file() and (folder / 'SisPedidos' / 'settings_desktop.py').is_file():
            return folder
    raise RuntimeError('No encuentro SterakFood junto a manage.py. Extraé esta carpeta DENTRO del proyecto.')


def python_actual(root):
    # Ejecutar con el mismo entorno que sirvió para instalar los parches anteriores.
    # Un entorno virtual local tiene prioridad para evitar dependencias del sistema.
    for p in (root / '.venv' / 'Scripts' / 'python.exe',
              root / 'venv' / 'Scripts' / 'python.exe'):
        if p.is_file():
            return str(p)
    return sys.executable


def pruebas(root, python):
    env = dict(os.environ, DJANGO_SETTINGS_MODULE='SisPedidos.settings_desktop',
               PYTHONDONTWRITEBYTECODE='1')
    for titulo, params in (
        ('Django check Desktop', ('check', '--settings=SisPedidos.settings_desktop')),
        ('Pruebas R2/R3/R4/R4.2 en base aislada',
         ('test', *TESTS, '--settings=SisPedidos.settings_desktop', '--noinput')),
    ):
        print('\n>>> ' + titulo, flush=True)
        result = subprocess.run([python, str(root / 'manage.py'), *params], cwd=str(root), env=env)
        if result.returncode:
            print('[BLOQUEADO] ' + titulo + ' no pasó. No se habilitan cobros.', flush=True)
            return False
        print('[OK] ' + titulo, flush=True)
    return True


def diagnostico(root, mesa):
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    sys.path.insert(0, str(root))
    import django
    django.setup()
    import requests
    from django.conf import settings
    from django.db import connection
    from desktop6c.models import DesktopLink, RemoteObjectMap
    from desktop6c.security import clean_server_url, decrypt_token
    from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
    from pedidos.models import RespaldoMesasLocal

    fallos = []

    def confirmar(condicion, etiqueta, causa):
        print(('[OK] ' if condicion else '[BLOQUEADO] ') + etiqueta, flush=True)
        if not condicion:
            fallos.append(causa)
        return condicion

    print('\n=== DIAGNÓSTICO LOCAL Y RENDER (GET ÚNICAMENTE) ===', flush=True)
    if not confirmar(bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)),
                     'Modo Desktop seleccionado', 'settings_desktop no activó STERAK_DESKTOP_MODE'):
        return False
    confirmar(bool(getattr(settings, 'STERAK_6F12E_PILOTO', False)),
              'Piloto de comandas 6F12E habilitado', 'El piloto de comandas no está activo')
    confirmar(connection.vendor == 'sqlite', 'SQLite local para Desktop',
              'La base del Desktop no es SQLite')

    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not confirmar(bool(link and device), 'Equipo vinculado y registrado localmente',
                     'Desktop no está vinculado a Render'):
        return False

    checkpoint = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    registro = RespaldoMesasLocal.objects.filter(pk=1).first()
    confirmar(bool(checkpoint and checkpoint.inicializado), 'Sincronización de comandas inicializada',
              'Sincronización de comandas sin inicializar')
    confirmar(bool(checkpoint and not checkpoint.conflict), 'Sin conflicto de sincronización',
              'Hay un conflicto pendiente de comandas')
    confirmar(bool(checkpoint and registro and checkpoint.local_version == registro.version),
              'Versiones SQLite y checkpoint local coinciden',
              'El checkpoint local no coincide con las mesas de SQLite')
    print('[INFO] Mapeos de productos existentes: %s' %
          RemoteObjectMap.objects.filter(kind='producto').count(), flush=True)

    try:
        base = clean_server_url(link.server_url)
        headers = {
            'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
            'X-Sterak-Device': str(device.uid),
            'X-Sterak-Installation': str(link.web_instance_id),
            'Accept': 'application/json',
        }
    except Exception as exc:
        print('[BLOQUEADO] No se pudieron preparar las credenciales vinculadas: ' +
              type(exc).__name__, flush=True)
        return False

    def get_json(path, limite):
        try:
            with requests.get(base + path, headers=headers, timeout=(5, 18),
                              allow_redirects=False) as respuesta:
                if respuesta.status_code != 200:
                    raise ValueError('HTTP ' + str(respuesta.status_code))
                if len(respuesta.content) > limite:
                    raise ValueError('Respuesta excede límite permitido')
                data = respuesta.json()
                if not isinstance(data, dict):
                    raise ValueError('La respuesta no es un objeto JSON')
                return data
        except (requests.RequestException, ValueError, UnicodeError) as exc:
            print('[BLOQUEADO] Consulta protegida falló: ' + type(exc).__name__ +
                  (' (' + str(exc) + ')' if isinstance(exc, ValueError) else ''), flush=True)
            return None

    # Esta petición GET es un diagnóstico ya implementado por R2, NUNCA un cobro.
    estado = get_json('/desktop/api/v1/cobros-6f12f/', 16000)
    if estado is None:
        fallos.append('Render no respondió al diagnóstico de cobros')
    else:
        confirmar(estado.get('status') == 'ok' and type(estado.get('schema')) is int
                  and estado['schema'] == 1, 'Protocolo receptor R2 válido',
                  'Protocolo de cobros de Render incompatible')
        confirmar(estado.get('installation_id') == str(link.web_instance_id)
                  and estado.get('device_id') == str(device.uid),
                  'Identidad de restaurante y equipo coinciden',
                  'Identidad de equipo o restaurante no coincide')
        confirmar(estado.get('postgresql') is True, 'PostgreSQL persistente confirmado por API',
                  'Render no confirmó PostgreSQL')
        confirmar(estado.get('cobros_habilitados') is False, 'Cobros remotos deshabilitados',
                  'ALERTA: el receptor remoto aparece habilitado; detener el piloto')

    remoto = get_json('/desktop/api/v1/mesas-sync-6f12e/', 900000)
    if remoto is None:
        fallos.append('Render no respondió al estado compartido de mesas')
    else:
        confirmar(remoto.get('status') == 'ok' and
                  remoto.get('installation_id') == str(link.web_instance_id) and
                  type(remoto.get('version')) is int and
                  isinstance(remoto.get('cuentas'), dict),
                  'API de mesas compartidas e identidad válidas',
                  'Las mesas compartidas no respondieron con el contrato esperado')
        if type(remoto.get('version')) is int:
            confirmar(bool(checkpoint and checkpoint.remote_version == remoto['version']),
                      'Versión Neon coincide con el último checkpoint Desktop',
                      'Neon tiene una versión distinta; sincronizá comandas antes de cobrar')
        print('[INFO] Mesas abiertas informadas por Neon: %s' %
              (len(remoto.get('cuentas', {})) if isinstance(remoto.get('cuentas'), dict) else '?'), flush=True)

    if mesa is not None:
        print('\n>>> Prefight R3 para mesa %s (solo lectura)' % mesa, flush=True)
        try:
            from desktop6e.preflight_cobro_6f12f import revisar_mesa, PreflightNoListo
            info = revisar_mesa(mesa)
            print('[OK] Mesa %s conciliada, %s renglones, importe $%s' %
                  (info['mesa'], info['cantidad_renglones'], info['total']), flush=True)
        except (PreflightNoListo, ValueError, TypeError, requests.RequestException) as exc:
            print('[BLOQUEADO] Mesa no apta: ' + str(exc), flush=True)
            fallos.append('El preflight de la mesa elegida no pasó')

    print('\n=== RESULTADO R5.1 ===', flush=True)
    if fallos:
        for n, fallo in enumerate(fallos, 1):
            print('%s. %s' % (n, fallo), flush=True)
        print('6F12F_R51_NO_APTO_SIN_COBROS', flush=True)
        return False
    print('Todas las comprobaciones completadas sin pagos ni cambios de base de datos.', flush=True)
    print('6F12F_R51_AUDITORIA_OK_SIN_COBROS', flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description='R5.1 lectura: pruebas aisladas + APIs protegidas GET.')
    parser.add_argument('--mesa', default=None, help='Opcional: mesa abierta a comprobar, sin cobrar')
    args = parser.parse_args()
    root = proyecto()
    # settings_desktop.py crea un secret.key si no existe; evitar ese efecto lateral.
    perfil = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    perfil_id = hashlib.sha256(str(root.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
    clave = perfil / 'SterakFood' / 'Desktop' / perfil_id / 'secret.key'
    if not clave.is_file():
        print('[BLOQUEADO] Este Desktop no tiene clave local previa. Inicializá Desktop normalmente antes de auditar.', flush=True)
        return 2
    ejecutable = python_actual(root)
    # Los CMD históricos usan `python`; si hay venv, reutilizarlo también para Django setup.
    if os.path.normcase(os.path.abspath(ejecutable)) != os.path.normcase(os.path.abspath(sys.executable)):
        if os.environ.get('STERAK_R51_REEXEC') == '1':
            print('[BLOQUEADO] No se pudo seleccionar Python del entorno virtual.', flush=True)
            return 2
        env = dict(os.environ, STERAK_R51_REEXEC='1', PYTHONDONTWRITEBYTECODE='1')
        return subprocess.run([ejecutable, str(Path(__file__).resolve()), *sys.argv[1:]], env=env).returncode
    print('=== STERAKFOOD 6F12F R5.1 - AUDITORÍA DE COBROS ===', flush=True)
    print('Proyecto: ' + str(root), flush=True)
    print('Acciones: Django check, tests aislados y consultas GET. Sin POST, migraciones ni cobros.', flush=True)
    if not pruebas(root, python_actual(root)):
        return 1
    try:
        return 0 if diagnostico(root, args.mesa) else 2
    except Exception as exc:
        # No se imprimen variables de entorno, credenciales, snapshots ni body de red.
        print('[BLOQUEADO] Falló el diagnóstico de lectura: ' + type(exc).__name__, flush=True)
        print('6F12F_R51_NO_APTO_SIN_COBROS', flush=True)
        return 2


if __name__ == '__main__':
    sys.exit(main())
