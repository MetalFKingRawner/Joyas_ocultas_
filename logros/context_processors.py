from .presentacion import pendientes_de


def logros_pendientes(request):
    """Logros sin ver para el punto del menú y la hoja de desbloqueo.

    Los valores son perezosos: solo se consultan si la plantilla los usa, y se omiten en las
    respuestas parciales de HTMX (no pintan encabezado ni hoja).
    """
    if not request.user.is_authenticated or request.headers.get('HX-Request'):
        return {}

    def cargar():
        if not hasattr(request, '_logros_pendientes'):
            request._logros_pendientes = pendientes_de(request.user)
        return request._logros_pendientes

    def hoja():
        items = cargar()
        if not items:
            return None
        mostrados = items[:3]
        return {'item': mostrados[0], 'resto': mostrados[1:], 'posicion': 1, 'total': len(mostrados)}

    return {'logros_sin_ver_total': lambda: len(cargar()), 'logros_hoja': hoja}
