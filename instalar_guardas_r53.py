"""R5.3A: guardas de activación de cobro central. Instalación reversible.

No conecta a Render, no altera SQLite operativa, no publica ni activa pagos.
"""
from __future__ import annotations
import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
MARK='SF_6F12F_R53_GUARDAS'
MODIFIED=('SisPedidos/settings.py', 'desktop6e/cobros_6f12f.py')
NEW='desktop6e/tests_guardas_r53.py'

EXTRA_SERVER="""\n\n# SF_6F12F_R53_GUARDAS: restricciones obligatorias del piloto central.\n# Sin UUID de equipo y numero de mesa expresamente configurados, no hay POST.\nSTERAK_6F12F_R53_PILOTO_EQUIPO = os.environ.get('STERAK_6F12F_R53_PILOTO_EQUIPO', '').strip().lower()\nSTERAK_6F12F_R53_PILOTO_MESA = os.environ.get('STERAK_6F12F_R53_PILOTO_MESA', '').strip()\n"""

EXTRA_COBROS="""# SF_6F12F_R53_GUARDAS: permite cobros SOLO para un equipo y mesa piloto.\ndef _piloto_r53():\n    equipo = str(getattr(settings, 'STERAK_6F12F_R53_PILOTO_EQUIPO', '') or '').strip().lower()\n    mesa = str(getattr(settings, 'STERAK_6F12F_R53_PILOTO_MESA', '') or '').strip()\n    try:\n        if str(UUID(equipo)) != equipo:\n            return None\n    except (TypeError, AttributeError, ValueError):\n        return None\n    if (not mesa.isascii() or not mesa.isdecimal() or\n            str(int(mesa)) != mesa or not 1 <= int(mesa) <= 100):\n        return None\n    return equipo, mesa\n\n\ndef _disponible_r53(equipo, mesa=None):\n    piloto = _piloto_r53()\n    return bool(_disponible() and piloto and str(equipo) == piloto[0] and\n                (mesa is None or str(mesa) == piloto[1]))\n\n\n"""

OLD_GET="""    if request.method == 'GET':\n        # Diagnóstico sin cobros; permite validar despliegue antes de activar.\n        return _respuesta({'status': 'ok', 'schema': SCHEMA,\n                          'installation_id': str(instalacion),\n                          'device_id': str(equipo),\n                          'postgresql': connection.vendor == 'postgresql',\n                          'cobros_habilitados': _disponible(),\n                          'modo': 'HABILITADO' if _disponible() else 'R2 - BLOQUEADO POR DEFECTO'})\n\n    if not _disponible():\n        return _respuesta({'status': 'error', 'mensaje':\n                          'Cobros 6F.12F R2 DESHABILITADOS. Sin ventas ni cambios.'}, 409)\n    if request.content_type != 'application/json' or len(request.body) > MAX_BODY:\n        return _respuesta({'status': 'error', 'mensaje': 'Tipo o tamaño de solicitud inválido.'}, 400)\n    try:\n        data = json.loads(request.body.decode('utf-8'))\n        resultado = _cobrar(data, instalacion, equipo)\n"""
NEW_GET="""    # SF_6F12F_R53_GUARDAS: un solo equipo y una sola mesa autorizados.\n    habilitado = _disponible_r53(equipo)\n    if request.method == 'GET':\n        # Diagnóstico sin cobros; indica disponibilidad efectiva PARA este equipo.\n        return _respuesta({'status': 'ok', 'schema': SCHEMA,\n                          'installation_id': str(instalacion),\n                          'device_id': str(equipo),\n                          'postgresql': connection.vendor == 'postgresql',\n                          'r53_guardas': 'equipo_y_mesa',\n                          'cobros_habilitados': bool(habilitado),\n                          'modo': 'R5.3 PILOTO AUTORIZADO' if habilitado else 'BLOQUEADO R5.3'})\n\n    if not habilitado:\n        return _respuesta({'status': 'error', 'mensaje':\n                          'Cobros R5.3 deshabilitados o equipo fuera del piloto.'}, 409)\n    if request.content_type != 'application/json' or len(request.body) > MAX_BODY:\n        return _respuesta({'status': 'error', 'mensaje': 'Tipo o tamaño de solicitud inválido.'}, 400)\n    try:\n        data = json.loads(request.body.decode('utf-8'))\n        if not _disponible_r53(equipo, data.get('mesa') if isinstance(data, dict) else ''):\n            return _respuesta({'status': 'error', 'mensaje':\n                              'Solo se autoriza la mesa piloto R5.3; no se realizó cobro.'}, 409)\n        resultado = _cobrar(data, instalacion, equipo)\n"""

def one(s,old,new,path):
    count=s.count(old)
    if count!=1:raise RuntimeError(f'{path}: se esperaba exactamente una ancla; encontrada {count}. NO se alteró nada.')
    return s.replace(old,new,1)

def root_dir():
    for p in (HERE,*HERE.parents):
        if (p/'manage.py').is_file() and (p/'desktop6e'/'cobros_6f12f.py').is_file():return p
    raise RuntimeError('Extraé el parche dentro del proyecto F:\\Python cositas\\-SterakFood, al nivel de manage.py.')

def patch(rel,s):
    if rel=='SisPedidos/settings.py':
        return one(s,"STERAK_6F12F_COBROS_SERVIDOR = os.environ.get('STERAK_6F12F_COBROS_SERVIDOR', '0').strip() == '1'", "STERAK_6F12F_COBROS_SERVIDOR = os.environ.get('STERAK_6F12F_COBROS_SERVIDOR', '0').strip() == '1'"+EXTRA_SERVER,rel)
    if rel=='desktop6e/cobros_6f12f.py':
        s=one(s,'def _uuid(valor):\n',EXTRA_COBROS+'def _uuid(valor):\n',rel)
        return one(s,OLD_GET,NEW_GET,rel)
    raise RuntimeError('Archivo no permitido: '+rel)

def find_python(base):
    for name in ('.venv/Scripts/python.exe','venv/Scripts/python.exe'):
        f=base/name
        if f.is_file():return str(f)
    return sys.executable

def run_checks(base):
    py=find_python(base)
    for args in (
       ['check','--settings=SisPedidos.settings_desktop'],
       ['test','desktop6e.tests_6f12f_r2','desktop6e.tests_6f12f_r3',
        'desktop6e.tests_historial_6f12f','desktop6e.tests_historial_ticket_r42',
        'desktop6e.tests_cobros_online_r52','desktop6e.tests_guardas_r53',
        '--settings=SisPedidos.settings_desktop','--noinput']):
        print('>>> python manage.py '+' '.join(args),flush=True)
        subprocess.run([py,str(base/'manage.py'),*args],cwd=base,check=True,
                       env={**os.environ,'DJANGO_SETTINGS_MODULE':'SisPedidos.settings_desktop'})

def main():
    base=root_dir()
    print('=== STERAKFOOD 6F12F R5.3A · GUARDAS DEL PILOTO ===',flush=True)
    print('Proyecto:',base,flush=True)
    print('Solo codigo y pruebas aisladas. Ninguna venta ni activacion.',flush=True)
    original={rel:(base/rel).read_text(encoding='utf-8') for rel in MODIFIED}
    newfile=base/NEW
    marked=[MARK in original[rel] for rel in MODIFIED]
    if any(marked):
        if not all(marked) or not newfile.exists():
            raise RuntimeError('R5.3 instalado parcialmente. No se modificó nada; revisar archivos.')
        print('[OK] Guardas R5.3 ya instaladas; repitiendo tests.',flush=True)
        run_checks(base)
        print('6F12F_R53_GUARDAS_INSTALADAS_SIN_ACTIVAR',flush=True)
        return
    if newfile.exists():raise RuntimeError('Ya existe test R5.3 sin marca; evitar sobrescribir.')
    if ('SF_6F12F_R2_COBROS_FLAGS' not in original['SisPedidos/settings.py'] or
            'SterakFood 6F.12F R2' not in original['desktop6e/cobros_6f12f.py']):
        raise RuntimeError('Base R2 incompatible. Detener.')
    updates={rel:patch(rel,src) for rel,src in original.items()}
    new_test=(HERE/'tests_guardas_r53.py').read_text(encoding='utf-8')
    backup=base/'respaldos_6f12f'/('r53_guardas_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True,exist_ok=False)
    for rel in MODIFIED:
        dest=backup/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(base/rel,dest)
    touched=[]
    try:
        for rel,content in updates.items():
            dest=base/rel
            tmp=dest.with_name(dest.name+'.r53tmp')
            tmp.write_text(content,encoding='utf-8',newline='\n')
            os.replace(tmp,dest)
            touched.append(rel)
        newfile.write_text(new_test,encoding='utf-8',newline='\n')
        run_checks(base)
    except Exception:
        for rel in touched:shutil.copy2(backup/rel,base/rel)
        if newfile.exists():newfile.unlink()
        print('[REVERTIDO] Código R5.3 restaurado. No se tocó SQLite/Neon.',file=sys.stderr,flush=True)
        raise
    print('Respaldo:',backup,flush=True)
    print('Guardas equipo+mesa listas; todos los flags permanecen apagados.',flush=True)
    print('6F12F_R53_GUARDAS_INSTALADAS_SIN_ACTIVAR',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('[BLOQUEADO] R5.3:',type(exc).__name__,str(exc),file=sys.stderr,flush=True)
        sys.exit(1)
