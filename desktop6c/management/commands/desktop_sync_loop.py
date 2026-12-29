import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from desktop6c.models import DesktopLink
from desktop6c.reconexion import ReintentoConexion
from desktop6c.operativa import actualizar_operativa
from desktop6c.sync import run_sync
from pedidos.salon_layout import escritorio_con_plano_central, plano_del_servidor


class Command(BaseCommand):
    help = 'Sincroniza cada dos minutos desde web, sin tocar ventas ni caja.'
    def handle(self, *args, **options):
        reintento = ReintentoConexion()
        while True:
            correcto = True
            close_old_connections()
            try:
                conflictos = actualizar_operativa()
                if conflictos:
                    self.stderr.write(f'Personal pendiente de conciliación: {conflictos}.')
            except Exception as exc:
                correcto = False
                self.stderr.write('Configuración pendiente: ' + type(exc).__name__)
            try:
                from desktop6e.cuentas_sync import actualizar_cuentas
                actualizar_cuentas()
            except Exception as exc:
                correcto = False
                self.stderr.write('Cuentas pendientes: ' + type(exc).__name__)
            try:
                if escritorio_con_plano_central():
                    correcto = bool(plano_del_servidor()) and correcto
            except Exception as exc:
                correcto = False
                self.stderr.write('Plano pendiente: ' + type(exc).__name__)
            try:
                correcto = bool(run_sync()) and correcto
            except Exception as exc:
                correcto = False
                self.stderr.write('Fallo de sincronización: ' + str(exc)[:160])
            # STERAK_R25G8_AGENDA: independent of catalog success or failure.
            try:
                from entregas_r25.contact_client import run_agenda
                run_agenda()
            except Exception as exc:
                self.stderr.write('Agenda pendiente: ' + type(exc).__name__)
            try:
                from sterak_modules.stock_sync import sync_desktop
                sync_desktop()
            except Exception as exc:
                self.stderr.write('Stock pendiente: ' + type(exc).__name__)
            close_old_connections()
            vinculado = DesktopLink.objects.exists()
            time.sleep(reintento.intervalo(correcto or not vinculado, 120 if vinculado else 5))
