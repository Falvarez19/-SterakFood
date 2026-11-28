#!/usr/bin/env python3
"""Importación inicial del catálogo desde un respaldo de Render a Neon.

NO toca Render ni las SQLite de las cajas. NO modifica archivos multimedia.
Ejecutar desde la raíz del repositorio SterakFood, donde está manage.py.
"""
from __future__ import annotations

import argparse
import collections
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import parse_qs, urlsplit

MODELOS = {
    'pedidos.categoria': 19,
    'pedidos.producto': 84,
    'pedidos.puntoventa': 1,
    'pedidos.configuracion': 1,
}


def abortar(mensaje):
    print('\nNO SE MODIFICÓ RENDER. IMPORTACIÓN CANCELADA: ' + mensaje)
    raise SystemExit(1)


def backup():
    raiz = Path.cwd()
    posibles = []
    for carpeta in [raiz, Path.home() / 'Downloads', Path.home() / 'Descargas', Path.home() / 'Desktop', Path.home() / 'Escritorio']:
        if carpeta.is_dir():
            posibles.extend(carpeta.glob('backup_buffet_completo*.tar.gz'))
    # Evitar seguir con un respaldo cualquiera.
    posibles = [p for p in set(posibles) if p.is_file()]
    if not posibles:
        ruta = input('Ruta completa de backup_buffet_completo.tar.gz: ').strip().strip('"')
        p = Path(ruta).expanduser()
        if not p.is_file():
            abortar('No se encontró el archivo del respaldo.')
        posibles = [p]
    if len(posibles) > 1:
        print('Se encontraron varios respaldos:')
        for indice, p in enumerate(sorted(posibles, key=lambda x: x.stat().st_mtime, reverse=True), 1):
            print(f'  {indice}. {p}')
        indice = input('Número de respaldo a importar: ').strip()
        if not indice.isdigit() or int(indice) not in range(1, len(posibles)+1):
            abortar('Selección incorrecta.')
        p = sorted(posibles, key=lambda x: x.stat().st_mtime, reverse=True)[int(indice)-1]
    else:
        p = posibles[0]
    print('Respaldo seleccionado:', p.name)
    with tarfile.open(p, 'r:gz') as t:
        m = t.getmember('backup.json')
        if m.size > 15_000_000:
            abortar('El JSON excede el límite de seguridad.')
        f = t.extractfile(m)
        if f is None:
            abortar('Falta backup.json dentro del archivo.')
        datos = json.loads(f.read().decode('utf-8-sig'))
        fotos = sum(1 for a in t.getmembers() if a.isfile() and a.name.startswith('media/'))
    if not isinstance(datos, list):
        abortar('El contenido del respaldo no es un fixture Django.')
    tipos = collections.Counter(x.get('model') for x in datos if isinstance(x, dict))
    if tipos != collections.Counter(MODELOS):
        abortar('El respaldo no coincide con el catálogo verificado: ' + repr(tipos))
    for x in datos:
        if not isinstance(x, dict) or type(x.get('pk')) is not int or not isinstance(x.get('fields'), dict):
            abortar('Se detectó un registro inválido en el respaldo.')
    print('Catálogo comprobado:', ', '.join(f'{n} {modelo}' for modelo, n in tipos.items()))
    print(f'Archivos multimedia en el respaldo: {fotos} (NO se cargan en PostgreSQL).')
    return datos


def leer_url_del_portapapeles():
    """Obtiene la URL SOLO del portapapeles de Windows; nunca la imprime.

    Funciona aunque la consola CMD no permita pegar con Ctrl+V o clic derecho.
    No pasa la URL como argumento de un comando ni la guarda en archivos.
    """
    if os.name != 'nt':
        abortar('Este modo de portapapeles fue diseñado para Windows.')
    try:
        # PowerShell es parte de Windows; únicamente solicita el texto del
        # portapapeles, sin enviar contraseñas como parámetro del proceso.
        kwargs = {'capture_output': True, 'text': True, 'timeout': 12,
                  'encoding': 'utf-8', 'errors': 'replace'}
        if hasattr(subprocess, 'CREATE_NO_WINDOW'):
            kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
        r = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
             'Get-Clipboard -Raw'], **kwargs)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass
    # Respaldo adicional: algunos Windows permiten Tkinter pero no PowerShell.
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        try:
            return root.clipboard_get().strip()
        finally:
            root.destroy()
    except Exception:
        abortar('No pude leer el portapapeles de Windows. Volvé a Neon, '
                'pulsá Copy junto a Connection string y ejecutá otra vez.')


def url_neon():
    print('\nNO necesitás pegar nada en esta ventana CMD.')
    print('Primero, en Neon: Connect > desactivar Connection pooling > Copy de Connection string.')
    input('Cuando la URL esté COPIADA, presioná ENTER para leer el portapapeles: ')
    raw = leer_url_del_portapapeles()
    p = urlsplit(raw)
    if p.scheme not in ('postgresql', 'postgres'):
        abortar('El portapapeles no contiene una URL PostgreSQL. '
                'En Neon, pulsá Copy junto a Connection string (sin copiar comandos psql).')
    if not p.hostname or not p.hostname.lower().endswith('.neon.tech'):
        abortar('Por seguridad, solo se admite una URL del servicio Neon.')
    if not p.username or not p.password or not p.path or p.path == '/':
        abortar('La URL no contiene usuario, clave o nombre de base.')
    q = parse_qs(p.query)
    if q.get('sslmode', [''])[0] not in ('require', 'verify-ca', 'verify-full'):
        abortar('En Neon la cadena debe incluir sslmode=require (o verificación superior).')
    if '-pooler.' in p.hostname:
        abortar('Copiaste la URL con Connection pooling. Desactivalo en Neon y copiá de nuevo.')
    os.environ['DATABASE_URL'] = raw
    # Clave efímera exclusiva del proceso de importación; NO afecta Render.
    os.environ.setdefault('SECRET_KEY', secrets.token_urlsafe(48))
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings'


def preparar_django():
    if not Path('manage.py').is_file():
        abortar('Colocá los archivos del ZIP en la misma carpeta que manage.py y ejecutá allí.')
    try:
        import django
        django.setup()
        from django.db import connection
        from django.core.management import call_command
    except Exception as exc:
        abortar('No se pudo iniciar Django. Revisá que el entorno Python tenga requirements.txt instalado. ' + str(exc))
    if connection.vendor != 'postgresql':
        abortar('La conexión activa no es PostgreSQL. No se migrará ninguna base.')
    return connection, call_command


def importar():
    datos = backup()  # Primero validamos el respaldo, incluso antes de solicitar credenciales.
    url_neon()
    connection, call_command = preparar_django()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'public'")
            tablas = [fila[0] for fila in cursor.fetchall()]
    except Exception as exc:
        abortar('No se pudo conectar a Neon: ' + type(exc).__name__ + '. Comprobá la URL y conexión.')
    if tablas:
        abortar('Neon no está vacío (hay tablas). No queremos sobrescribir datos. No ejecutes dos veces este importador.')
    print('\nConexión correcta. Neon está vacío. Preparando tablas Django...')
    try:
        call_command('migrate', interactive=False, verbosity=1)
        from pedidos.models import Categoria, Producto, PuntoVenta, Configuracion
        if any(q.objects.exists() for q in (Categoria, Producto, PuntoVenta, Configuracion)):
            abortar('Las migraciones generaron datos iniciales. No se sobrescribirán automáticamente.')
        # loaddata tiene su propia transacción atómica, sin borrar tablas ni datos preexistentes.
        with tempfile.TemporaryDirectory(prefix='sterak-neon-') as temporal:
            fixture = Path(temporal) / 'respaldo_catalogo.json'
            fixture.write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
            call_command('loaddata', str(fixture), verbosity=1)
        presentes = {
            'pedidos.categoria': Categoria.objects.count(),
            'pedidos.producto': Producto.objects.count(),
            'pedidos.puntoventa': PuntoVenta.objects.count(),
            'pedidos.configuracion': Configuracion.objects.count(),
        }
        if presentes != MODELOS:
            abortar('El total cargado no coincide con el respaldo. Revisar antes de activar Render: '+repr(presentes))
        Path('NEON_IMPORTACION_OK.txt').write_text(
            'SterakFood catálogo en Neon: importación verificada.\\n'
            + '\\n'.join(f'{modelo}: {cantidad}' for modelo, cantidad in presentes.items())
            + '\\nIMPORTANTE: las fotos NO se subieron. NO cambiar Render hasta resolver multimedia, administración y vínculo de cajas.\\n',
            encoding='utf-8',
        )
        print('\nIMPORTACIÓN COMPLETADA: catálogo en Neon y cantidades comprobadas.')
        print('Reporte: NEON_IMPORTACION_OK.txt')
        print('ATENCIÓN: Render sigue sin cambiar; faltan imágenes y vinculación previa de Desktop.')
    except SystemExit:
        raise
    except Exception as exc:
        print('\nERROR durante migración/importación: ' + type(exc).__name__ + ': ' + str(exc))
        print('No cambies DATABASE_URL en Render. Las tablas pudieron crearse parcialmente; no vuelvas a ejecutar sin revisarlas.')
        raise SystemExit(2)


def admin():
    url_neon()
    connection, call_command = preparar_django()
    from django.contrib.auth import get_user_model
    from django.db import connection as conn
    if 'auth_user' not in conn.introspection.table_names():
        abortar('Todavía no se crearon tablas Django en Neon. Ejecutá primero la importación.')
    print('\nCrearás una cuenta de administrador nueva, que se guardará en Neon.')
    print('La contraseña se introduce en Django de forma oculta.')
    call_command('createsuperuser', interactive=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Importar catálogo Django de Render a Neon sin tocar Render')
    parser.add_argument('--admin', action='store_true', help='Crear un administrador nuevo en Neon')
    args = parser.parse_args()
    admin() if args.admin else importar()
