from uuid import uuid4
from django import template

register = template.Library()


@register.simple_tag
def stock_uid():
    return str(uuid4())
