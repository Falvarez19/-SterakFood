"""Primera puesta en marcha: usuario propietario y PIN separados por PC."""
import json
import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Crea dueño y PIN locales si aún no existen. Nunca toca Render.'

    def handle(self, *args, **kwargs):
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise RuntimeError('Este comando solo funciona con settings_desktop.')
        config = settings.DATA_DIR / 'config.json'
        if not config.exists():
            pin = str(secrets.randbelow(90000000) + 10000000)
            valores = {'panel_pin': pin}
            if (settings.PROJECT_ROOT / 'DESKTOP_MESAS_COMPARTIDAS').is_file():
                valores['mesas_bidireccionales_piloto'] = True
            with config.open('x', encoding='utf-8') as handle:
                json.dump(valores, handle)
            try:
                config.chmod(0o600)
            except OSError:
                pass
            self.stdout.write(self.style.WARNING('PIN inicial del POS (guardalo): ' + pin))
        if (settings.PROJECT_ROOT / 'DESKTOP_ENVIO_AUTOMATICO').is_file():
            from desktop6e.models import Desktop6eSettings
            Desktop6eSettings.objects.update_or_create(pk=1, defaults={'enviar_automaticamente': True})
        elif getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False):
            from desktop6e.models import Desktop6eSettings
            Desktop6eSettings.objects.get_or_create(pk=1, defaults={'enviar_automaticamente': True})
        User = get_user_model()
        if not getattr(settings, 'DESKTOP_INSTALL_NAME', '') and not User.objects.filter(is_superuser=True).exists():
            password = secrets.token_urlsafe(18)
            User.objects.create_superuser(username='propietario', email='', password=password)
            self.stdout.write(self.style.WARNING('Usuario de vinculación: propietario'))
            self.stdout.write(self.style.WARNING('Clave inicial de vinculación (guardala): ' + password))
        self.stdout.write('Carpeta de datos locales: ' + str(settings.DATA_DIR))
