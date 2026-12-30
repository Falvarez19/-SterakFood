"""Delivery metadata and local, staff-only customer directory."""
import os
import re
from decimal import Decimal
from .models import Contacto, Entrega, PreferenciasEntrega


def phone_key(value):
    if not isinstance(value, str) or len(value)>32 or not re.fullmatch(r'[+0-9 ().-]+', value, re.ASCII):
        raise ValueError('Ingresá un teléfono válido con código de área.')
    n = re.sub(r'\D', '', value, flags=re.ASCII)
    if n.startswith('0054') and len(n) in (14,15):
        n=n[4:]
    elif n.startswith('54') and len(n) in (12,13):
        n=n[2:]
    if len(n)==11 and n.startswith('9'):
        n=n[1:]
    if len(n)==11 and n.startswith('0'):
        n=n[1:]
    if len(n)!=10 or n.startswith('0'):
        raise ValueError('Ingresá 10 dígitos con código de área, sin 0 ni 15.')
    return n


def clean(value, limit, required=False):
    if not isinstance(value, str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError('Revisá los datos de entrega.')
    value=value.strip()
    if required and not value:
        raise ValueError('Completá los datos de entrega.')
    return value


def preferencias_entrega():
    # Las instalaciones anteriores conservan su configuración hasta el primer guardado.
    saved = PreferenciasEntrega.objects.filter(pk=1).first()
    if saved is not None:
        return saved
    return PreferenciasEntrega(pk=1, retiro=True, domicilio=os.environ.get('SF_DELIVERY_ENABLED', '').strip() == '1')


def fee():
    return Decimal('0.00') if preferencias_entrega().domicilio else None


def validate(data, mode, *, public=False):
    if mode not in ('retiro','domicilio'): raise ValueError('Elegí retiro o envío a domicilio.')
    if public and mode == 'retiro' and not preferencias_entrega().retiro:
        raise ValueError('El retiro en mostrador no está habilitado.')
    address=clean(data.get('direccion',''),240,mode=='domicilio') if mode=='domicilio' else ''
    apt=clean(data.get('piso_depto',''),40) if mode=='domicilio' else ''
    amount=fee() if mode=='domicilio' else Decimal('0.00')
    if public and amount is None: raise ValueError('El envío a domicilio no está habilitado.')
    return dict(modalidad=mode,direccion=address,piso_depto=apt,envio=amount or Decimal('0.00'))


def save_order(pedido, info, *, remember=False):
    Entrega.objects.create(pedido=pedido, **info)
    if not remember or not pedido.telefono_cliente: return
    key=phone_key(pedido.telefono_cliente)
    contact, _=Contacto.objects.select_for_update().get_or_create(telefono=key, defaults={'nombre':pedido.nombre_cliente})
    contact.nombre=pedido.nombre_cliente
    # A pickup should not erase a previous delivery address.
    if info['modalidad']=='domicilio':
        contact.direccion=info['direccion'];contact.piso_depto=info['piso_depto']
    contact.save()
