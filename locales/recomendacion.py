"""Tu joya de hoy (etapa 1): una recomendación con razones claras, sin aprendizaje automático.

Cada local suma puntos por motivos que se le pueden decir al explorador ("Está abierto
ahora", "Te falta su gema Zafiro"...). Lo que no se explica no pesa mucho: la calificación
y la rotación diaria solo desempatan.

- Estable todo el día: la "rotación" sale de un número fijo por día, explorador y local,
  así que recargar la página no cambia la joya; "Otra opción" avanza en la lista.
- Rotación justa: ese número cambia cada día, para que todos los locales tengan su turno.
- Sin seguimiento: no se guarda nada de lo que hace el explorador. La distancia la mide
  el navegador (static/js/joya_hoy.js); la ubicación nunca llega al servidor.
"""
import hashlib

from django.db.models import Avg, Count, Prefetch
from django.utils import timezone

from fidelidad.models import ProgresoFidelidad
from visitas.models import Visita
from .models import FotoLocal, Local

CUANTAS = 8  # opciones que se mandan a la página (la 1.ª se ve; "Otra opción" muestra las demás)

PUNTOS = {
    'abierto': 30,
    'cerrado': -25,
    'gema_faltante': 22,
    'premio_cerca': 20,
    'sin_visitar': 15,
    'ya_visitado': -12,
    'mood_favorito': 15,
    'mood_momento': 14,
    'quiero_ir': 12,
    'bien_calificado': 8,
    'rotacion_max': 10,
}
FALTAN_PARA_PREMIO = 2  # "cerca de un premio": a lo mucho 2 visitas


def _rotacion(semilla, local_pk):
    """Número de 0 a 1, fijo para el mismo día, explorador y local."""
    h = hashlib.sha256(f'{semilla}:{local_pk}'.encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


def _lista_humana(nombres):
    nombres = list(nombres)
    if len(nombres) <= 1:
        return ''.join(nombres)
    return ', '.join(nombres[:-1]) + ' y ' + nombres[-1]


def joyas_de_hoy(user, momento, cuantas=CUANTAS, ahora=None):
    """Lista ordenada de {'local', 'foto', 'razones', 'puntos', 'abierto_ahora', ...}."""
    ahora = ahora or timezone.localtime()
    hora = ahora.time()
    locales = list(
        Local.objects.filter(activo=True)
        .select_related('gema_principal')
        .prefetch_related('moods', Prefetch('fotos', queryset=FotoLocal.objects.order_by('-es_portada', 'orden')))
        .annotate(promedio=Avg('resenas__calificacion'), num_resenas=Count('resenas', distinct=True))
    )
    if not locales:
        return []

    sesion = user.is_authenticated
    visitados, tipos_mios, quiero_ir, premios, mood_fav = set(), set(), set(), {}, None
    if sesion:
        visitados = set(Visita.objects.filter(usuario=user).values_list('local_id', flat=True))
        tipos_mios = set(user.gemas.values_list('tipo_gema_id', flat=True))
        quiero_ir = set(user.quiero_ir.filter(fecha_cumplido__isnull=True).values_list('local_id', flat=True))
        mood_fav = user.perfilusuario.mood_favorito
        for p in (ProgresoFidelidad.objects.filter(usuario=user, tarjeta__activa=True, completada=False)
                  .select_related('tarjeta')):
            siguiente = p.estado()['siguiente']
            if siguiente and 0 < siguiente['faltan'] <= FALTAN_PARA_PREMIO:
                premios[p.tarjeta.local_id] = siguiente
    moods_momento = momento['moods']
    semilla = f"{ahora.date().isoformat()}:{user.pk if sesion else 'visitante'}"

    resultado = []
    for local in locales:
        puntos, razones = 0.0, []
        abierto = local.abierto_a(hora)
        moods = list(local.moods.all())
        slugs = {m.slug for m in moods}

        if abierto:
            puntos += PUNTOS['abierto']
            razones.append(('clock', f"Está abierto ahora (cierra {_hora(local.horario_cierre)})"))
        else:
            puntos += PUNTOS['cerrado']

        if local.pk in premios:
            n = premios[local.pk]
            faltan = n['faltan']
            puntos += PUNTOS['premio_cerca']
            razones.append(('gift', f"Te falta{'n' if faltan > 1 else ''} {faltan} visita{'s' if faltan > 1 else ''} para tu premio: {n['recompensa']}"))

        if sesion and local.gema_principal_id not in tipos_mios:
            puntos += PUNTOS['gema_faltante']
            razones.append(('diamond', f"Te falta su gema {local.gema_principal.nombre}"))

        if local.pk in quiero_ir:
            puntos += PUNTOS['quiero_ir']
            razones.append(('bookmark', 'Está en tu lista «Quiero ir»'))

        if sesion:
            if local.pk in visitados:
                puntos += PUNTOS['ya_visitado']
            else:
                puntos += PUNTOS['sin_visitar']
                if local.gema_principal_id in tipos_mios:  # si le falta la gema, ya se dijo
                    razones.append(('compass', 'Aún no la descubres'))

        if mood_fav and mood_fav.slug in slugs:
            puntos += PUNTOS['mood_favorito']
            razones.append(('heart', f"Va con tu mood favorito: {mood_fav.nombre}"))

        del_momento = [m for slug in moods_momento for m in moods if m.slug == slug]
        if del_momento:
            # Un mood del momento ya mencionado como favorito no se repite.
            del_momento = [m for m in del_momento if not (mood_fav and m.pk == mood_fav.pk)]
        if del_momento:
            puntos += PUNTOS['mood_momento']
            razones.append(('sparkles', f"Ideal para esta {momento['nombre'].lower()}: {_lista_humana(m.nombre for m in del_momento[:2])}"))

        if local.promedio and local.promedio >= 4.5 and local.num_resenas >= 2:
            puntos += PUNTOS['bien_calificado']
            razones.append(('star', f"Muy bien calificada ({local.promedio:.1f} ★)"))

        puntos += _rotacion(semilla, local.pk) * PUNTOS['rotacion_max']
        resultado.append({
            'local': local,
            'foto': next(iter(local.fotos.all()), None),
            'abierto_ahora': abierto,
            'razones': razones[:3],
            'puntos': round(puntos, 2),
            'quiero_ir': local.pk in quiero_ir,
            'visitada': local.pk in visitados,
        })

    resultado.sort(key=lambda r: -r['puntos'])
    for r in resultado:
        if not r['razones']:
            r['razones'] = [('map-pin-heart', 'Una joya con alma que vale la pena conocer')]
    return resultado[:cuantas]


def _hora(t):
    """'8:00 p. m.' (como el filtro |time:"g:i a" de las plantillas)."""
    h = t.hour % 12 or 12
    return f"{h}:{t.minute:02d} {'a. m.' if t.hour < 12 else 'p. m.'}"
