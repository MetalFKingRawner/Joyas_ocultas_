"""Estadísticas del perfil: qué mood le mueve, sus lugares favoritos y su actividad reciente."""
from datetime import timedelta

from django.db.models import Count, Max

from locales.models import Local, Mood
from visitas.models import Resena, Visita


def moods_de(user, limite=3):
    """Los moods de los lugares que más visita (cada visita cuenta para todos los moods del local)."""
    filas = (
        Visita.objects.filter(usuario=user, local__moods__isnull=False)
        .values('local__moods')
        .annotate(n=Count('id'))
        .order_by('-n', 'local__moods')[:limite]
    )
    filas = list(filas)
    moods = Mood.objects.in_bulk([f['local__moods'] for f in filas])
    maximo = filas[0]['n'] if filas else 0
    return [
        {'mood': moods[f['local__moods']], 'visitas': f['n'], 'porcentaje': round(f['n'] * 100 / maximo)}
        for f in filas
    ]


def top_lugares_de(user, limite=3):
    filas = list(
        Visita.objects.filter(usuario=user)
        .values('local')
        .annotate(n=Count('id'), ultima=Max('fecha_hora'))
        .order_by('-n', '-ultima')[:limite]
    )
    locales = Local.objects.select_related('gema_principal').prefetch_related('fotos').in_bulk(
        [f['local'] for f in filas]
    )
    return [{'local': locales[f['local']], 'visitas': f['n'], 'ultima': f['ultima']} for f in filas]


def actividad_de(user, limite=6):
    """Visitas y reseñas mezcladas por fecha. Una visita que dio gema se muestra como gema."""
    gemas = {
        g.local_id: g for g in user.gemas.select_related('tipo_gema')
    }
    eventos = []
    for v in Visita.objects.filter(usuario=user).select_related('local').order_by('-fecha_hora')[:limite]:
        g = gemas.get(v.local_id)
        dio_gema = g is not None and abs(g.fecha_obtenida - v.fecha_hora) < timedelta(minutes=2)
        eventos.append({
            'tipo': 'gema' if dio_gema else 'visita',
            'fecha': v.fecha_hora,
            'local': v.local,
            'gema': g.tipo_gema if dio_gema else None,
        })
    for r in Resena.objects.filter(usuario=user).select_related('local').order_by('-fecha_creacion')[:limite]:
        eventos.append({'tipo': 'resena', 'fecha': r.fecha_creacion, 'local': r.local, 'calificacion': r.calificacion})
    eventos.sort(key=lambda e: e['fecha'], reverse=True)
    return eventos[:limite]


def gema_favorita_de(gemas):
    """El tipo de gema que más tiene (para el aro del avatar), o None."""
    conteo = {}
    for g in gemas:
        conteo.setdefault(g.tipo_gema_id, [g.tipo_gema, 0])[1] += 1
    if not conteo:
        return None
    return max(conteo.values(), key=lambda par: par[1])[0]
