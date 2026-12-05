"""Preferences for new public orders only; never change existing payments."""
import os
from django.db import models
from .models import PreferenciasPago, AjustesTicketEfectivo


def preferencias():
    return PreferenciasPago.objects.filter(pk=1).first() or PreferenciasPago(pk=1)


def mp_configurado():
    # R25G6B_MP: same availability check as checkout and webhook.
    from .mp_credenciales import credenciales_checkout
    return credenciales_checkout() is not None


def disponibles():
    p=preferencias()
    return {'mercadopago': p.mercadopago and mp_configurado(), 'efectivo': p.efectivo, 'nave': False}


def permitido(medio):
    return disponibles().get(medio,False)


def descuento_ticket_activo():
    """Solo la oferta de efectivo en el control de mesa sin cobrar."""
    return AjustesTicketEfectivo.objects.filter(pk=1, activo=True).exists()
