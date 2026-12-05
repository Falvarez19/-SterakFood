from django import template
from entregas_r25.service import fee
register=template.Library()
@register.simple_tag
def sf_delivery_fee():
    value=fee()
    return '' if value is None else format(value,'f')
# R25G4_PAGOS
@register.simple_tag
def sf_pagos():
    from entregas_r25.pagos import disponibles, preferencias
    return {**disponibles(),'mostrar_modo':preferencias().mostrar_modo}
