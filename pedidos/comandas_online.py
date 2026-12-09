
"""Reservas duraderas por destino para las comandas de la carta."""
from uuid import uuid4

from django.db import transaction

from .models import Pedido


def destino_item(pedido, item):
    categoria = item.producto.categoria.nombre.lower() if item.producto else ''
    if pedido.tipo_entrega != 'para_llevar' and any(palabra in categoria for palabra in ('bebida', 'cafe', 'café')):
        return 'barra'
    return 'cocina'


def _destinos(pedido):
    return {destino_item(pedido, item) for item in pedido.items.select_related('producto__categoria')}


@transaction.atomic
def comanda(pedido_id, destino, accion, token=''):
    pedido = Pedido.objects.select_for_update().filter(pk=pedido_id).first()
    if not pedido:
        return {'error': 'Pedido no encontrado.'}, 404
    meta = getattr(pedido, 'checkout_online', None)
    destinos = _destinos(pedido) if meta else set()
    if destino not in destinos:
        return {'error': 'Destino no disponible.'}, 409
    tareas = meta.impresion
    tarea = tareas.get(destino, {})
    estado = tarea.get('estado')
    if accion == 'reservar':
        if pedido.estado not in ('preparacion', 'listo', 'entregado'):
            return {'error': 'El pedido no admite comanda.'}, 409
        if estado == 'impreso':
            return {'status': 'impreso'}, 200
        if estado in ('enviando', 'incierto'):
            return {'status': estado}, 200
        token = uuid4().hex
        tareas[destino] = {'estado': 'enviando', 'token': token}
        resultado = {'status': 'reservado', 'token': token}
    else:
        if not token or tarea.get('token') != token:
            return {'error': 'Reserva incorrecta.'}, 409
        destino_estado = {'confirmar': 'impreso', 'reintentar': 'pendiente', 'revisar': 'incierto'}.get(accion)
        if not destino_estado:
            return {'error': 'Acción inválida.'}, 400
        if estado == destino_estado:
            return {'status': 'ok'}, 200
        if estado != 'enviando':
            return {'error': 'La reserva ya fue cerrada.'}, 409
        tareas[destino]['estado'] = destino_estado
        resultado = {'status': 'ok'}

    meta.save(update_fields=['impresion'])
    if all(tareas.get(d, {}).get('estado') == 'impreso' for d in destinos):
        pedido.impreso_caja = True
        pedido.save(update_fields=['impreso_caja'])
    return resultado, 200
