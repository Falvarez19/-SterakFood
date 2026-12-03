import time
from django.core.management.base import BaseCommand
from desktop6c.sync import run_sync


class Command(BaseCommand):
    help = 'Sincroniza cada dos minutos desde web, sin tocar ventas ni caja.'
    def handle(self, *args, **options):
        while True:
            try:
                run_sync()
            except Exception as exc:
                self.stderr.write('Fallo de sincronización: ' + str(exc)[:160])
            # STERAK_R25G8_AGENDA: independent of catalog success or failure.
            try:
                from entregas_r25.contact_client import run_agenda
                run_agenda()
            except Exception as exc:
                self.stderr.write('Agenda pendiente: ' + type(exc).__name__)
            time.sleep(120)
