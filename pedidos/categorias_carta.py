from collections import defaultdict
import re

from .models import CategoriaMostrador


def agrupar_productos(productos, puesto):
    productos = list(productos)
    asignadas = defaultdict(list)
    if puesto and productos:
        filas = CategoriaMostrador.objects.filter(
            puesto=puesto, producto_id__in=[producto.pk for producto in productos],
        ).values_list('producto_id', 'categoria__nombre')
        for producto_id, nombre in filas:
            asignadas[producto_id].append(nombre)
    grupos = defaultdict(list)
    for producto in productos:
        for nombre in set(asignadas[producto.pk] or [producto.categoria.nombre]):
            grupos[nombre].append(producto)
    return [
        {'nombre': re.sub(r'^\d+\.\s*', '', nombre), 'list': grupo}
        for nombre, grupo in sorted(grupos.items())
    ]


def sincronizar_categorias(producto_id, asignadas):
    actuales = {
        (fila.puesto_id, fila.categoria_id): fila.pk
        for fila in CategoriaMostrador.objects.filter(producto_id=producto_id)
    }
    bajas = actuales.keys() - asignadas
    if bajas:
        CategoriaMostrador.objects.filter(pk__in=[actuales[clave] for clave in bajas]).delete()
    altas = asignadas - actuales.keys()
    if altas:
        CategoriaMostrador.objects.bulk_create([
            CategoriaMostrador(producto_id=producto_id, puesto_id=puesto_id, categoria_id=categoria_id)
            for puesto_id, categoria_id in altas
        ])
