"""SterakFood 6F.12A: espejo periódico, nunca ejecuta operaciones comerciales."""
import time
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from desktop6c.reconexion import ReintentoConexion
from desktop6e.mesas_sender_6f12 import enviar_estado
from desktop6e.bidirectional_client_6f12e import sincronizar_una_vez  # SF_6F12E_PILOTO_LOOP


# SF_R9_SYNC_LOCAL_RAPIDA_0700MS
# Consulta SOLO la SQLite local. No consulta Render ni modifica ninguna mesa.
def _hay_cambios_locales_pendientes():
    from desktop6e.models import Desktop6f12SyncCheckpoint
    from pedidos.models import RespaldoMesasLocal

    from django.utils import timezone
    estado = RespaldoMesasLocal.objects.filter(pk=1).values_list(
        'version', 'modificado').first()
    punto = Desktop6f12SyncCheckpoint.objects.filter(pk=1).values_list(
        'local_version', 'inicializado', 'conflict').first()
    if not estado or not punto or punto[2]:
        return False
    version, modificado = estado
    pendiente = not punto[1] or punto[0] != version
    if not pendiente:
        return False
    # SF_R10_PAUSA_EDITANDO_1200MS: esperar a que el POS termine de guardar
    # la comanda (POST CAS del navegador) antes de iniciar una lectura remota.
    if modificado is not None:
        try:
            if (timezone.now() - modificado).total_seconds() < 1.2:
                return False
        except TypeError:
            return False
    return True


class Command(BaseCommand):
    help = 'Envío read-only de mesas locales a Render cada 15 segundos.'

    def handle(self, *args, **kwargs):
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CommandError('Exclusivo de Desktop')
        self.stdout.write('6F.12A: monitor de mesas iniciado (no envía ventas ni cobros).')
        anterior = ''
        ultimo_error = 0.0
        ultimo_exito = None
        reintento = ReintentoConexion()
        while True:
            # SF_R9_SYNC_LOCAL_RAPIDA_0700MS: detectar cambios de SQLite cada 0,7 s.
            # Sin cambios, consultar Render cada 5 s (misma carga que antes).
            piloto = bool(getattr(settings, 'STERAK_6F12E_PILOTO', False))
            intervalo = 5 if piloto else 15
            close_old_connections()
            try:
                revisar_remoto = (not piloto or ultimo_exito is None or
                    time.monotonic() - ultimo_exito >= 5 or
                    _hay_cambios_locales_pendientes())
                if revisar_remoto:
                    estado = sincronizar_una_vez() if piloto else enviar_estado()
                    if estado != anterior and not estado.startswith('Estado de mesas sincronizado'):
                        self.stdout.write('6F.12A: ' + estado)
                    anterior = estado
                    if piloto:
                        ultimo_exito = time.monotonic()
                if piloto:
                    intervalo = 0.7  # Solo lectura local; el HTTP no se repite sin cambios.
                intervalo = reintento.intervalo(True, intervalo)
            except (ValueError, requests.RequestException, RuntimeError) as exc:
                ultimo_exito = None  # La próxima consulta debe volver a intentar el enlace.
                intervalo = reintento.intervalo(False, intervalo)
                # Registrar sin exponer token, URL ni contenido de comandas.
                if time.monotonic() - ultimo_error >= 120:
                    self.stderr.write('6F.12A: conexión pendiente (' + exc.__class__.__name__ + ').')
                    ultimo_error = time.monotonic()
            except Exception as exc:
                intervalo = 30  # Error inesperado: bajar la frecuencia.
                if time.monotonic() - ultimo_error >= 120:
                    self.stderr.write('6F.12A: error local (' + exc.__class__.__name__ + ').')
                    ultimo_error = time.monotonic()
            finally:
                close_old_connections()
            time.sleep(intervalo)
