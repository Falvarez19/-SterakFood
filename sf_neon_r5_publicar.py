#!/usr/bin/env python3
"""Publica solo cambios R4 verificados; nunca envia claves, backups o bases de datos."""
from pathlib import Path
import subprocess, sys

ROOT=Path(__file__).resolve().parent
MARK_A='# SF_NEON_MEDIA_R4_START'
MARK_B='# SF_NEON_MEDIA_R4_END'
PATCHED=['SisPedidos/settings.py','SisPedidos/urls.py']
MEDIA=['sf_neon_media/__init__.py','sf_neon_media/apps.py','sf_neon_media/models.py',
       'sf_neon_media/storage.py','sf_neon_media/views.py',
       'sf_neon_media/migrations/__init__.py','sf_neon_media/migrations/0001_initial.py']
ALLOWED=PATCHED+MEDIA

def stop(msg):
    print('PUBLICACION CANCELADA:',msg)
    sys.exit(1)

def git(*args,check=True):
    r=subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace')
    if check and r.returncode:
        stop('Git fallo ejecutando '+str(args[0])+': '+(r.stderr.strip() or r.stdout.strip())[:400])
    return r

def validar_parche(rel):
    path=ROOT/rel
    if not path.is_file():stop('Falta: '+rel)
    s=path.read_text(encoding='utf-8-sig')
    if s.count(MARK_A)!=1 or s.count(MARK_B)!=1 or s.index(MARK_A)>s.index(MARK_B):
        stop('El parche R4 no esta completo en: '+rel)
    ini=s.index(MARK_A);fin=s.index(MARK_B)+len(MARK_B)
    if s[fin:].strip():stop('Hay codigo despues del parche R4 en: '+rel)
    base=s[:ini].rstrip()
    anterior=git('show','HEAD:'+rel,check=False)
    if anterior.returncode:stop('No existe archivo en Git HEAD: '+rel)
    if base!=anterior.stdout.rstrip():
        stop(rel+' tiene otros cambios locales ademas de R4; no los voy a publicar sin revision.')

def main():
    if not (ROOT/'manage.py').is_file():stop('Extrae el paquete junto a manage.py.')
    if not (ROOT/'NEON_FOTOS_OK.txt').is_file():stop('No hay NEON_FOTOS_OK.txt.')
    if not (ROOT/'NEON_IMPORTACION_OK.txt').is_file():
        stop('No hay NEON_IMPORTACION_OK.txt. No se publica sin respaldo verificado.')
    if not (ROOT/'.git').exists():stop('No se encontro repositorio Git en la carpeta.')
    if git('--version').returncode:stop('Git no esta instalado.')
    remote=git('remote','get-url','origin').stdout.strip()
    if 'Falvarez19/-SterakFood' not in remote.replace('\\','/'):
        stop('El remoto Git no es Falvarez19/-SterakFood. URL '+remote[:120])
    branch=git('branch','--show-current').stdout.strip()
    if branch!='main':stop('Para evitar publicar en una rama incorrecta, cambiate a main (actual: '+branch+').')
    for rel in PATCHED:validar_parche(rel)
    for rel in MEDIA:
        path=ROOT/rel
        if not path.is_file():stop('Falta archivo R4: '+rel)
        if rel.endswith('.py'):
            try:compile(path.read_bytes(),str(path),'exec')
            except SyntaxError:stop('Hay un error de sintaxis: '+rel)
    # No mezclar con otro trabajo ya preparado para commit.
    staged=set(git('diff','--cached','--name-only').stdout.splitlines())
    if staged:stop('Hay archivos ya preparados en Git ('+str(len(staged))+'). Publicalos o desmarcalos por separado; R5 no los toca.')
    # No introducir un commit que incluya algo distinto del soporte R4.
    print('Archivos revisados: '+str(len(ALLOWED))+' (solo soporte de fotos R4).')
    print('Remoto: '+remote+' | Rama: main')
    print('Se excluyen: DATABASE_URL, claves, respaldos y SQLite.')
    confirm=input('Para PUBLICAR estos cambios a GitHub y posiblemente disparar Render, escribe PUBLICAR: ').strip()
    if confirm!='PUBLICAR':stop('No hubo confirmacion.')
    git('add','--',*ALLOWED)
    staged=set(git('diff','--cached','--name-only').stdout.splitlines())
    if not staged:
        print('El soporte de fotos R4 ya estaba publicado, sin cambios adicionales.')
    elif not staged.issubset(set(ALLOWED)):
        stop('Se detectaron archivos adicionales en el staging, sin commit.')
    else:
        print('Preparados: '+', '.join(sorted(staged)))
        git('commit','-m','SterakFood: persistencia de imagenes en Neon R4')
    git('push','origin','main')
    print('\nPUBLICACION EN GITHUB COMPLETADA.')
    print('SIGUIENTE: revisar el deploy de Render y luego configurar DATABASE_URL en Environment.')
    print('NO desvincules ni borres la SQLite de ninguna caja. Desktop debe reautorizarse de forma asistida.')

if __name__=='__main__':
    try:main()
    except FileNotFoundError:stop('No se encontro Git. Instalalo o revisa su PATH.')
    except SystemExit:raise
    except Exception as exc:
        stop(type(exc).__name__+': '+str(exc)[:250])
