from .momentos import momento_para_peticion


def momento(request):
    """El momento del día para las plantillas: {{ momento.clave }}, {{ momento.saludo }}…"""
    return {'momento': getattr(request, 'momento', None) or momento_para_peticion(request)}
