from django import template
from django.utils.timesince import timesince

register = template.Library()


@register.filter
def hace(fecha):
    """'hace 4 horas' en lugar de 'hace 4 horas, 18 minutos'."""
    return f'hace {timesince(fecha, depth=1)}'
