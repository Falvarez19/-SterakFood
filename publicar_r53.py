"""R5.3A: publica solo el endurecimiento de permisos de equipo y mesa."""
from __future__ import annotations
import os,sys,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
FILES=('SisPedidos/settings.py','desktop6e/cobros_6f12f.py','desktop6e/tests_guardas_r53.py')
REPO='falvarez19/-sterakfood'

def root():
    for p in (HERE,*HERE.parents):
        if (p/'manage.py').exists() and (p/'.git').exists():return p
    raise RuntimeError('No se encontró proyecto Git con manage.py.')
def run(p,*args):
    c=subprocess.run(['git','-C',str(p),*args],capture_output=True,text=True,encoding='utf-8',errors='replace')
    if c.returncode:raise RuntimeError('git '+args[0]+': '+(c.stderr or c.stdout)[-800:])
    return c.stdout.strip()
def main():
    p=root()
    print('=== PUBLICAR SOLO R5.3A · SIN ACTIVAR COBROS ===',flush=True)
    remote=run(p,'remote','get-url','origin').lower().replace('\\','/')
    if not remote.rstrip('/').removesuffix('.git').endswith(REPO):
        raise RuntimeError('Origin no es el repositorio esperado.')
    if run(p,'branch','--show-current')!='main':raise RuntimeError('No estás en rama main.')
    if run(p,'diff','--cached','--name-only'):raise RuntimeError('Existen archivos staged; revisar antes.')
    for rel in FILES:
        f=p/rel
        if not f.is_file() or 'SF_6F12F_R53_GUARDAS' not in f.read_text(encoding='utf-8'):
            raise RuntimeError('Falta R5.3 en '+rel)
    print('>>> git fetch origin main (solo consulta)',flush=True)
    run(p,'fetch','origin','main')
    if run(p,'rev-parse','HEAD')!=run(p,'rev-parse','refs/remotes/origin/main'):
        raise RuntimeError('Tu main local difiere de GitHub; NO hacer pull automático.')
    print('Archivos permitidos:',', '.join(FILES),flush=True)
    print('Cambios R5.3:\n'+run(p,'status','--short','--',*FILES),flush=True)
    if not run(p,'status','--short','--',*FILES):
        print('[INFO] No hay cambios locales; quizás ya se publicaron.',flush=True)
        return
    answer=input('Escribí PUBLICAR_R53 para enviar SOLO estos archivos a GitHub: ').strip()
    if answer!='PUBLICAR_R53':print('Cancelado, sin cambios.');return
    run(p,'add','--',*FILES)
    staged=set(filter(None,run(p,'diff','--cached','--name-only').splitlines()))
    if not staged or not staged.issubset(set(FILES)):
        raise RuntimeError('Staged inesperado. No se creó commit.')
    print(run(p,'diff','--cached','--stat'),flush=True)
    run(p,'commit','-m','6F12F R5.3A: restringir cobros piloto por equipo y mesa')
    run(p,'push','origin','main')
    print('6F12F_R53_CODIGO_PUBLICADO_GITHUB',flush=True)
    print('Verificá deploy Live en Render, luego ejecutar CMD 39. NO activar flags.',flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('[BLOQUEADO]',type(e).__name__,str(e),file=sys.stderr,flush=True)
        sys.exit(1)
