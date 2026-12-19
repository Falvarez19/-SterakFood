"""Complete the activation of a centrally licensed local Desktop."""
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from desktop6c.actualizaciones import CREDENCIAL_NOMBRE, leer_credencial
from desktop6c.models import DesktopLink
from desktop6c.pairing_6f12 import _hay_cuentas_locales, _normalizar_codigo, canjear_vinculo_remoto
from desktop6c.security import clean_server_url


class Command(BaseCommand):
    def handle(self, *args, **options):
        if not settings.STERAK_DESKTOP_MODE:
            raise CommandError("Esta operación solo se ejecuta en Desktop.")
        root = settings.PROJECT_ROOT
        marker = root / "DESKTOP_MANAGED_PROFILE.json"
        if not marker.is_file():
            return
        profile = json.loads(marker.read_text(encoding="utf-8"))
        url = clean_server_url(profile["url"])
        existing = DesktopLink.objects.first()
        if existing and clean_server_url(existing.server_url) != url:
            raise CommandError("La caja contiene un vínculo a otro negocio.")
        ready = settings.DATA_DIR / "managed-initial-sync"
        if existing and existing.last_sync_at and ready.is_file():
            return
        try:
            if not existing:
                if _hay_cuentas_locales():
                    raise CommandError("Hay operaciones locales sin vínculo. Se conservaron para su migración.")
                from sterak_agent import UpdateClient

                configuration = json.loads((root / "DESKTOP_UPDATE_CONFIG.json").read_text(encoding="utf-8"))
                client = UpdateClient(configuration["origen"], **leer_credencial(settings.DATA_DIR / CREDENCIAL_NOMBRE))
                response = client.desktop_profile(pair=True)
                if response["profile"] != profile:
                    raise CommandError("El perfil autorizado cambió.")
                origin, instance, encrypted = canjear_vinculo_remoto(url, _normalizar_codigo(response["code"]))
                with transaction.atomic():
                    if DesktopLink.objects.exists():
                        raise CommandError("La caja ya fue vinculada.")
                    DesktopLink.objects.create(server_url=origin, web_instance_id=instance, token_ciphertext=encrypted)

            from desktop6c.sync import run_sync
            from desktop6c.operativa import actualizar_operativa
            if not run_sync():
                raise CommandError("No se pudo descargar el catálogo inicial.")
            actualizar_operativa()
            ready.touch()
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError("No se pudo completar el vínculo inicial. Verificá internet y la licencia.") from exc
