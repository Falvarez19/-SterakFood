#!/usr/bin/env python3
"""Comprobación SOLO LECTURA de Neon. Lee credenciales desde portapapeles, nunca las guarda."""
import os, re, secrets, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT=Path(__file__).resolve().parent

def fail(msg):
    print('VERIFICACION NO COMPLETADA:',msg)
    sys.exit(1)

def clipboard():
    if os.name!='nt':fail('Herramienta exclusiva para Windows.')
    kw={'capture_output':True,'text':True,'timeout':12,'encoding':'utf-8','errors':'replace'}
    if hasattr(subprocess,'CREATE_NO_WINDOW'):kw['creationflags']=subprocess.CREATE_NO_WINDOW
    try:
        p=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command','Get-Clipboard -Raw'],**kw)
        if p.returncode==0 and p.stdout.strip():return p.stdout.strip()
    except (OSError,subprocess.TimeoutExpired): pass
    try:
        from tkinter import Tk
        root=Tk();root.withdraw()
        try:return root.clipboard_get().strip()
        finally:root.destroy()
    except Exception:fail('No se pudo leer el portapapeles.')

def main():
    if not (ROOT/'manage.py').is_file():fail('Extrae el paquete junto a manage.py.')
    if not (ROOT/'NEON_FOTOS_OK.txt').is_file():fail('No existe NEON_FOTOS_OK.txt: revisa el CMD 04.')
    if not (ROOT/'sf_neon_media'/'models.py').is_file():fail('Falta sf_neon_media: revisa la instalacion R4.')
    if '# SF_NEON_MEDIA_R4_START' not in (ROOT/'SisPedidos'/'settings.py').read_text(encoding='utf-8-sig'):
        fail('R4 no esta instalado en settings.py.')
    print('En Neon > Connect > Connection pooling OFF > Copy Connection string.')
    input('Con la cadena copiada, presiona Enter: ')
    raw=clipboard()
    u=urlsplit(raw)
    if (u.scheme not in ('postgres','postgresql') or not u.hostname or
        not u.hostname.endswith('.neon.tech') or '-pooler.' in u.hostname or
        not u.username or not u.password or not u.path.strip('/') or
        parse_qs(u.query).get('sslmode',[''])[0] not in ('require','verify-full','verify-ca')):
        fail('La URL en el portapapeles no es una conexion DIRECTA SSL de Neon.')
    os.environ['DATABASE_URL']=raw
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings'
    os.environ.setdefault('SECRET_KEY',secrets.token_urlsafe(48))
    import django
    django.setup()
    from django.db import connection
    from django.contrib.auth import get_user_model
    from pedidos.models import PuntoVenta, Categoria, Producto, Configuracion
    from desktop6c.models import WebInstallation
    from sf_neon_media.models import StoredMedia
    if connection.vendor!='postgresql':fail('No se esta usando PostgreSQL.')
    with connection.cursor() as c:c.execute('SELECT 1');c.fetchone()
    counts={
        'puntos de venta':PuntoVenta.objects.count(),
        'categorias':Categoria.objects.count(),
        'productos':Producto.objects.count(),
        'configuraciones':Configuracion.objects.count(),
        'fotos almacenadas':StoredMedia.objects.count(),
        'administradores':get_user_model().objects.filter(is_superuser=True,is_active=True).count(),
    }
    for name,n in counts.items():print('  '+name+': '+str(n))
    esperados={'puntos de venta':1,'categorias':19,'productos':84,'configuraciones':1,'fotos almacenadas':58}
    for name,n in esperados.items():
        if counts[name]!=n:fail(f'{name}: esperado {n}; encontrado {counts[name]}. No publicar.')
    if counts['administradores']<1:fail('Falta crear usuario superusuario en Neon.')
    fotos=list(Producto.objects.exclude(imagen='').exclude(imagen__isnull=True).values_list('imagen',flat=True))
    faltantes=set(fotos)-set(StoredMedia.objects.filter(name__in=fotos).values_list('name',flat=True))
    if faltantes:fail('Faltan fotos referenciadas ('+str(len(faltantes))+').')
    print('  productos con foto: '+str(len(fotos))+'; faltantes: 0')
    ins=WebInstallation.objects.count()
    print('  identidad web Neon: '+('aun no creada' if not ins else 'creada'))
    print('\nNEON VERIFICADO: catalogo, imagenes y administrador listos.')
    print('Solo lectura. No se modificaron bases, archivos ni Render.')
    print('IMPORTANTE: los vinculos antiguos de Desktop NO fueron migrados.')

if __name__=='__main__':
    try:main()
    except SystemExit:raise
    except Exception as exc:
        print('ERROR DE VERIFICACION:',type(exc).__name__)
        print('No publiques hasta resolverlo. No se muestra la cadena privada de Neon.')
        sys.exit(2)
