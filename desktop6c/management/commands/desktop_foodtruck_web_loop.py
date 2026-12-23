"""Actualiza la copia local de pedidos web de los mostradores."""
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from desktop6c.reconexion import ReintentoConexion
from pedidos.foodtruck_web import actualizar_pedidos_web
from pedidos.models import PuntoVenta


class Command(BaseCommand):
    help = 'Actualiza la copia local de pedidos web del Buffet y sus mostradores.'

    def handle(self, *args, **kwargs):
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CommandError('Solo se usa en Desktop.')
        reintento = ReintentoConexion()
        while True:
            correcto = True
            close_old_connections()
            try:
                # En Salón, el Buffet tiene prioridad. Las cajas de mostrador
                # continúan descargando su cola y no alertan sobre el salón.
                mostradores = list(PuntoVenta.objects.exclude(slug='menu').order_by('slug').values_list('slug', flat=True))
                if not getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False):
                    mostradores.insert(0, 'menu')
                for slug in mostradores:
                    try:
                        correcto = (actualizar_pedidos_web(slug) is not False) and correcto
                    except Exception as exc:
                        correcto = False
                        self.stderr.write('Mostrador pendiente: ' + type(exc).__name__)
            except Exception as exc:
                correcto = False
                self.stderr.write('No se actualizó la copia de pedidos: ' + type(exc).__name__)
            finally:
                close_old_connections()
            time.sleep(reintento.intervalo(correcto, 10))
