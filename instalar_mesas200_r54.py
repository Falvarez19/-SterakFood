"""R5.4: permitir 1..200 mesas en todos los caminos del POS y su sincronizacion.

Instalador reversible de archivos fuente; NO toca bases operativas ni red.
Las comprobaciones Django usan bases de prueba aisladas.
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NEW_TEST = 'desktop6e/tests_mesas200_r54.py'

# Parejas (texto exacto original, texto destino, ocurrencias esperadas).
# Fallar cerrado si una version diferente del proyecto no contiene el ancla.
CHANGES = {
 'pedidos/configuracion_operativa.py': [
  ('rango 1..100 del motor original', 'rango 1..200 del motor actual', 1),
  ('numero > 100', 'numero > 200', 1),
  ('Elegí entre 1 y 100 mesas.', 'Elegí entre 1 y 200 mesas.', 1),
 ],
 'pedidos/templates/pedidos/configuracion_operativa.html': [
  ('Mesas</h2><span>1—100</span>', 'Mesas</h2><span>1—200</span>', 1),
  ('type="number" min="1" max="100" step="1"', 'type="number" min="1" max="200" step="1"', 1),
  ("{% static 'script/configuracion_operativa_4a.js' %}?v=4a-1", "{% static 'script/configuracion_operativa_4a.js' %}?v=r54-mesas200", 1),
 ],
 'pedidos/static/script/configuracion_operativa_4a.js': [
  ('numero > 100', 'numero > 200', 1),
  ('Elegí entre 1 y 100 mesas.', 'Elegí entre 1 y 200 mesas.', 1),
 ],
 'pedidos/views.py': [
  ("max(1, min(100, int(getattr(obtener_configuracion(), 'numero_mesas_visibles', 100))))", "max(1, min(200, int(getattr(obtener_configuracion(), 'numero_mesas_visibles', 100))))", 1),
  ('not mesa.isdigit() or not 1 <= int(mesa) <= 100:', 'not mesa.isdigit() or not 1 <= int(mesa) <= 200:', 1),
  ('not mesa.isdigit() or not (1 <= int(mesa) <= 100):', 'not mesa.isdigit() or not (1 <= int(mesa) <= 200):', 2),
  ('not str(m).isdigit() or not 1<=int(m)<=100 or', 'not str(m).isdigit() or not 1<=int(m)<=200 or', 1),
  ('len(cuentas)>110', 'len(cuentas)>200', 1),
 ],
 'pedidos/templates/pedidos/salon.html': [
  ('                        max="100"', '                        max="200"', 1),
 ],
 'pedidos/static/script/script.js': [
  ('numeroInt > 100', 'numeroInt > 200', 1),
  ('una mesa del 1 al 100.', 'una mesa del 1 al 200.', 1),
  ('redibujar las 100 mesas', 'redibujar las 200 mesas', 1),
 ],
 'pedidos/templates/pedidos/base.html': [
  ("{% static 'script/script.js' %}?v=sterak-6f12f-online-r52", "{% static 'script/script.js' %}?v=sterak-r54-mesas200", 1),
 ],
 'desktop6e/bidirectional_client_6f12e.py': [
  ('len(datos) > 110', 'len(datos) > 200', 1),
  ('not 1 <= int(num) <= 100', 'not 1 <= int(num) <= 200', 1),
 ],
 'desktop6e/web_shared_salon_6f12d.py': [
  ('MAX_MESAS = 100', 'MAX_MESAS = 200', 1),
  ('not 1 <= int(mesa) <= 100', 'not 1 <= int(mesa) <= 200', 1),
 ],
 'desktop6e/mesas_sender_6f12.py': [
  ('len(datos) > 110', 'len(datos) > 200', 1),
  ('not 1 <= int(num) <= 100', 'not 1 <= int(num) <= 200', 1),
 ],
 'desktop6e/mesas_6f12.py': [
  ('MAX_MESAS = 100', 'MAX_MESAS = 200', 1),
  ('int(key) > 100', 'int(key) > 200', 1),
 ],
 'desktop6e/preflight_cobro_6f12f.py': [
  ('not 1 <= int(numero) <= 100', 'not 1 <= int(numero) <= 200', 1),
  ('una mesa entre 1 y 100', 'una mesa entre 1 y 200', 1),
 ],
 'desktop6e/cobros_6f12f.py': [
  ('not 1 <= int(mesa) <= 100', 'not 1 <= int(mesa) <= 200', 2),
 ],
 'desktop6e/cobros_online_r52.py': [
  ('not 1 <= int(mesa) <= 100', 'not 1 <= int(mesa) <= 200', 1),
 ],
 'desktop6e/tests_6f12f_r3.py': [
  ("self.assertEqual(_mesa('100'), '100')", "self.assertEqual(_mesa('200'), '200')", 1),
  ("'101', '07'", "'201', '07'", 1),
 ],
 'desktop6e/tests_guardas_r53.py': [
  ("(str(self.dev),'101')", "(str(self.dev),'201')", 1),
 ],
}

SUITES = [
 'desktop6e.tests_6f12f_r2',
 'desktop6e.tests_6f12f_r3',
 'desktop6e.tests_historial_6f12f',
 'desktop6e.tests_historial_ticket_r42',
 'desktop6e.tests_cobros_online_r52',
 'desktop6e.tests_guardas_r53',
 'desktop6e.tests_mesas200_r54',
]


def base_dir():
    for root in (HERE, *HERE.parents):
        if (root/'manage.py').is_file() and (root/'SisPedidos'/'settings_desktop.py').is_file():
            return root
    raise RuntimeError('Extraé la carpeta R5.4 dentro del proyecto, al lado de manage.py.')


def apply_patch(path, old):
    data = old
    for before, after, count in CHANGES[path]:
        found = data.count(before)
        if found != count:
            raise RuntimeError(f'{path}: ancla incompatible ({found}, esperado {count}): {before[:70]!r}')
        if after in data and before == after:
            raise RuntimeError('Reemplazo ambiguo')
        data = data.replace(before, after, count)
    return data


def python_cmd(root):
    for rel in ('.venv/Scripts/python.exe', 'venv/Scripts/python.exe'):
        candidate = root / rel
        if candidate.is_file(): return str(candidate)
    return sys.executable


def check_django(root):
    python = python_cmd(root)
    env = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'SisPedidos.settings_desktop'}
    for cmd in [
        ['check', '--settings=SisPedidos.settings_desktop'],
        ['test', *SUITES, '--settings=SisPedidos.settings_desktop', '--noinput'],
        ['collectstatic', '--noinput', '--settings=SisPedidos.settings_desktop'],
    ]:
        print('>>> python manage.py ' + ' '.join(cmd), flush=True)
        subprocess.run([python, str(root/'manage.py'), *cmd], cwd=root, env=env, check=True)


def main():
    root = base_dir()
    print('=== STERAKFOOD R5.4 · 1 A 200 MESAS · INSTALADOR SEGURO ===',flush=True)
    print('Proyecto:', root, flush=True)
    print('No modifica bases operativas, no configura Render ni activa cobros.',flush=True)
    before = {}
    status=[]
    for rel in CHANGES:
        path = root/rel
        if not path.is_file():
            raise RuntimeError('Falta archivo requerido: ' + rel)
        raw = path.read_text(encoding='utf-8')
        before[rel]=raw
        old=all(raw.count(a)==n for a,b,n in CHANGES[rel])
        new=all(raw.count(a)==0 and raw.count(b)>=n for a,b,n in CHANGES[rel])
        if old and not new: status.append('original')
        elif new and not old: status.append('instalado')
        else: raise RuntimeError('Archivo editado/mezclado; sin cambios: ' + rel)
    newpath=root/NEW_TEST
    if all(s=='instalado' for s in status):
        if not newpath.is_file(): raise RuntimeError('Falta archivo de pruebas R5.4.')
        print('[OK] R5.4 ya instalada; repitiendo todas las pruebas.',flush=True)
        check_django(root)
        print('STERAK_R54_MESAS200_INSTALADO_TESTS_OK',flush=True)
        return
    if not all(s=='original' for s in status) or newpath.exists():
        raise RuntimeError('Parche R5.4 parcial o prueba existente; no se sobrescribe nada.')
    # Preparar todos los archivos ANTES de tocar el proyecto.
    patched={rel:apply_patch(rel,src) for rel,src in before.items()}
    source_test=(HERE/'tests_mesas200_r54.py').read_text(encoding='utf-8')
    for rel,src in patched.items():
        if rel.endswith('.py'): compile(src,rel,'exec')
    compile(source_test, NEW_TEST, 'exec')
    backup = root/'respaldos_6f12f'/('r54_mesas200_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True, exist_ok=False)
    for rel in CHANGES:
        target = backup/rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root/rel,target)
    print('[OK] Respaldo de código:',backup,flush=True)
    touched=[]
    try:
        for rel,src in patched.items():
            path=root/rel
            tmp=path.with_name(path.name+'.r54tmp')
            tmp.write_text(src, encoding='utf-8', newline='\n')
            os.replace(tmp,path)
            touched.append(rel)
        newpath.write_text(source_test,encoding='utf-8',newline='\n')
        check_django(root)
    except Exception:
        for rel in touched:
            shutil.copy2(backup/rel,root/rel)
        if newpath.exists():newpath.unlink()
        print('[REVERTIDO] Archivos fuente anteriores restaurados. No se tocaron ventas ni bases operativas.',file=sys.stderr,flush=True)
        raise
    print('[OK] Configuración de mesas 1..200 disponible, valor previo conservado.',flush=True)
    print('STERAK_R54_MESAS200_INSTALADO_TESTS_OK',flush=True)
    print('NO PUBLICAR EN RENDER NI ACTIVAR COBROS HASTA REVISAR ESTE REGISTRO.',flush=True)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('[BLOQUEADO] R5.4:',type(exc).__name__,str(exc),file=sys.stderr,flush=True)
        sys.exit(1)
