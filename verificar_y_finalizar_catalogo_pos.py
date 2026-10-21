"""Completa una importacion local ya realizada, sin reimportar ni modificar precios.

Si todas las tablas de catalogo estan vacias, realiza una unica importacion.
Este script se ejecuta localmente (no requiere Render, no emite facturas).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def ejecutar() -> None:
    raiz = Path(__file__).resolve().parent
    if os.environ.get('SM_LOCAL_MODE') != '1':
        raise RuntimeError('SM_LOCAL_MODE no esta activo: abortado para proteger produccion.')

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'PedidosSM.settings')
    import django
    django.setup()
    from django.conf import settings
    from django.apps import apps
    from django.core.management import call_command
    from django.db import connection

    if not getattr(settings, 'SM_LOCAL_MODE', False):
        raise RuntimeError('Django no esta en modo local. No se tocara ninguna base.')

    ruta_local = (raiz / 'datos_locales' / 'sanmartin_local.sqlite3').resolve()
    bd_actual = Path(str(connection.settings_dict['NAME'])).resolve()
    if os.path.normcase(str(bd_actual)) != os.path.normcase(str(ruta_local)):
        raise RuntimeError(f'BD inesperada: {bd_actual}. Se esperaba {ruta_local}.')
    if connection.vendor != 'sqlite':
        raise RuntimeError('La BD local no es SQLite. Abortado.')
    if not ruta_local.is_file():
        raise RuntimeError(f'Falta la BD local: {ruta_local}')

    fixture = raiz / 'datos_locales' / 'catalogo_pos.json'
    if not fixture.is_file():
        raise RuntimeError(f'Falta el catalogo: {fixture}')
    datos = json.loads(fixture.read_text(encoding='utf-8-sig'))
    if not isinstance(datos, list):
        raise RuntimeError('Catalogo JSON invalido: se esperaba una lista.')

    nombres = ['pedidos.categoria', 'pedidos.puntoventa', 'pedidos.producto', 'pedidos.mozo', 'pedidos.configuracion']
    modelos = {nombre: apps.get_model(nombre) for nombre in nombres}
    esperado = {nombre: set() for nombre in nombres}
    for registro in datos:
        if not isinstance(registro, dict):
            raise RuntimeError('Registro JSON inesperado.')
        nombre = str(registro.get('model', '')).lower()
        if nombre not in esperado:
            raise RuntimeError('Catalogo contiene un modelo no permitido: ' + nombre)
        esperado[nombre].add(str(registro.get('pk')))

    for nombre in nombres[:3]:
        if not esperado[nombre]:
            raise RuntimeError(f'El archivo no tiene registros de {nombre}.')

    cantidades = {nombre: modelo.objects.count() for nombre, modelo in modelos.items()}
    print('BD local:', ruta_local)
    print('Productos actuales:', cantidades['pedidos.producto'])
    print('Categorias actuales:', cantidades['pedidos.categoria'])
    print('Mostradores actuales:', cantidades['pedidos.puntoventa'])

    if not any(cantidades.values()):
        print('La base local no tiene catalogo. Importando una sola vez...')
        call_command('loaddata', str(fixture), verbosity=1)
        cantidades = {nombre: modelo.objects.count() for nombre, modelo in modelos.items()}
    else:
        print('Ya hay datos: NO se repite loaddata ni se modifican precios.')

    for nombre, modelo in modelos.items():
        if esperado[nombre]:
            ids_db = {str(pk) for pk in modelo.objects.values_list('pk', flat=True)}
            faltan = esperado[nombre] - ids_db
            if faltan:
                raise RuntimeError(f'{nombre}: faltan {len(faltan)} registros del archivo. No se marca como completo.')

    from pedidos.models import Producto, Categoria, PuntoVenta
    if not Producto.objects.exists() or not Categoria.objects.exists() or not PuntoVenta.objects.exists():
        raise RuntimeError('Faltan productos, categorias o mostradores.')

    for nombre in nombres:
        print(f'{nombre}: {modelos[nombre].objects.count()}')

    marca = raiz / 'datos_locales' / 'catalogo_importado.txt'
    if not marca.exists():
        tmp = marca.with_suffix('.tmp')
        tmp.write_text('Catalogo validado en base local SQLite. No reimportar sin reconciliar ventas y precios.\n', encoding='utf-8')
        tmp.replace(marca)
    print('CATALOGO LOCAL VALIDADO. Marcador:', marca)
    print('IMPORTANTE: pendientes sincronizacion y pruebas reales antes de usar en servicio.')


if __name__ == '__main__':
    try:
        ejecutar()
    except Exception as e:
        print('ERROR:', e, file=sys.stderr)
        sys.exit(1)
