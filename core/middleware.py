from .momentos import momento_para_peticion


class MomentoMiddleware:
    """Deja en request.momento el momento del día de esta página (plataforma camaleónica)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.momento = momento_para_peticion(request)
        return self.get_response(request)
