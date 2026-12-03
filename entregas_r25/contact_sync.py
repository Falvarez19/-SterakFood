"""Bounded customer-only replication. Never imports payment or sales records."""
from django.db import transaction
from .models import Contacto
from .service import phone_key, clean

MAX_CONTACTS = 2000
FIELDS = ('nombre', 'direccion', 'piso_depto')


def validate_key(key):
    if not isinstance(key, str) or phone_key(key) != key:
        raise ValueError('Teléfono no normalizado')
    return key


def validate_value(value):
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise ValueError('Registro inválido')
    cleaned = {field: clean(value[field], limit, field == 'nombre')
               for field, limit in zip(FIELDS, (100, 240, 40))}
    if cleaned != value or (value['piso_depto'] and not value['direccion']):
        raise ValueError('Registro inválido')
    return cleaned


def value_of(row):
    if row is None:
        return None
    return validate_value({field: getattr(row, field) for field in FIELDS})


def snapshot():
    rows = list(Contacto.objects.order_by('pk')[:MAX_CONTACTS + 1])
    if len(rows) > MAX_CONTACTS:
        raise ValueError('Límite del piloto excedido')
    return {validate_key(row.pk): value_of(row) for row in rows}


def replace(key, expected, value):
    """Called inside transaction and server table lock (or local SQLite CAS)."""
    validate_key(key)
    validate_value(value)
    row = Contacto.objects.select_for_update().filter(pk=key).first()
    current = value_of(row)
    if current == value:
        return True  # retry of an identical accepted write
    if current != expected:
        return False
    if row is None:
        if Contacto.objects.count() >= MAX_CONTACTS:
            raise ValueError('Límite del piloto excedido')
        Contacto.objects.create(telefono=key, **value)
    else:
        for field in FIELDS:
            setattr(row, field, value[field])
        row.save(update_fields=[*FIELDS, 'actualizado'])
    return True
