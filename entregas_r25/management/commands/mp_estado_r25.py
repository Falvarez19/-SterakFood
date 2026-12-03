"""Read-only status; no calls to payment providers or printing of secrets."""
from django.conf import settings
from django.core.management.base import BaseCommand
from pedidos.models import Pedido
from entregas_r25.mp_credenciales import checkout_pausado, vault_activa, credenciales
from entregas_r25.pagos import preferencias


class Command(BaseCommand):
    help = 'Estado local de Mercado Pago. No autoriza cambios de cuenta ni realiza cobros.'

    def handle(self, *args, **options):
        desktop = getattr(settings, 'STERAK_DESKTOP_MODE', False)
        self.stdout.write('=== R25H1A MERCADO PAGO ===')
        self.stdout.write('Base consultada: ' + ('Desktop local' if desktop else 'Servidor'))
        self.stdout.write('Pausa de nuevos checkout: ' + str(checkout_pausado()))
        self.stdout.write('Preferencia Mercado Pago: ' + str(preferencias().mercadopago))
        self.stdout.write('Fuente de credenciales: ' + ('boveda' if vault_activa() else 'entorno'))
        self.stdout.write('Credenciales utilizables localmente: ' + str(credenciales() is not None))
        pending = Pedido.objects.filter(tipo_pago='mercadopago', estado='pendiente').count()
        self.stdout.write('Pedidos MP pendientes en esta base: ' + str(pending))
        self.stdout.write('No habilita ni cambia cuentas. Cero pendientes locales no prueba conciliacion del proveedor.')
        if desktop:
            self.stdout.write('AVISO: repetir en el servidor central antes de cualquier cambio de credenciales.')
