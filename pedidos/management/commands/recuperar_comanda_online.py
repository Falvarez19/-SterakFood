
"""Recuperación explícita de una comanda física que quedó sin acuse."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pedidos.comandas_online import _destinos
from pedidos.models import Pedido


class Command(BaseCommand):
    help = 'Restablece o da por impreso un destino tras revisar el papel y la ticketera.'

    def add_arguments(self, parser):
        parser.add_argument('pedido', type=int)
        parser.add_argument('destino', choices=('cocina', 'barra'))
        parser.add_argument('--resultado', choices=('impreso', 'pendiente'), required=True)
        parser.add_argument('--papel-revisado', action='store_true', required=True)

    @transaction.atomic
    def handle(self, *args, **opciones):
        pedido = Pedido.objects.select_for_update().filter(pk=opciones['pedido']).first()
        meta = getattr(pedido, 'checkout_online', None)
        destino = opciones['destino']
        tarea = meta.impresion.get(destino, {}) if meta else {}
        if tarea.get('estado') not in ('enviando', 'incierto'):
            raise CommandError('El destino no tiene una impresión incierta.')
        if opciones['resultado'] == 'pendiente' and pedido.estado not in ('preparacion', 'listo', 'entregado'):
            raise CommandError('El pedido ya no admite una comanda.')
        meta.impresion[destino] = {'estado': opciones['resultado']}
        meta.save(update_fields=['impresion'])
        if all(meta.impresion.get(d, {}).get('estado') == 'impreso' for d in _destinos(pedido)):
            pedido.impreso_caja = True
            pedido.save(update_fields=['impreso_caja'])
        self.stdout.write(f'Destino {destino} del pedido {pedido.pk}: {opciones["resultado"]}.')
