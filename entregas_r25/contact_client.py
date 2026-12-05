"""Opt-in desktop agenda sync. Conflicts and deletions stop automatic writes."""
import json
from collections import Counter
from pathlib import Path
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from desktop6c.locking import sync_lock
from catalogo_r25.client import Remote, link_current
from .models import Contacto, ContactSyncControl, ContactSyncBase
from .contact_sync import snapshot, replace, validate_key, validate_value, MAX_CONTACTS
from .contact_decision import decide, digest


class ContactRemote(Remote):
    def __init__(self, link):
        super().__init__(link)
        self.base = self.base.removesuffix('catalogo-r25/') + 'contactos-r25/'

    def exchange(self, body):
        data = json.loads(self.request('POST', self.base, 8 * 1024 * 1024, json=body))
        if not isinstance(data, dict) or data.get('schema') != 1 or data.get('installation') != str(self.link.web_instance_id):
            raise ValueError('Respuesta incompatible o de otro negocio')
        return data

    def rows(self):
        rows = self.exchange({'schema': 1, 'action': 'snapshot'}).get('rows')
        if not isinstance(rows, dict) or len(rows) > MAX_CONTACTS:
            raise ValueError('Agenda remota inválida')
        return {validate_key(k): validate_value(v) for k, v in rows.items()}

    def put(self, key, expected, value):
        result = self.exchange({'schema': 1, 'action': 'put', 'phone': key, 'expected': expected, 'value': value})
        if result.get('accepted') is not True:
            raise ValueError('Acuse inválido')


def inspect(remote, installation):
    local, central = snapshot(), remote.rows()
    bases = {key: (base, conflict) for key, base, conflict in ContactSyncBase.objects.filter(installation=installation).values_list('telefono', 'digest', 'conflict')}
    keys = sorted(set(local) | set(central) | set(bases))
    if len(keys) > MAX_CONTACTS:
        raise ValueError('Límite de agenda piloto excedido')
    return [(k, local.get(k), central.get(k), 'conflict' if bases.get(k, (None, False))[1] and local.get(k) != central.get(k) else decide(local.get(k), central.get(k), bases.get(k, (None, False))[0])) for k in keys]


def baseline(installation, key, value, conflict=False):
    defaults = {'conflict': conflict}
    if not conflict:
        defaults['digest'] = digest(value)
    ContactSyncBase.objects.update_or_create(installation=installation, telefono=key, defaults=defaults)


def cycle(remote, installation):
    counts = Counter()
    for key, local, central, action in inspect(remote, installation):
        if action == 'conflict':
            baseline(installation, key, None, True)
        elif action == 'push':
            # Do not hold a SQLite write transaction over network IO.
            # Remote CAS protects concurrent Web writes; subsequent local edits
            # remain local and are reconciled against the accepted value next cycle.
            from .contact_sync import value_of
            if value_of(Contacto.objects.filter(pk=key).first()) != local:
                counts['retry'] += 1
                continue
            remote.put(key, central, local)
            baseline(installation, key, local)
        elif action == 'pull':
            with transaction.atomic():
                if not replace(key, local, central):
                    counts['retry'] += 1
                    continue
                baseline(installation, key, central)
        else:
            # If both records are gone retain old hash (deletion is not propagated).
            if local is not None:
                baseline(installation, key, local)
        counts[action] += 1
    return counts


def run_agenda():
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return None
    control = ContactSyncControl.objects.filter(pk=1, enabled=True).first()
    if not control:
        return None
    try:
        link = link_current()
        if control.installation != link.web_instance_id:
            raise ValueError('Vinculación distinta')
        with sync_lock(Path(settings.DATA_DIR) / 'agenda_r25') as locked:
            if not locked:
                return None
            counts = cycle(ContactRemote(link), control.installation)
            control.last_result = ', '.join(f'{k}={v}' for k,v in sorted(counts.items())) or 'Agenda vacía'
            control.last_run = timezone.now()
            control.save(update_fields=['last_result', 'last_run'])
            return counts
    except Exception as exc:
        # Do not log URLs, names, phone numbers, addresses, credentials or raw responses.
        control.last_result = 'Pendiente: ' + type(exc).__name__
        control.save(update_fields=['last_result'])
        return None
