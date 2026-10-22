# -*- coding: utf-8 -*-
# San Martin v152: acceso a los editores ya existentes, sin cambios en APIs o BD.
from pathlib import Path
from datetime import datetime
import shutil
import sys

ROOT = Path(__file__).resolve().parent
HTML = ROOT / 'pedidos/templates/pedidos/salon.html'
CSS = ROOT / 'pedidos/static/css/salon_precios_v152.css'
ASSET = ROOT / 'salon_precios_v152.css'
MARKER = 'id="salon-acceso-rapido-precios"'

def una(texto, anterior, nuevo, parte):
    veces=texto.count(anterior)
    if veces!=1:
        raise RuntimeError(f'{parte}: se esperaba 1 coincidencia, hay {veces}. Se mantiene el original.')
    return texto.replace(anterior,nuevo,1)

def main():
    if not (ROOT/'manage.py').is_file() or not HTML.is_file():
        raise RuntimeError('Ejecutalo dentro de SisteMaSM, junto a manage.py.')
    if not ASSET.is_file():
        raise RuntimeError('Falta salon_precios_v152.css en la carpeta del instalador.')
    texto=HTML.read_text(encoding='utf-8-sig')
    if MARKER in texto:
        if not CSS.is_file():
            CSS.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ASSET,CSS)
        print('Ya existe el acceso Cambiar precios. No se duplico.')
        return
    if 'salon_compacto_v151.css' not in texto:
        raise RuntimeError('Primero instala v151. Este ZIP incluye ambos instaladores.')

    texto=una(texto,
        '''    <div class="salon-pos__atajos">''',
        '''    <div class="salon-pos__atajos">
        <button type="button" id="salon-acceso-rapido-precios"
                class="salon-pos__atajo salon-pos__atajo--precios"
                data-salon-tool-open="catalogo" aria-haspopup="dialog"
                aria-controls="salon-tool-dialog-catalogo"
                title="Modificar precios de los productos del Salón POS">
            💲 Cambiar precios
        </button>''',
        'Boton en la barra del salon')

    texto=una(texto,
        '<strong>Editar catálogo</strong><small>Buscá, editá y guardá precios.</small>',
        '<strong>Cambiar precios del Salón</strong><small>Buscá y actualizá productos internos.</small>',
        'Etiqueta de Herramientas')

    texto=una(texto,
        '<h2 id="salon-tool-title-catalogo">✏️ Precios y productos</h2><p>Buscá, editá y guardá precios.</p>',
        '<h2 id="salon-tool-title-catalogo">💲 Precios del Salón POS</h2><p>Buscá, editá y guardá precios sin salir de las mesas.</p>',
        'Encabezado del editor')

    texto=una(texto,
        '''        <div class="salon-pos__tool-ventana-cuerpo">
<details class="salon-pos__catalogo''',
        '''        <div class="salon-pos__tool-ventana-cuerpo">
          <div class="salon-precios__destinos">
            <span><strong>Salón POS:</strong> estos precios se aplican al catálogo interno de las mesas.</span>
            <a href="{% url 'pedidos:panel_control' %}?tab=menu#tab-menu"
               target="_blank" rel="noopener noreferrer"
               onclick="localStorage.setItem('tabDashboardActiva','menu')"
               title="Abrir el administrador de precios del menú QR en otra pestaña">
              ↗ Cambiar precios del menú web
            </a>
          </div>
<details class="salon-pos__catalogo''',
        'Acceso al menu QR')

    texto=una(texto,
        '''<link rel="stylesheet" href="{% static 'css/salon_compacto_v151.css' %}?v=151">''',
        '''<link rel="stylesheet" href="{% static 'css/salon_compacto_v151.css' %}?v=151">
<link rel="stylesheet" href="{% static 'css/salon_precios_v152.css' %}?v=152">''',
        'Estilos del acceso rapido')

    if texto.count(MARKER)!=1 or texto.count('salon_precios_v152.css')!=1:
        raise RuntimeError('Verificacion estructural fallo: no se modificaron archivos.')
    respaldo=ROOT/('RESPALDO_SALON_V152_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    respaldo.mkdir(exist_ok=False)
    shutil.copy2(HTML,respaldo/'salon.html')
    if CSS.is_file():
        shutil.copy2(CSS,respaldo/'salon_precios_v152.css')
    CSS.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(ASSET,CSS)
    HTML.write_text(texto,encoding='utf-8',newline='')
    print('OK: Acceso Cambiar precios instalado en barra compacta.')
    print('Boton abre el editor existente del Salon; link secundario abre Menu web.')
    print('Respaldo:',respaldo)
    print('No se modificaron ventas, precios, datos, Django views, JavaScript ni ticketera.')
    print('Render no se modifica hasta publicar con GitHub.')

if __name__=='__main__':
    try: main()
    except Exception as error:
        print('ERROR:',error)
        sys.exit(1)
