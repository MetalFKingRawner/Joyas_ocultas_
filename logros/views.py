from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import LogroUsuario
from .presentacion import pendientes_de


def _ids(texto):
    return [int(x) for x in (texto or '').split(',') if x.strip().isdigit()]


def _entero(texto, defecto):
    texto = (texto or '').strip()
    return min(int(texto), 99) if texto.isdigit() else defecto


@login_required
@require_POST
def marcar_vistos(request):
    """Marca como vistos los logros `ids` (solo los del propio usuario).

    Si llega `resto`, devuelve la hoja del siguiente logro; si no, no devuelve nada y la hoja desaparece.
    `posicion` y `total` solo sirven para el contador "2 de 3" de la hoja.
    """
    LogroUsuario.objects.filter(usuario=request.user, pk__in=_ids(request.POST.get('ids'))).update(visto=True)

    resto = set(_ids(request.POST.get('resto')))
    if not resto:
        return HttpResponse('')
    items = [i for i in pendientes_de(request.user) if i['pk'] in resto]
    if not items:
        return HttpResponse('')
    posicion = _entero(request.POST.get('posicion'), 1) + 1
    total = max(_entero(request.POST.get('total'), 0), posicion + len(items) - 1)
    hoja = {'item': items[0], 'resto': items[1:], 'posicion': posicion, 'total': total}
    return render(request, 'logros/_hoja.html', {'logros_hoja': hoja})
