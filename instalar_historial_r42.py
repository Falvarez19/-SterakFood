"""Instalador R4.2: actualización mínima, transaccional y reversible del historial.

No modifica bases de datos, migraciones, rutas de cobro, ARCA o impresoras.
Puede ejecutarse de nuevo si ya se instaló completamente.
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MARK = 'SF_6F12F_R42_TICKET'
MODIFY = (
    'pedidos/urls.py',
    'desktop6c/urls.py',
    'pedidos/templates/pedidos/base.html',
    'pedidos/templates/pedidos/salon.html',
    'pedidos/static/script/script.js',
    'pedidos/static/css/historial_ventas_6f12f.css',
)
CREATE = {
    'desktop6e/historial_ticket_r42.py': 'historial_ticket_r42.py',
    'desktop6e/tests_historial_ticket_r42.py': 'tests_historial_ticket_r42.py',
}
ALL = MODIFY + tuple(CREATE)


def find_project():
    for item in (HERE, *HERE.parents):
        if (item / 'manage.py').is_file() and (item / 'pedidos' / 'urls.py').is_file():
            return item
    raise RuntimeError('No encuentro manage.py: extraé Sterak_6F12F_R42_Tickets dentro de -SterakFood.')


def once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        raise RuntimeError(f'{label}: marcador esperado una vez, aparece {n}. No se tocaron archivos.')
    return src.replace(old, new, 1)


def transform(rel, src):
    if MARK in src:
        return src
    if rel == 'pedidos/urls.py':
        if "name='historial_ventas_6f12f'" not in src:
            raise RuntimeError('Falta endpoint R4 original en pedidos/urls.py.')
        return src + "\n\n# " + MARK + ": ticket histórico web/Desktop, GET autenticado.\n" + (
            "from desktop6e.historial_ticket_r42 import historial_ticket_salon as _sf12f_ticket_salon\n"
            "urlpatterns.append(path('salon/api/historial-ticket-6f12f/<int:pedido_id>/', "
            "_sf12f_ticket_salon, name='historial_ticket_r42'))\n")
    if rel == 'desktop6c/urls.py':
        if "name='historial_ventas_6f12f'" not in src:
            raise RuntimeError('Falta endpoint R4 original en desktop6c/urls.py.')
        return src + "\n\n# " + MARK + ": ticket central GET, solo equipos vinculados.\n" + (
            "from desktop6e.historial_ticket_r42 import historial_ticket_desktop_api as _sf12f_ticket_api\n"
            "urlpatterns.append(path('api/v1/historial-ticket-6f12f/<int:pedido_id>/', "
            "_sf12f_ticket_api, name='historial_ticket_r42'))\n")
    if rel == 'pedidos/templates/pedidos/base.html':
        src = once(src, 'sterak-6f12f-history-r41', 'sterak-6f12f-history-r42', rel)
        return once(src, '<!-- SF_6F12F_R4_HISTORY -->', '<!-- SF_6F12F_R4_HISTORY -->\n    <!-- ' + MARK + ' -->', rel)
    if rel == 'pedidos/templates/pedidos/salon.html':
        src = once(src, "css/historial_ventas_6f12f.css' %}?v=r41",
                   "css/historial_ventas_6f12f.css' %}?v=r42", rel)
        old = '''    data-shared-history-url="{% url 'pedidos:historial_ventas_6f12f' %}"'''
        new = (old + '\n    {# ' + MARK + ' #}\n' +
               '''    data-shared-history-ticket-url="{% url 'pedidos:historial_ticket_r42' 0 %}"''')
        return once(src, old, new, rel)
    if rel == 'pedidos/static/script/script.js':
        start = '    // SF_6F12F_R41_FILTROS: modal separado, lectura Neon, filtros sin operaciones.\n'
        end = "    var btnVentas=document.getElementById('salon-ver-ventas');"
        if src.count(start) != 1 or src.count(end) != 1:
            raise RuntimeError('La versión JS no coincide con R4.1. Instalación cancelada.')
        a, b = src.index(start), src.index(end)
        if b <= a or b - a > 14000:
            raise RuntimeError('No puedo aislar el modal R4.1 con seguridad.')
        nuevo = (HERE / 'ventana_historial_r42.js').read_text(encoding='utf-8')
        if MARK not in nuevo:
            raise RuntimeError('Falta identificador de parche en JS R4.2.')
        return src[:a] + nuevo + src[b:]
    if rel == 'pedidos/static/css/historial_ventas_6f12f.css':
        if 'SF_6F12F_R41_FILTROS' not in src:
            raise RuntimeError('No encuentro estilos R4.1 en el historial actual.')
        return src + '\n\n' + (HERE / 'historial_r42.css').read_text(encoding='utf-8') + '\n'
    raise RuntimeError('No se permite modificar ' + rel)


def ejecutar_tests(root):
    tests = (
        ('check', '--settings=SisPedidos.settings_desktop'),
        ('test', 'desktop6e.tests_historial_6f12f', 'desktop6e.tests_historial_ticket_r42',
         '--settings=SisPedidos.settings_desktop', '--noinput'),
        ('collectstatic', '--noinput', '--settings=SisPedidos.settings_desktop'),
    )
    for args in tests:
        print('>>> python manage.py', ' '.join(args), flush=True)
        subprocess.run([sys.executable, str(root / 'manage.py'), *args], cwd=root,
                       env={**os.environ, 'DJANGO_SETTINGS_MODULE': 'SisPedidos.settings_desktop'},
                       check=True)


def main():
    root = find_project()
    print('=== STERAKFOOD 6F12F R4.2 · HISTORIAL Y TICKET POR CLIC ===', flush=True)
    print('Proyecto:', root, flush=True)
    current = {}
    for rel in MODIFY:
        path = root / rel
        if not path.is_file():
            raise RuntimeError('Falta archivo requerido: ' + rel)
        current[rel] = path.read_text(encoding='utf-8')
    ya = [MARK in current[rel] for rel in MODIFY]
    nuevos = [(root / rel).is_file() for rel in CREATE]
    if all(ya) and all(nuevos):
        print('R4.2 ya instalado, sin escrituras. Verificá si querés con 28_PROBAR_R42_TICKET.cmd')
        print('6F12F_R42_TICKET_INSTALADO')
        return
    if any(ya) or any(nuevos):
        raise RuntimeError('Instalación R4.2 parcial detectada. No sobreescribo código sin revisar. Restaurá respaldo.')
    if ('SF_6F12F_R41_FILTROS' not in current['pedidos/static/script/script.js'] or
            'sf12f-ver-historial' not in current['pedidos/templates/pedidos/salon.html']):
        raise RuntimeError('Se necesita R4.1 instalado y verificado.')
    modified = {rel: transform(rel, current[rel]) for rel in MODIFY}
    # Prevalidar Python antes de cambiar nada en el proyecto.
    for rel, resource in CREATE.items():
        compile((HERE / resource).read_text(encoding='utf-8'), rel, 'exec')
    backup = root / 'respaldos_6f12f' / ('r42_tickets_' + dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True, exist_ok=False)
    for rel in MODIFY:
        dst = backup / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dst)
    touched = []
    created = []
    try:
        for rel in MODIFY:
            dst = root / rel
            temp = dst.with_name(dst.name + '.r42tmp')
            temp.write_text(modified[rel], encoding='utf-8', newline='\n')
            os.replace(temp, dst)
            touched.append(rel)
        for rel, resource in CREATE.items():
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(HERE / resource, dst)
            created.append(rel)
        ejecutar_tests(root)
    except Exception:
        for rel in touched:
            shutil.copy2(backup / rel, root / rel)
        for rel in created:
            (root / rel).unlink(missing_ok=True)
        try:
            subprocess.run([sys.executable, str(root / 'manage.py'), 'collectstatic', '--noinput',
                            '--settings=SisPedidos.settings_desktop'], cwd=root, check=False)
        except OSError:
            pass
        print('R4.2 REVERTIDO: código anterior restaurado, sin cambios en bases de datos.', file=sys.stderr)
        raise
    print('\nRespaldo:', backup)
    print('No se modificaron SQLite, Neon, caja, cobros, impresoras ni ARCA.')
    print('R4.2 aplicado localmente. PUBLICAR RENDER SOLO DESPUÉS DE PROBAR.')
    print('6F12F_R42_TICKET_INSTALADO')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('ERROR R4.2:', str(exc), file=sys.stderr)
        sys.exit(1)
