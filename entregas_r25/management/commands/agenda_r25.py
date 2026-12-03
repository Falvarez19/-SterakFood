from collections import Counter
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from catalogo_r25.client import link_current
from entregas_r25.models import Contacto, ContactSyncControl, ContactSyncBase
from entregas_r25.contact_client import ContactRemote, inspect, run_agenda


class Command(BaseCommand):
    help = 'Agenda R25: diagnóstico sin datos personales y activación explícita por equipo.'
    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        for option in ('status', 'plan', 'enable', 'pause', 'sync'):
            group.add_argument('--' + option, action='store_true')

    def handle(self, *args, **options):
        if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise CommandError('Solo Desktop')
        control = ContactSyncControl.objects.filter(pk=1).first()
        if options['status']:
            self.stdout.write(f'Activa: {bool(control and control.enabled)} | Clientes locales: {Contacto.objects.count()}')
            self.stdout.write(f'Conflictos registrados: {ContactSyncBase.objects.filter(conflict=True).count()}')
            if control:
                self.stdout.write('Último resultado: ' + control.last_result)
            return
        if options['pause']:
            ContactSyncControl.objects.filter(pk=1).update(enabled=False)
            self.stdout.write('Agenda pausada; no se modificaron clientes.')
            return
        try:
            link = link_current()
            if ((control and control.installation != link.web_instance_id) or ContactSyncBase.objects.exclude(installation=link.web_instance_id).exists()):
                raise ValueError('No reutilizar agenda de otro negocio')
            if options['plan'] or options['enable']:
                counts = Counter(row[3] for row in inspect(ContactRemote(link), link.web_instance_id))
                self.stdout.write('Plan: ' + ', '.join(f'{k}={v}' for k,v in sorted(counts.items())))
                if options['enable']:
                    ContactSyncControl.objects.update_or_create(pk=1, defaults={'enabled': True, 'installation': link.web_instance_id})
                    self.stdout.write('Activada. Usá --sync o el ciclo periódico Desktop.')
                return
            if not control or not control.enabled:
                raise ValueError('Agenda pausada')
            result = run_agenda()
            if result is None:
                raise ValueError('Sincronización no completada; consultar --status')
            self.stdout.write('Resultado: ' + ', '.join(f'{k}={v}' for k,v in sorted(result.items())))
        except Exception as exc:
            raise CommandError('Operación no completada (' + type(exc).__name__ + '); consultá --status, autorización y vinculación.') from None
