"""Diagnóstico de solo lectura operativa: no cobra, no vincula ni modifica mesas."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from desktop6c.models import DesktopLink
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint


class Command(BaseCommand):
    help = 'Comprueba conectividad y permisos de esta terminal sin mostrar credenciales.'

    def handle(self, *args, **options):
        import requests
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CommandError('Ejecutar únicamente con settings_desktop.')
        link = DesktopLink.objects.first()
        device = Desktop6eDevice.objects.filter(pk=1).first()
        ck = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
        self.stdout.write('=== STERAKFOOD: DIAGNÓSTICO DE ENLACE ===')
        self.stdout.write('Vinculación local: ' + ('presente' if link else 'ausente'))
        self.stdout.write('Identidad local: ' + ('presente' if device else 'ausente'))
        if ck:
            self.stdout.write('Checkpoint: local=%s remoto=%s conflicto=%s' %
                              (ck.local_version, ck.remote_version, ck.conflict))
            edad = int((timezone.now() - ck.last_success).total_seconds()) if ck.last_success else None
            self.stdout.write('Último éxito (segundos): %s' % edad)
        else:
            self.stdout.write('Checkpoint: ausente')
        if not link or not device:
            raise CommandError('Falta vinculación o identidad; no se hicieron solicitudes.')
        try:
            base = clean_server_url(link.server_url)
            token = decrypt_token(link.token_ciphertext)
        except Exception:
            raise CommandError('No se pudo leer la vinculación cifrada local.') from None
        headers = {'Authorization': 'Bearer ' + token,
                   'X-Sterak-Device': str(device.uid),
                   'X-Sterak-Installation': str(link.web_instance_id),
                   'Accept': 'application/json'}
        permitidos = {
            'Equipo de otro restaurante o instalación no configurada.',
            'Equipo no registrado o credencial revocada.',
            'Equipo aún no incorporado al piloto de mesas.',
            'Faltan identificadores de equipo.',
        }
        for nombre, ruta in (
            ('Plano', '/desktop/api/v1/distribucion-salon/'),
            ('Mesas', '/desktop/api/v1/mesas-sync-6f12e/'),
            ('Cobros', '/desktop/api/v1/cobros-6f12f/'),
        ):
            try:
                with requests.get(base + ruta, headers=headers, timeout=(6, 35), allow_redirects=False) as r:
                    dato = r.json() if len(r.content) <= 900000 else {}
                    if not isinstance(dato, dict):
                        dato = {}
                    msg = dato.get('mensaje')
                    detalle = msg if isinstance(msg, str) and msg in permitidos else ''
                    estado = dato.get('status')
                    estado = estado if isinstance(estado, str) and estado in ('ok', 'error', 'conflicto', 'pendiente') else '-'
                    self.stdout.write('%s: HTTP %s | estado=%s%s' %
                                      (nombre, r.status_code, estado, (' | ' + detalle) if detalle else ''))
                    if nombre == 'Cobros' and r.status_code == 200:
                        self.stdout.write('  Cobros habilitados=%s directos=%s' %
                                          (dato.get('cobros_habilitados') is True, dato.get('cobros_directos') is True))
            except Exception as exc:
                self.stdout.write('%s: fallo de consulta (%s)' % (nombre, type(exc).__name__))
        self.stdout.write('Fin. No se enviaron operaciones POST ni ventas.')
