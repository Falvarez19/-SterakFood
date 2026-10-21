"""Extrae exclusivamente catalogo del respaldo descargado de Render.
No modifica la base de datos, no requiere Django, ni acceso a ARCA.
"""
from __future__ import annotations

import json
import sys
import tarfile
from collections import Counter
from pathlib import Path

ALLOWED = (
    'pedidos.categoria',
    'pedidos.puntoventa',
    'pedidos.producto',
    'pedidos.mozo',
    'pedidos.configuracion',
)


def buscar_respaldo(raiz: Path) -> Path:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        archivo = Path(sys.argv[1].strip('" ')).expanduser().resolve()
        if not archivo.is_file():
            raise ValueError(f'No existe el respaldo indicado: {archivo}')
        return archivo
    destinos = [raiz, Path.home() / 'Downloads', Path.home() / 'Descargas']
    candidatos = []
    for carpeta in destinos:
        if carpeta.is_dir():
            candidatos.extend(carpeta.glob('backup_buffet_completo*.tar.gz'))
    candidatos = list({str(f.resolve()): f for f in candidatos}.values())
    if not candidatos:
        raise ValueError(
            'No encontre backup_buffet_completo.tar.gz.\n'
            'Descargalo del panel web y copialo a esta carpeta junto a manage.py.\n'
            'Alternativa: arrastra el archivo .tar.gz sobre el .bat.'
        )
    return max(candidatos, key=lambda p: p.stat().st_mtime)


def crear() -> None:
    raiz = Path(__file__).resolve().parent
    if not (raiz / 'manage.py').is_file():
        raise ValueError('Pone estos DOS archivos dentro de la carpeta de SisteMaSM, junto a manage.py.')
    destino = raiz / 'datos_locales' / 'catalogo_pos.json'
    marca = raiz / 'datos_locales' / 'catalogo_importado.txt'
    if marca.exists():
        raise ValueError('Este POS ya importo un catalogo. No es seguro repetir la importacion.')
    if destino.exists():
        raise ValueError('catalogo_pos.json YA EXISTE. No lo voy a sobrescribir.')

    origen = buscar_respaldo(raiz)
    if not tarfile.is_tarfile(origen):
        raise ValueError('El archivo no es un respaldo .tar.gz valido.')
    print(f'Leyendo respaldo: {origen}')
    with tarfile.open(origen, 'r:gz') as archivo:
        miembro = next((m for m in archivo.getmembers()
                        if m.isfile() and m.name.strip('./') == 'backup.json'), None)
        if miembro is None:
            raise ValueError('El respaldo no contiene backup.json. Verifica que se haya descargado desde el panel.')
        if miembro.size > 150 * 1024 * 1024:
            raise ValueError('El backup.json es demasiado grande. No se importo nada.')
        fuente = archivo.extractfile(miembro)
        if fuente is None:
            raise ValueError('No se pudo leer backup.json')
        datos = json.load(fuente)
    if not isinstance(datos, list):
        raise ValueError('Formato JSON inesperado, debe ser una lista de registros Django.')

    modelos_permitidos = set(ALLOWED)
    seleccion = []
    vistos = set()
    for registro in datos:
        if not isinstance(registro, dict):
            raise ValueError('Registro JSON invalido, se cancela la extraccion.')
        modelo = str(registro.get('model', '')).lower()
        if modelo not in modelos_permitidos:
            continue
        if 'pk' not in registro or not isinstance(registro.get('fields'), dict):
            raise ValueError(f'El modelo {modelo} contiene datos incompletos.')
        clave = (modelo, str(registro['pk']))
        if clave in vistos:
            raise ValueError(f'Registro duplicado en el backup: {clave}')
        vistos.add(clave)
        seleccion.append(registro)

    cuenta = Counter(str(r['model']).lower() for r in seleccion)
    print('Datos encontrados:')
    for modelo in ALLOWED:
        print(f'   {modelo}: {cuenta[modelo]}')
    if not cuenta['pedidos.producto'] or not cuenta['pedidos.categoria'] or not cuenta['pedidos.puntoventa']:
        raise ValueError('El respaldo no contiene productos, categorias y mostradores suficientes.')
    categorias = {str(r['pk']) for r in seleccion if r['model'].lower() == 'pedidos.categoria'}
    mostradores = {str(r['pk']) for r in seleccion if r['model'].lower() == 'pedidos.puntoventa'}
    for reg in seleccion:
        if reg['model'].lower() != 'pedidos.producto':
            continue
        campos = reg['fields']
        if str(campos.get('categoria')) not in categorias:
            raise ValueError(f'Producto {reg["pk"]} tiene categoria inexistente; no se genera el catalogo.')
        if not isinstance(campos.get('puntos_venta'), list):
            raise ValueError(f'Producto {reg["pk"]} no tiene relacion de mostradores valida.')
        if any(str(id_pv) not in mostradores for id_pv in campos['puntos_venta']):
            raise ValueError(f'Producto {reg["pk"]} referencia un mostrador inexistente.')

    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix('.json.tmp')
    try:
        with temporal.open('w', encoding='utf-8') as out:
            json.dump(seleccion, out, indent=2, ensure_ascii=False)
            out.write('\n')
        temporal.replace(destino)
    finally:
        temporal.unlink(missing_ok=True)
    print(f'\nCATALOGO GENERADO: {destino}')
    print('No se copiaron ventas, pedidos ni datos de clientes.')
    print('AHORA ejecuta IMPORTAR_CATALOGO_LOCAL.bat (solo una vez).')
    print('Todavia NO uses este POS para ventas reales: falta sincronizacion.')


if __name__ == '__main__':
    try:
        crear()
    except (OSError, ValueError, json.JSONDecodeError, tarfile.TarError, UnicodeError) as exc:
        print(f'\nERROR: {exc}', file=sys.stderr)
        sys.exit(1)
