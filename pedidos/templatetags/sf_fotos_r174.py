from django import template
from pedidos.fotos_r174 import foto_url
register = template.Library()

@register.filter
def foto_320(image):
    return foto_url(image, 320)

@register.filter
def foto_800(image):
    return foto_url(image, 800)
