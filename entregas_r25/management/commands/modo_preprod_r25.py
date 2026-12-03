"""Explicit MODO preproduction smoke test. Never connected to the public checkout."""
import os
import uuid
from decimal import Decimal
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse
from django.utils import timezone
from entregas_r25.models import IntegracionPago
from entregas_r25 import integraciones_vault as vault, modo_payment_requests as modo
from marca.models import MarcaNegocio


class Command(BaseCommand):
    help = 'R25G7B: prueba aislada MODO v2. Por defecto no conecta ni accede a la bóveda.'

    def add_arguments(self, parser):
        parser.add_argument('--crear-prueba', action='store_true')
        parser.add_argument('--confirmar', default='')

    def handle(self, *args, **opts):
        if not opts['crear_prueba']:
            self.stdout.write('PLAN: MODO preproducción, ARS 500 de prueba, sin Pedido ni venta. No se hizo ninguna consulta externa.')
            return
        if (getattr(settings, 'STERAK_DESKTOP_MODE', False)
                or os.environ.get('SF_MODO_PREPROD_TEST') != '1'
                or opts['confirmar'] != 'MODO_PREPROD'):
            raise CommandError('Prueba bloqueada. Solo servidor web, autorización explícita y SF_MODO_PREPROD_TEST=1.')
        try:
            row = IntegracionPago.objects.filter(pk='modo', cuenta='v2-preprod', vence__gt=timezone.now()).first()
            brand = MarcaNegocio.objects.filter(pk=1).first()
            if not row or not brand:
                raise ValueError('Verificá MODO preproducción desde Mi negocio antes de hacer la prueba.')
            data = vault.unseal(row.secreto)
            origin = os.environ.get('SF_MODO_PREPROD_ORIGIN', '')
            path = reverse('pedidos:r25_integraciones')
            # Validate return address before any network request.
            modo.url_checkout(str(uuid.uuid4()), origin, path)
            reference = 'sf-test-' + uuid.uuid4().hex
            self.stdout.write('Referencia de prueba: ' + reference)
            result = modo.crear_solicitud(data, Decimal('500.00'), reference, brand.nombre)
            url = modo.url_checkout(result['id'], origin, path)
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write('Solicitud de preproducción creada: ' + result['id'])
        self.stdout.write('Abrir solo con aplicación/credenciales MODO de prueba: ' + url)
        self.stdout.write('No se creó un pedido, no se confirmó ningún cobro, no se imprimió y no se modificó la caja.')
