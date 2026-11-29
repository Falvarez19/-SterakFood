"""6F.12F R4.1: UI de historial independiente, sin endpoints de cobro ni cambios DB."""
from __future__ import annotations

import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MARK = 'SF_6F12F_R41_FILTROS'
FILES = (
    'pedidos/templates/pedidos/salon.html',
    'pedidos/templates/pedidos/base.html',
    'pedidos/static/script/script.js',
    'pedidos/static/css/historial_ventas_6f12f.css',
)


def find_project():
    for item in (HERE, *HERE.parents):
        if (item / 'manage.py').is_file() and (item / 'pedidos' / 'urls.py').is_file():
            return item
    raise RuntimeError('No encuentro SterakFood. Extraé la carpeta del parche junto a manage.py.')


def once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        raise RuntimeError(f'{label}: se esperaba un único marcador, se encontraron {n}. NO se modificó nada.')
    return src.replace(old, new, 1)


def transform(rel, src):
    if MARK in src:
        return src
    if rel == 'pedidos/templates/pedidos/base.html' and 'sterak-6f12f-history-r41' in src:
        return src  # R4.1 modifica solo la versión de caché en base.html.
    if rel == 'pedidos/templates/pedidos/salon.html':
        # Un botón independiente del resumen y sin nuevos modales del servidor.
        old = '<button type="button" id="salon-ver-ventas" class="salon-pos__atajo salon-pos__atajo--ventas" title="Ver ventas y mesas pendientes">📊 Ventas</button>'
        new = (old + '\n            <!-- ' + MARK + ' -->\n'
               '            <button type="button" id="sf12f-ver-historial" '
               'class="salon-pos__atajo sf12f-history-open" '
               'title="Ver cobros confirmados y filtrar por medio o mozo">🧾 Historial</button>')
        src = once(src, old, new, rel)
        return once(src, "css/historial_ventas_6f12f.css' %}?v=r4", "css/historial_ventas_6f12f.css' %}?v=r41", rel)
    if rel == 'pedidos/templates/pedidos/base.html':
        return once(src, 'script/script.js\' %}?v=sterak-6f12f-history-r4',
                    'script/script.js\' %}?v=sterak-6f12f-history-r41', rel)
    if rel == 'pedidos/static/css/historial_ventas_6f12f.css':
        return src + '\n\n/* ' + MARK + ': modal exclusivo para el historial de cobros. */\n' + (HERE / 'filtros_historial_r41.css').read_text(encoding='utf-8') + '\n'
    if rel == 'pedidos/static/script/script.js':
        # Retirar el listado embebido en el cuadro de resumen. El resumen sigue intacto.
        start = "            // SF_6F12F_R4_HISTORY: vista central solo lectura, independiente de caja local.\n"
        end = "            '<div class=\"salon-ventas-acciones\">' +"
        if src.count(start) != 1 or src.count(end) != 1:
            raise RuntimeError('No encuentro el R4 original dentro de Ventas. No se modificó nada.')
        a, b = src.index(start), src.index(end)
        if b < a or b - a > 1600:
            raise RuntimeError('El bloque de historial de R4 cambió: detener instalación.')
        src = src[:a] + src[b:]
        # Sustituir la función R4 incrustada, nunca alterar guardar/cobrar/mesas.
        first = "                function cargarHistorial(){\n"
        last = "                function cargar(){\n                    cargarHistorial();\n                    var url = root.getAttribute('data-sales-url');"
        if src.count(first) != 1 or src.count(last) != 1:
            raise RuntimeError('La función de historial R4 cambió. No se modificó nada.')
        a, b = src.index(first), src.index(last)
        if b < a or b - a > 5000:
            raise RuntimeError('No se pudo aislar el historial anterior sin riesgo.')
        src = src[:a] + "                function cargar(){\n                    var url = root.getAttribute('data-sales-url');" + src[b+len(last):]
        # Adjuntar modal separado en el mismo closure Salon, usando su función de escape.
        anchor = "    var btnVentas=document.getElementById('salon-ver-ventas');"
        extra = ("    // " + MARK + ": modal separado, lectura Neon, filtros sin operaciones.\n"
                 + (HERE / 'filtros_historial_r41.js').read_text(encoding='utf-8') + '\n')
        return once(src, anchor, extra + anchor, rel)
    raise RuntimeError('Archivo no previsto: ' + rel)


def main():
    root = find_project()
    print('=== STERAKFOOD 6F12F R4.1 · FILTROS DE HISTORIAL ===', flush=True)
    print('Proyecto:', root, flush=True)
    all_old, all_new = {}, {}
    for rel in FILES:
        target = root / rel
        if not target.is_file():
            raise RuntimeError('Falta '+rel+'; primero instalá 6F12F R4.')
        old = target.read_text(encoding='utf-8')
        if MARK not in old and 'SF_6F12F_R4_HISTORY' not in old and rel != 'pedidos/static/css/historial_ventas_6f12f.css':
            raise RuntimeError(rel+': falta R4. No se modificó nada.')
        # R4 base has SF_R4 comment; stylesheet does not, intentionally.
        new = transform(rel, old)
        if new != old:
            all_old[rel], all_new[rel] = old, new
    if not all_new:
        print('R4.1 ya estaba instalado; ninguna modificación pendiente.')
        print('6F12F_R41_FILTROS_INSTALADOS')
        return
    if len(all_new) != len(FILES):
        raise RuntimeError('Instalación inconsistente entre archivos; no se aplicaron cambios.')
    backup = root / 'respaldos_6f12f' / ('r41_filtros_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True, exist_ok=False)
    for rel in FILES:
        destination = backup / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root/rel, destination)
    touched = []
    try:
        for rel in FILES:
            target = root/rel
            temp = target.with_name(target.name+'.r41tmp')
            temp.write_text(all_new[rel], encoding='utf-8', newline='\n')
            os.replace(temp, target)
            touched.append(rel)
        # Solo tests de lectura; no migraciones ni escritura en la DB operativa.
        for args in (
            ('check', '--settings=SisPedidos.settings_desktop'),
            ('test','desktop6e.tests_historial_6f12f','--settings=SisPedidos.settings_desktop','--noinput'),
            ('collectstatic','--noinput','--settings=SisPedidos.settings_desktop'),
        ):
            print('>>> python manage.py', ' '.join(args), flush=True)
            subprocess.run([sys.executable, str(root/'manage.py'),*args], cwd=root,
                           env={**os.environ, 'DJANGO_SETTINGS_MODULE':'SisPedidos.settings_desktop'}, check=True)
    except Exception:
        for rel in touched:
            shutil.copy2(backup/rel, root/rel)
        # Si collectstatic llegó a ejecutar parcialmente, restaurar también el asset compilado.
        try:
            subprocess.run([sys.executable,str(root/'manage.py'), 'collectstatic','--noinput','--settings=SisPedidos.settings_desktop'],
                           cwd=root, env={**os.environ, 'DJANGO_SETTINGS_MODULE':'SisPedidos.settings_desktop'}, check=False)
        except OSError:
            pass
        print('R4.1 REVERTIDO. Archivos originales recuperados. No se tocó la base.', file=sys.stderr)
        raise
    print('Respaldo del código:', backup)
    print('Sin migraciones, cobros nuevos ni cambios en SQLite/Neon.')
    print('6F12F_R41_FILTROS_INSTALADOS')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('ERROR R4.1:', str(exc), file=sys.stderr)
        sys.exit(1)
