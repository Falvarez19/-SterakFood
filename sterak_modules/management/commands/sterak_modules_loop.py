"""Trabajador web aislado del circuito de caja; usar --once para cron/pruebas."""
import time
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from sterak_modules.authorization import refresh_web
from sterak_modules.whatsapp import run


class Command(BaseCommand):
    help = 'Actualiza permisos de Manage y procesa los mensajes autorizados de WhatsApp.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        if getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CommandError('El trabajador de WhatsApp funciona en el servidor web.')
        while True:
            close_old_connections()
            try:
                refresh_web()
                run()
            except Exception as error:
                self.stderr.write('Módulos pendientes: ' + type(error).__name__)
            close_old_connections()
            if options['once']:
                return
            time.sleep(15)
