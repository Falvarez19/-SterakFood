
"""Revisión periódica de pagos sin depender del regreso del cliente."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import F
from django.utils import timezone

from entregas_r25.mp_credenciales import credenciales, credenciales_por_api
from pedidos.models import CheckoutPedido
from pedidos.pagos_seguros_r23 import confirmar_por_api


class Command(BaseCommand):
    help = 'Consulta los pagos online con la API oficial y habilita la comanda al acreditarlos.'

    def add_arguments(self, parser):
        parser.add_argument('--limite', type=int, default=25)

    def handle(self, *args, **options):
        cred = credenciales() or credenciales_por_api()
        if not cred:
            self.stdout.write('Mercado Pago no está configurado.')
            return
        ahora = timezone.now()
        desde = ahora - timedelta(days=7)
        limite = max(1, min(options['limite'], 100))
        comprobables = (
            CheckoutPedido.objects.select_related('pedido')
            .filter(pedido__estado__in=('pendiente', 'pago_rechazado'), pedido__tipo_pago='mercadopago',
                    pedido__archivado_ventas=False, creado__gte=desde)
            .exclude(preferencia_mp__in=('', '!'))
            .order_by(F('ultima_consulta_mp').asc(nulls_first=True), 'pk')[:limite]
        )
        confirmados = sum(confirmar_por_api(meta.pedido, cred)[0].get('status') == 'ok' for meta in comprobables)
        self.stdout.write(f'Pagos acreditados: {confirmados}.')
