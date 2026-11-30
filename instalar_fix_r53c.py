"""Instalador R5.3C: parcha una validacion concreta y ejecuta pruebas aisladas.

NO realiza POST, no conecta con Render, no migra SQLite/Neon, no altera
config.json y no activa cobros. Trabaja solamente en el codigo fuente.
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DEST = Path('desktop6e/cobros_6f12f.py')
NEW_TEST = Path('desktop6e/tests_fallback_r53c.py')
MARKER = '# SF_R53C_VALIDAR_CODIGO_FALLBACK_NEON'
OLD = '''        # Validar que los ID son del catálogo WEB (no los ID SQLite Desktop).
        productos = Producto.objects.in_bulk([pid for pid, _, _, _ in lineas])
        for pid, codigo, _, _ in lineas:
            producto = productos.get(pid)
            if not producto or (codigo and str(producto.codigo_rapido or '') != codigo):
                raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
'''
NEW = '''        # Validar que los ID son del catálogo WEB (no los ID SQLite Desktop).
        productos = Producto.objects.in_bulk([pid for pid, _, _, _ in lineas])
        # SF_R53C_VALIDAR_CODIGO_FALLBACK_NEON
        # Salón usa str(PK local) si el producto no tiene codigo_rapido. Cuando
        # Neon tampoco tiene codigo, el PK local NO debe compararse como si
        # fuese un código oficial: el ID Neon ya fue traducido por 6F.12E.
        # Para aceptar este caso exigimos ademas código numérico canónico y
        # el mismo nombre que el producto oficial; códigos definidos en Neon
        # siempre siguen requiriendo coincidencia exacta.
        for (pid, codigo, _, _), item in zip(lineas, cuenta['items']):
            producto = productos.get(pid)
            if not producto:
                raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
            codigo_web = str(producto.codigo_rapido or '')
            if codigo_web and codigo and codigo_web != codigo:
                raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
            if not codigo_web and codigo:
                # Sin código en Neon, solo tolerar el fallback numérico local.
                # El nombre protege frente a un mapeo de ID accidentalmente errado.
                mismo_nombre = (str(item.get('nombre') or '').strip().casefold() ==
                                str(producto.nombre or '').strip().casefold())
                if not (codigo.isascii() and codigo.isdecimal() and
                        str(int(codigo)) == codigo and mismo_nombre):
                    raise RechazoCobro('Catálogo desactualizado. Sincronizá los productos antes de cobrar.')
'''
SUITES = [
    'desktop6e.tests_6f12f_r2',
    'desktop6e.tests_6f12f_r3',
    'desktop6e.tests_historial_6f12f',
    'desktop6e.tests_historial_ticket_r42',
    'desktop6e.tests_cobros_online_r52',
    'desktop6e.tests_guardas_r53',
    'desktop6e.tests_mesas200_r54',
    'desktop6e.tests_fallback_r53c',
]


def root_dir():
    for p in (HERE, *HERE.parents):
        if (p/'manage.py').is_file() and (p/'SisPedidos'/'settings_desktop.py').is_file():
            return p
    raise RuntimeError('Extraé R5.3C dentro del proyecto junto a manage.py.')


def python_exe(root):
    for path in (root/'.venv'/'Scripts'/'python.exe', root/'venv'/'Scripts'/'python.exe'):
        if path.is_file():
            return str(path)
    return sys.executable


def check_compatibilidad(root):
    target = root / DEST
    if not target.is_file():
        raise RuntimeError('No se encontró el receptor de cobro; no modificar archivos.')
    src = target.read_text(encoding='utf-8')
    if 'not 1 <= int(mesa) <= 200' not in src:
        raise RuntimeError('R5.4 (mesas hasta 200) no está instalada en este proyecto.')
    if not (root/'desktop6e/tests_mesas200_r54.py').is_file():
        raise RuntimeError('Faltan las pruebas R5.4; no modificar archivos.')
    installed = src.count(MARKER)
    old = src.count(OLD)
    if installed == 1 and old == 0 and NEW in src:
        return 'instalado', src
    if installed == 0 and old == 1:
        return 'original', src
    raise RuntimeError('Código de receptor desconocido o parcialmente modificado. No aplicar.')


def ejecutar_tests(root):
    python = python_exe(root)
    env = dict(os.environ, DJANGO_SETTINGS_MODULE='SisPedidos.settings_desktop')
    for args in (
        ['check', '--settings=SisPedidos.settings_desktop'],
        ['test', *SUITES, '--settings=SisPedidos.settings_desktop', '--noinput'],
        ['collectstatic', '--noinput', '--settings=SisPedidos.settings_desktop'],
    ):
        print('>>> python manage.py ' + ' '.join(args), flush=True)
        subprocess.run([python, str(root/'manage.py'), *args], cwd=root, env=env, check=True)


def main():
    root = root_dir()
    print('=== STERAKFOOD R5.3C: CÓDIGO LOCAL SIN CÓDIGO RÁPIDO EN NEON ===', flush=True)
    print('Proyecto:', root, flush=True)
    print('Solo modifica código y pruebas. NO sincroniza ni realiza cobros.', flush=True)
    # Misma barrera que los CMD anteriores: no editar código durante la ejecución del Desktop.
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root_dir()))
    try:
        from control_exclusividad import exigir_desktop_cerrado
    except ImportError as exc:
        raise RuntimeError('Falta control_exclusividad.py de R5.3B. Extraé R5.3C en el proyecto existente.') from exc
    exigir_desktop_cerrado()
    estado, antiguo = check_compatibilidad(root)
    prueba = (HERE/'tests_fallback_r53c.py').read_text(encoding='utf-8')
    compile(prueba, str(NEW_TEST), 'exec')
    if estado == 'instalado':
        if not (root/NEW_TEST).is_file() or (root/NEW_TEST).read_text(encoding='utf-8') != prueba:
            raise RuntimeError('R5.3C instalada pero las pruebas difieren o faltan. Revisar sin sobrescribir.')
        print('[OK] R5.3C ya instalada. Repitiendo verificaciones.', flush=True)
        ejecutar_tests(root)
        print('6F12F_R53C_FALLBACK_NEON_TESTS_OK', flush=True)
        return
    if (root/NEW_TEST).exists():
        raise RuntimeError('Ya existe un test R5.3C distinto. No sobrescribir.')
    nuevo = antiguo.replace(OLD, NEW, 1)
    compile(nuevo, str(DEST), 'exec')
    backup = root/'respaldos_6f12f'/('r53c_codigo_fallback_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True, exist_ok=False)
    copia = backup/DEST
    copia.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root/DEST, copia)
    print('[OK] Respaldo del receptor:', backup, flush=True)
    target = root/DEST
    touched = False
    try:
        tmp = target.with_name(target.name + '.r53c_tmp')
        tmp.write_text(nuevo, encoding='utf-8', newline='\n')
        os.replace(tmp, target)
        touched = True
        (root/NEW_TEST).write_text(prueba, encoding='utf-8', newline='\n')
        ejecutar_tests(root)
    except Exception:
        if touched:
            shutil.copy2(copia, target)
        if (root/NEW_TEST).is_file():
            (root/NEW_TEST).unlink()
        print('[REVERTIDO] Restaurado el código original. SQLite/Neon no fueron modificados.', file=sys.stderr, flush=True)
        raise
    print('[OK] Receptor R5.3C protegido. No se modificaron tablas ni productos.', flush=True)
    print('6F12F_R53C_FALLBACK_NEON_TESTS_OK', flush=True)
    print('Siguiente paso: PUSH en GitHub y comprobar Render LIVE. NO cobrar hasta validar CMD 56.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('[BLOQUEADO] R5.3C: %s: %s' % (type(exc).__name__, str(exc)), file=sys.stderr, flush=True)
        sys.exit(1)
