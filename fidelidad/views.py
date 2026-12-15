from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .models import TarjetaFidelidad, canjear_recompensa


@login_required
@require_POST
def canjear(request, tarjeta_id):
    tarjeta = get_object_or_404(TarjetaFidelidad.objects.select_related('local'), id=tarjeta_id)

    with transaction.atomic():
        canje = canjear_recompensa(request.user, tarjeta, clave=request.POST.get('clave') or None)

    if canje:
        messages.success(request, f'¡Canjeaste tu recompensa en {tarjeta.local.nombre}: {canje.recompensa}! Muéstrale este mensaje a quien te atiende.')
    else:
        messages.info(request, 'Esa recompensa ya se canjeó o aún no tienes las visitas para ella.')

    return redirect('locales:detalle', slug=tarjeta.local.slug)
