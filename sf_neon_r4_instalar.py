#!/usr/bin/env python3
"""Instalación no destructiva: nunca toca DB, solo agrega soporte de fotos Neon."""
from pathlib import Path
import shutil
import sys

INI = '# SF_NEON_MEDIA_R4_START'
FIN = '# SF_NEON_MEDIA_R4_END'
ROOT = Path(__file__).resolve().parent

SETTINGS_BLOCK = """
# SF_NEON_MEDIA_R4_START
# Solo web Django + PostgreSQL. En Desktop settings_desktop se mantiene el
# almacenamiento original por archivos y SQLite local.
if (os.environ.get('DJANGO_SETTINGS_MODULE', 'SisPedidos.settings') == 'SisPedidos.settings'
        and os.environ.get('DATABASE_URL', '').startswith(('postgresql://', 'postgres://'))):
    if 'sf_neon_media.apps.SfNeonMediaConfig' not in INSTALLED_APPS:
        INSTALLED_APPS.append('sf_neon_media.apps.SfNeonMediaConfig')
    STORAGES = {
        'default': {'BACKEND': 'sf_neon_media.storage.NeonCatalogStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
# SF_NEON_MEDIA_R4_END
"""

URLS_BLOCK = """
# SF_NEON_MEDIA_R4_START
# Prioridad sobre la ruta /media/ por archivos: en web Neon las fotos del
# catálogo salen de PostgreSQL. Desktop conserva su sistema original.
if 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS:
    from sf_neon_media.views import serve_catalogo as _sf_neon_media
    urlpatterns.insert(0, re_path(r'^media/(?P<path>.*)$', _sf_neon_media, name='sf_neon_media'))
# SF_NEON_MEDIA_R4_END
"""


def modificar(path, bloque, esperados):
    texto = path.read_text(encoding='utf-8-sig')
    if INI in texto:
        if FIN not in texto:
            raise ValueError(f'Bloque R4 incompleto en {path}. No se modifica nada.')
        print('YA INSTALADO:', path.relative_to(ROOT)); return
    for palabra in esperados:
        if palabra not in texto:
            raise ValueError(f'Archivo distinto al esperado: {path.name}. Falta {palabra}. No se modifica.')
    bak = path.with_name(path.name + '.ANTES_NEON_R4.bak')
    if bak.exists() and bak.read_bytes() != path.read_bytes():
        raise ValueError('Ya existe copia anterior diferente: ' + str(bak))
    if not bak.exists():
        shutil.copy2(path, bak)
    path.write_text(texto.rstrip() + '\n\n' + bloque.strip() + '\n', encoding='utf-8')
    print('OK:', path.relative_to(ROOT), '(copia de seguridad:', bak.name + ')')


def main():
    if not (ROOT / 'manage.py').exists():
        raise ValueError('Poné el contenido del ZIP en la carpeta de SterakFood que tiene manage.py')
    for f in ('sf_neon_media/models.py', 'sf_neon_media/storage.py',
              'sf_neon_media/views.py', 'sf_neon_media/migrations/0001_initial.py'):
        if not (ROOT / f).exists():
            raise ValueError('Faltan archivos del ZIP: ' + f)
    # Primero validar archivos fuente y bloquear si uno ya trae un parche incompleto.
    s = (ROOT / 'SisPedidos/settings.py').read_text(encoding='utf-8-sig')
    u = (ROOT / 'SisPedidos/urls.py').read_text(encoding='utf-8-sig')
    if ('# SF_NEON_MEDIA_R4_START' in s and '# SF_NEON_MEDIA_R4_END' not in s) or ('# SF_NEON_MEDIA_R4_START' in u and '# SF_NEON_MEDIA_R4_END' not in u):
        raise ValueError('Se detectó un parche incompleto: no se modificó.')
    if 'DATABASES' not in s or 'import os' not in s or 'INSTALLED_APPS' not in s or 're_path' not in u or 'urlpatterns' not in u:
        raise ValueError('Los archivos settings/urls no tienen la estructura esperada.')
    modificar(ROOT / 'SisPedidos/settings.py', SETTINGS_BLOCK,
        ['DATABASES', 'INSTALLED_APPS', 'import os'])
    modificar(ROOT / 'SisPedidos/urls.py', URLS_BLOCK,
        ['re_path', 'urlpatterns', 'settings'])
    print('\nINSTALACIÓN R4 CORRECTA. Todavía no se tocó Neon, Render ni Desktop.')
    print('Ahora ejecutá 04_SUBIR_FOTOS_NEON_R4.cmd')

if __name__ == '__main__':
    try:main()
    except Exception as e:
        print('ERROR DE INSTALACIÓN (no ejecutes la importación):', str(e))
        sys.exit(1)
