"""Publicación controlada de R5.2: solo código listado, sin activar pagos.

No edita bases ni variables. Publicar requiere confirmación explícita en consola.
"""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = 'falvarez19/-sterakfood'
PATHS = (
    'pedidos/views.py',
    'pedidos/static/script/script.js',
    'pedidos/templates/pedidos/base.html',
    'pedidos/templates/pedidos/salon.html',
    'desktop6e/preflight_cobro_6f12f.py',
    'desktop6c/urls.py',
    'SisPedidos/settings_desktop.py',
    'desktop6e/cobros_online_r52.py',
    'desktop6e/estado_cobro_servidor_r52.py',
    'desktop6e/tests_cobros_online_r52.py',
)
REQUIRED_MARKS = {
    'pedidos/views.py': 'SF_6F12F_R52_ONLINE',
    'pedidos/static/script/script.js': 'SF_6F12F_R52_ONLINE',
    'pedidos/templates/pedidos/base.html': 'sterak-6f12f-online-r52',
    'pedidos/templates/pedidos/salon.html': 'SF_6F12F_R52_ONLINE',
    'desktop6e/preflight_cobro_6f12f.py': 'SF_6F12F_R52_ONLINE',
    'desktop6c/urls.py': 'SF_6F12F_R52_ONLINE',
    'SisPedidos/settings_desktop.py': 'SF_6F12F_R52_ONLINE',
    'desktop6e/cobros_online_r52.py': 'R5.2',
    'desktop6e/estado_cobro_servidor_r52.py': 'R5.2',
    'desktop6e/tests_cobros_online_r52.py': 'R5.2',
}

class Detenido(Exception):
    pass


def proyecto():
    for d in (HERE, *HERE.parents):
        if (d/'manage.py').is_file() and (d/'.git').exists():
            return d
    raise Detenido('No encuentro proyecto Git de SterakFood. Extraé la carpeta junto a manage.py.')


def git(root, *args, check=True):
    proc = subprocess.run(['git', '-C', str(root), *args], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding='utf-8', errors='replace')
    if check and proc.returncode:
        raise Detenido('Falló git ' + ' '.join(args[:3]) + ': ' + (proc.stderr.strip() or proc.stdout.strip())[-600:])
    return proc.stdout.strip()


def comprobar_archivos(root):
    for rel in PATHS:
        f = root / rel
        if not f.is_file():
            raise Detenido('Falta archivo de R5.2: ' + rel)
        if REQUIRED_MARKS[rel] not in f.read_text(encoding='utf-8'):
            raise Detenido('No parece estar instalado R5.2: ' + rel)
    print('[OK] Los 10 archivos de R5.2 estan presentes.', flush=True)


def comprobar_repo(root):
    origin = git(root, 'remote', 'get-url', 'origin').lower().replace('\\','/')
    if not origin.rstrip('/').removesuffix('.git').endswith(REPO):
        raise Detenido('El remoto origin NO es Falvarez19/-SterakFood. No publicar.')
    rama = git(root, 'branch', '--show-current')
    if rama != 'main':
        raise Detenido('Rama local ' + (rama or '(sin rama)') + ', esperabamos main.')
    if git(root, 'diff', '--cached', '--name-only'):
        raise Detenido('Hay cambios ya preparados en Git. Revisarlos antes; no mezclar commits.')
    print('>>> git fetch origin main (solo consulta, no cambia codigo local)', flush=True)
    git(root, 'fetch', 'origin', 'main')
    local = git(root,'rev-parse','HEAD')
    remoto = git(root,'rev-parse','refs/remotes/origin/main')
    if local != remoto:
        raise Detenido('main local y origin/main no coinciden. No hacer pull/merge automatico. Enviame git status -sb.')
    print('[OK] main local coincide con GitHub origin/main.', flush=True)


def revisar(root):
    comprobar_archivos(root)
    comprobar_repo(root)
    print('\n=== ESTADO DE LOS 10 ARCHIVOS R5.2 ===', flush=True)
    estado = git(root, 'status', '--short', '--', *PATHS)
    print(estado or '(sin cambios; tal vez ya publicados)', flush=True)
    print('\n=== RESUMEN DE MODIFICACIONES EXISTENTES ===', flush=True)
    print(git(root, 'diff', '--stat', '--', *PATHS) or '(sin diferencias en archivos rastreados)', flush=True)
    otros = git(root, 'status', '--short')
    print('\n=== ESTADO GENERAL (no se publicara nada fuera de la lista R5.2) ===', flush=True)
    print(otros[:7000] or '(limpio)', flush=True)
    if not estado:
        raise Detenido('R5.2 no tiene cambios locales pendientes; no se creara un commit vacio.')
    print('\nREVISION R5.2 APTA. No se hizo commit ni push ni modificacion.', flush=True)


def publicar(root):
    revisar(root)
    print('\nSe publicaran SOLO estos diez archivos:', flush=True)
    for x in PATHS:
        print('  '+x)
    print('\nNo se activaran cobros, no se cambiara config.json ni Render.', flush=True)
    confirmacion = input('Escribi PUBLICAR para continuar (cualquier otra cosa cancela): ').strip()
    if confirmacion != 'PUBLICAR':
        print('[CANCELADO] No se hizo commit ni push.', flush=True)
        return
    git(root,'add','--',*PATHS)
    archivos = set(filter(None,git(root,'diff','--cached','--name-only').splitlines()))
    if not archivos or not archivos.issubset(set(PATHS)):
        raise Detenido('El area staged contiene cambios fuera de R5.2. No se hizo commit. Revisar git status.')
    print('>>> git diff --cached --stat', flush=True)
    print(git(root,'diff','--cached','--stat'), flush=True)
    print('>>> git commit R5.2 solo codigo', flush=True)
    git(root,'commit','-m','6F12F R5.2: puente cobros online protegido sin activar')
    print('>>> git push origin main (sin force)', flush=True)
    git(root,'push','origin','main')
    print('\n6F12F_R52_CODIGO_PUBLICADO_GITHUB', flush=True)
    print('Confirmar deploy Live en Render ANTES del CMD 35. Cobros siguen BLOQUEADOS.', flush=True)


def main():
    modo = sys.argv[1] if len(sys.argv)>1 else ''
    if modo not in ('revisar','publicar'):
        raise Detenido('Uso: publicacion_r52.py revisar|publicar')
    root=proyecto()
    print('=== STERAKFOOD 6F12F R5.2: ' + modo.upper() + ' ===', flush=True)
    print('Proyecto:', root, flush=True)
    if modo=='revisar':
        revisar(root)
    else:
        publicar(root)

if __name__=='__main__':
    try:
        main()
    except (Detenido, OSError, UnicodeError) as exc:
        print('[BLOQUEADO] '+str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
