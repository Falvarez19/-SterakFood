"""Actualiza los pedidos web del Foodtruck en su copia local."""
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from pedidos.foodtruck_web import actualizar_pedidos_web


class Command(BaseCommand):
    help = 'Actualiza la copia local de pedidos web del Foodtruck.'

    def handle(self, *args, **kwargs):
        if not getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False):
            raise CommandError('Solo se usa en la caja Desktop del Foodtruck.')
        while True:
            close_old_connections()
            try:
                actualizar_pedidos_web()
            except Exception as exc:
                self.stderr.write('No se actualizó la copia de pedidos: ' + type(exc).__name__)
            finally:
                close_old_connections()
            time.sleep(10)
