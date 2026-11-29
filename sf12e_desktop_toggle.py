"""Activar o desactivar el piloto solo con Desktop cerrado."""
import json, shutil, socket, subprocess, sys, datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def main():
    opcion=(sys.argv[1] if len(sys.argv)>1 else '').strip()
    if opcion not in ('on','off'):
        raise RuntimeError('Usá on u off')
    with socket.socket() as so:
        so.settimeout(.35)
        if so.connect_ex(('127.0.0.1',8765))==0:
            raise RuntimeError('Cerrá primero SterakFood Desktop (puerto 8765 activo)')
    import os
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
    from SisPedidos.settings_desktop import DATA_DIR
    folder=Path(DATA_DIR)
    cfg=folder/'config.json'
    data=json.loads(cfg.read_text(encoding='utf-8')) if cfg.is_file() else {}
    db=folder/'desktop.sqlite3'
    backups=folder/'respaldos_6f12e'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backups.mkdir(parents=True, exist_ok=True)
    if cfg.is_file():shutil.copy2(cfg, backups/'config.json')
    if db.is_file():
        shutil.copy2(db, backups/'desktop.sqlite3')
        for ext in ('-wal','-shm'):
            if (folder/('desktop.sqlite3'+ext)).exists():
                shutil.copy2(folder/('desktop.sqlite3'+ext),backups/('desktop.sqlite3'+ext))
    if opcion=='on':
        res=subprocess.run([sys.executable,str(ROOT/'manage.py'),'migrate',
                            'desktop6e','--noinput','--settings=SisPedidos.settings_desktop'], cwd=str(ROOT),check=False)
        if res.returncode:raise RuntimeError('Migración local falló; piloto no activado')
        data['mesas_bidireccionales_piloto']=True
    else:
        data['mesas_bidireccionales_piloto']=False
    cfg.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('PILOTO '+('ACTIVADO' if opcion=='on' else 'DESACTIVADO'))
    print('Respaldo previo guardado en:',backups)
    print('Reiniciá Desktop usando el lanzador habitual.')

if __name__=='__main__':
    try:main()
    except Exception as e: print('ERROR:',type(e).__name__,str(e)[:220]);sys.exit(1)
