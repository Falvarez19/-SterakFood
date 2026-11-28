#!/usr/bin/env python3
"""Importa fotos del respaldo verificado a Neon, sin credenciales en disco."""
import collections
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
from urllib.parse import urlsplit, parse_qs

EXPECTED = {'pedidos.categoria': 19, 'pedidos.producto': 84,
            'pedidos.puntoventa': 1, 'pedidos.configuracion': 1}
MAX_PHOTO = 15 * 1024 * 1024


def parar(msg):
    print('\nNO SE MODIFICÓ RENDER NI SQLITE DESKTOP. ' + msg)
    sys.exit(1)


def clipboard():
    if os.name != 'nt':
        parar('Esta herramienta CMD está destinada a Windows.')
    kw = dict(capture_output=True, text=True, timeout=12, encoding='utf-8', errors='replace')
    if hasattr(subprocess,'CREATE_NO_WINDOW'):kw['creationflags']=subprocess.CREATE_NO_WINDOW
    try:
        r = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive',
                            '-Command','Get-Clipboard -Raw'],**kw)
        if r.returncode == 0 and r.stdout.strip():return r.stdout.strip()
    except (OSError,subprocess.TimeoutExpired):pass
    try:
        import tkinter
        root = tkinter.Tk();root.withdraw()
        try:return root.clipboard_get().strip()
        finally:root.destroy()
    except Exception:parar('No pude leer el portapapeles. Copiá Connection string desde Neon.')


def select_backup():
    home=Path.home(); dirs=[Path.cwd(),home/'Downloads',home/'Descargas',home/'Desktop',home/'Escritorio']
    names=sorted({p.resolve() for d in dirs if d.exists() for p in d.glob('backup_buffet_completo*.tar.gz')}, key=lambda p:p.stat().st_mtime, reverse=True)
    if not names:
        path=Path(input('Ruta completa del respaldo .tar.gz: ').strip().strip('"'))
        if not path.exists():parar('No se encuentra el respaldo.')
        names=[path]
    if len(names)>1:
        print('Respaldos encontrados:')
        for i,p in enumerate(names,1):print('  '+str(i)+'. '+str(p))
        n=input('Número de respaldo (el mismo que importaste): ').strip()
        if not n.isdigit() or int(n)<1 or int(n)>len(names):parar('Selección inválida.')
        return names[int(n)-1]
    print('Respaldo:',names[0].name)
    return names[0]


def validate_tar(path):
    with tarfile.open(path,'r:gz') as t:
        j=t.getmember('backup.json')
        if j.size>15_000_000:parar('El backup.json es demasiado grande.')
        datos=json.loads(t.extractfile(j).read().decode('utf-8-sig'))
        tipos=collections.Counter(x.get('model') for x in datos)
        if tipos!=EXPECTED:parar('Respaldo con catálogo inesperado. No importaremos archivos.')
        media={}
        for m in t:
            if not m.isfile() or not m.name.startswith('media/'):continue
            name=m.name.removeprefix('media/')
            if (not name.startswith('productos_img/') or '..' in name.split('/') or
                    not name.lower().endswith(('.png','.jpeg','.jpg','.webp','.gif')) or
                    m.size<=0 or m.size>MAX_PHOTO):
                parar('Archivo multimedia no permitido en respaldo: '+name[:100])
            media[name]=m
        referenced={v['fields'].get('imagen') for v in datos if v['model']=='pedidos.producto' and v['fields'].get('imagen')}
        missing=referenced-set(media)
        if missing:parar('Faltan fotografías referenciadas por productos: '+str(len(missing)))
        print('Imágenes encontradas:',len(media),'| referenciadas por productos:',len(referenced))
        return len(media),len(referenced)


def neon():
    print('\nEn Neon > Connect > Connection pooling OFF > Copy de Connection string.')
    input('Cuando la conexión DIRECTA esté copiada, presioná Enter: ')
    raw=clipboard()
    p=urlsplit(raw)
    if p.scheme not in ('postgresql','postgres') or not p.hostname or not p.hostname.endswith('.neon.tech') or not p.username or not p.password or not p.path.strip('/'):
        parar('El portapapeles no tiene una URL PostgreSQL válida de Neon.')
    if '-pooler.' in p.hostname:parar('Desactivá Connection pooling y copiá la cadena directa.')
    if parse_qs(p.query).get('sslmode',[''])[0] not in ('require','verify-full','verify-ca'):
        parar('Falta sslmode=require en la conexión de Neon.')
    os.environ['DATABASE_URL']=raw
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings'
    os.environ.setdefault('SECRET_KEY',secrets.token_urlsafe(48))


def importar(path, esperadas):
    from django.core.management import call_command
    from django.db import connection, transaction
    from pedidos.models import Producto
    from sf_neon_media.models import StoredMedia
    if connection.vendor!='postgresql':parar('La DB activa no es PostgreSQL.')
    try:
        with connection.cursor() as c:c.execute('SELECT 1');c.fetchone()
    except Exception as e:parar('No se pudo conectar a Neon ('+type(e).__name__+').')
    if Producto.objects.count()!=84:
        parar('Neon no tiene los 84 productos importados. No se cargarán fotos.')
    print('Neon conectado. Creando solo la tabla de multimedia...')
    call_command('migrate', 'sf_neon_media', interactive=False,verbosity=1)
    nuevas=0; existentes=0
    with tarfile.open(path,'r:gz') as t:
        archivos=[m for m in t if m.isfile() and m.name.startswith('media/')]
        if len(archivos)!=esperadas:parar('El respaldo cambió durante el proceso.')
        with transaction.atomic():
            for member in archivos:
                name=member.name[6:]
                raw=t.extractfile(member).read(MAX_PHOTO+1)
                if len(raw)!=member.size or len(raw)>MAX_PHOTO:
                    parar('Tamaño incorrecto: '+name)
                digest=hashlib.sha256(raw).hexdigest()
                previo=StoredMedia.objects.filter(pk=name).values_list('sha256','size_bytes').first()
                if previo:
                    if previo!=(digest,len(raw)):parar('Ya existe foto diferente con el mismo nombre: '+name)
                    existentes+=1
                else:
                    mime=mimetypes.guess_type(name)[0] or 'application/octet-stream'
                    if mime not in ('image/png','image/jpeg','image/webp','image/gif'):
                        parar('Formato inválido: '+name)
                    StoredMedia.objects.create(name=name,payload=raw,content_type=mime,size_bytes=len(raw),sha256=digest)
                    nuevas+=1
    presentes=StoredMedia.objects.count()
    if presentes!=esperadas:parar('Inconsistencia: Neon tiene '+str(presentes)+' imágenes; se esperaban '+str(esperadas))
    result=Path('NEON_FOTOS_OK.txt')
    result.write_text('SterakFood Neon: '+str(presentes)+' imágenes almacenadas en PostgreSQL.\n' +
                      'Subidas nuevas: '+str(nuevas)+'; ya presentes: '+str(existentes)+'\n' +
                      'NO se ha configurado Render. No se ha migrado la identidad de Desktop.\n',encoding='utf-8')
    print('\nFOTOS NEON OK:',presentes,'| nuevas',nuevas,'| verificadas',existentes)
    print('Se creó NEON_FOTOS_OK.txt. Render sigue sin modificaciones.')


def main():
    if not Path('manage.py').exists():parar('Extraé el ZIP en la carpeta donde está manage.py.')
    if not Path('sf_neon_media/models.py').exists():parar('Falta instalar R4 antes de importar.')
    expected=select_backup(); n,_=validate_tar(expected)
    if n!=58:parar('Se esperaban 58 fotos en el respaldo. Revisá antes de continuar.')
    neon()
    import django
    django.setup()
    if 'sf_neon_media' not in str(django.conf.settings.INSTALLED_APPS):
        parar('No está instalado el parche Neon Media. Ejecutá 03_INSTALAR primero.')
    importar(expected,n)

if __name__=='__main__':
    try:main()
    except SystemExit:raise
    except Exception as exc:
        print('ERROR DE IMPORTACIÓN:',type(exc).__name__,str(exc)[:200])
        print('No modifiques Render. Podés reintentar: no se sobrescriben imágenes existentes.')
        raise SystemExit(2)
