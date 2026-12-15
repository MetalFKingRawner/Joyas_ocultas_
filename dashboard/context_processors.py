def cuenta_de_negocio(request):
    """`tiene_negocio` para el menú: perezoso, solo consulta si la plantilla lo usa."""
    if not request.user.is_authenticated or request.headers.get('HX-Request'):
        return {}

    def tiene_negocio():
        if not hasattr(request, '_tiene_negocio'):
            request._tiene_negocio = request.user.accesos_negocio.exists()
        return request._tiene_negocio

    return {'tiene_negocio': tiene_negocio}
