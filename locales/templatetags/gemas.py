from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def imagen_gema(context, tipo):
    """Ruta estática de la ilustración de un tipo de gema (la de su logro "<Gema> encontrada"), o ''.

    Se consulta una vez por página y se guarda en el contexto del render.
    """
    cache = context.render_context.get('imagenes_gema')
    if cache is None:
        from logros.models import Logro
        from logros.presentacion import imagen_de
        cache = {
            l.parametros.get('gema'): imagen_de(l.slug) for l in Logro.objects.filter(regla='gema_tipo')
        }
        context.render_context['imagenes_gema'] = cache
    return cache.get(getattr(tipo, 'nombre', None)) or ''
