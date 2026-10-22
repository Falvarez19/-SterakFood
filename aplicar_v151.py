# -*- coding: utf-8 -*-
"""San Martin v151: diseño del salon solamente. Sin BD, views, JS ni ticketera."""
from pathlib import Path
import shutil
import sys
from datetime import datetime

ROOT = Path(__file__).resolve().parent
HTML = ROOT / 'pedidos/templates/pedidos/salon.html'
CSS = ROOT / 'pedidos/static/css/salon_compacto_v151.css'
ASSET = ROOT / 'salon_compacto_v151.css'
MARKER = 'salon_compacto_v151.css'


def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f'{label}: se esperaba 1 bloque y se encontraron {count}. No se modifico nada.')
    return source.replace(old, new, 1)


def main():
    if not (ROOT / 'manage.py').is_file():
        raise RuntimeError('Coloca los archivos del parche junto a manage.py, en SisteMaSM.')
    if not HTML.is_file() or not ASSET.is_file():
        raise RuntimeError('Falta salon.html o salon_compacto_v151.css. Copia el ZIP completo.')
    original = HTML.read_text(encoding='utf-8-sig')
    if MARKER in original:
        if not CSS.is_file():
            CSS.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ASSET, CSS)
        print('v151 ya instalada: no se duplicaron los cambios.')
        return
    text = original
    text = replace_once(text,
        "{% block title %}Salón | Buffet Club San Martín{% endblock %}",
        "{% block title %}Salón | Buffet Club San Martín{% endblock %}\n{% load static %}\n{% block extra_css %}\n<link rel=\"stylesheet\" href=\"{% static 'css/salon_compacto_v151.css' %}?v=151\">\n{% endblock %}",
        'Hoja de estilos exclusiva del Salon')
    text = replace_once(text,
        '    <div class="salon-pos__atajos">',
        '    <nav class="salon-pos__barra-discreta" aria-label="Accesos del Salon">\n    <div class="salon-pos__atajos">',
        'Barra de accesos')
    text = replace_once(text,
        '    <div class="salon-pos__herramientas-grid" aria-label="Herramientas del Salón">',
        '    <details class="salon-pos__menu-herramientas">\n'
        '      <summary>⚙ Herramientas <span aria-hidden="true">▾</span></summary>\n'
        '    <div class="salon-pos__herramientas-grid" aria-label="Herramientas del Salón">',
        'Menu desplegable')
    text = replace_once(text,
        '    </div>\n    <div id="salon-tool-dialog-mozos"',
        '    </div>\n    </details>\n    </nav>\n    <div id="salon-tool-dialog-mozos"',
        'Fin del menu desplegable')
    # Requerir estructura y tags esperados antes de copiar; no tocar codigo de cobros.
    if text.count('class="salon-pos__menu-herramientas"') != 1:
        raise RuntimeError('Menu duplicado; no se modifico nada.')
    date = datetime.now().strftime('%Y%m%d-%H%M%S')
    backup = ROOT / ('RESPALDO_SALON_V151_' + date)
    backup.mkdir(exist_ok=False)
    shutil.copy2(HTML, backup / 'salon.html')
    if CSS.is_file():
        shutil.copy2(CSS, backup / 'salon_compacto_v151.css')
    CSS.parent.mkdir(parents=True, exist_ok=True)
    # Copiar CSS antes y HTML ultimo; ante interrupcion no se rompe la carga anterior.
    shutil.copy2(ASSET, CSS)
    HTML.write_text(text, encoding='utf-8', newline='')
    print('OK: Diseño compacto v151 instalado.')
    print('Se modifico: pedidos/templates/pedidos/salon.html')
    print('Se agrego: pedidos/static/css/salon_compacto_v151.css')
    print('Respaldo: ' + str(backup))
    print('Sin cambios en JS, views, ventas, menus QR ni ticketera.')
    print('Importante: Render no cambia hasta hacer git push y desplegar.')

if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print('ERROR: ' + str(exc))
        sys.exit(1)
