import json

from django.db.models import Q
from django.utils import timezone

from .evaluadores import EVALUADORES
from .models import Logro, LogroUsuario


def logros_vigentes():
    """Logros activos y dentro de su ventana de fechas."""
    ahora = timezone.now()
    return Logro.objects.filter(activo=True).filter(
        Q(inicio__isnull=True) | Q(inicio__lte=ahora),
        Q(fin__isnull=True) | Q(fin__gte=ahora),
    )


def evaluar_logros(usuario, evento=None):
    """Reevalúa los logros del usuario y devuelve los que se desbloquearon o subieron de nivel.

    - Solo sube: el progreso y el nivel nunca bajan.
    - Es idempotente: llamarla dos veces seguidas no repite desbloqueos.
    - Con `evento` solo se revisan las reglas que dependen de ese evento.
    - Llamarla dentro de la misma transacción que registra el hecho (visita, reseña).

    Cada elemento devuelto es un LogroUsuario con `nivel_anterior` añadido.
    """
    ahora = timezone.now()
    logros = logros_vigentes()
    existentes = {
        lu.logro_id: lu for lu in LogroUsuario.objects.filter(usuario=usuario)
    }
    progresos = {}
    cambios = []

    for logro in logros:
        ev = EVALUADORES.get(logro.regla)
        if ev is None or (evento is not None and evento not in ev.eventos):
            continue

        clave = (logro.regla, json.dumps(logro.parametros, sort_keys=True))
        if clave not in progresos:
            progresos[clave] = ev.funcion(usuario, logro.parametros)
        progreso = progresos[clave]
        nivel = logro.nivel_para(progreso)

        lu = existentes.get(logro.id)
        if lu is None:
            if progreso == 0:
                continue
            lu, creado = LogroUsuario.objects.get_or_create(usuario=usuario, logro=logro)
            if not creado:
                existentes[logro.id] = lu
        anterior = lu.nivel
        nuevo_progreso = max(lu.progreso, progreso)
        nuevo_nivel = max(anterior, nivel)
        if nuevo_progreso == lu.progreso and nuevo_nivel == anterior:
            continue

        lu.progreso = nuevo_progreso
        lu.nivel = nuevo_nivel
        campos = ['progreso', 'nivel', 'fecha_actualizacion']
        if nuevo_nivel > anterior:
            lu.visto = False
            campos.append('visto')
            if anterior == 0:
                lu.fecha_desbloqueo = ahora
                campos.append('fecha_desbloqueo')
        lu.save(update_fields=campos)

        if nuevo_nivel > anterior:
            lu.logro = logro
            lu.nivel_anterior = anterior
            cambios.append(lu)

    return cambios
