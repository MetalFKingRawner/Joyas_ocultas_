"""Datos listos para pintar insignias: colores, cortes de gema, estados y avance."""
from functools import lru_cache

from django.contrib.staticfiles import finders
from django.utils import timezone

from .models import Logro, LogroUsuario

FAMILIA_COLOR = {
    'primeros_pasos': '#FFBF00',
    'gemas': '#C41E3A',
    'exploracion': '#00A86B',
    'comunidad': '#9966CC',
    'constancia': '#0F52BA',
    'secretos': '#6b5b4b',
    'temporada': '#C41E3A',
}
COLOR_BLOQUEADA = '#b9b0a3'
RAREZA_ORDEN = {'comun': 0, 'poco_comun': 1, 'raro': 2, 'epico': 3}
CORTES = ['bruto', 'tallado', 'pulido', 'brillante']
# Plantillas del Explorador: una por rareza; el Destello (común) cambia de pose según la familia.
# El retardo sincroniza la entrada de la insignia con la coreografía del video (segundos).
RETARDO_INSIGNIA = {'destello': 0.25, 'hallazgo': 1.9, 'fanfarria': 1.0, 'coronacion': 1.25}
POSES_DESTELLO = {'gemas': 'gemas', 'exploracion': 'exploracion', 'comunidad': 'comunidad'}
CIRCUNFERENCIA = 358.1  # 2 * pi * 57, el radio del anillo de avance del SVG


@lru_cache(maxsize=None)
def imagen_de(slug):
    """Ruta estática de la ilustración propia del logro (static/logros/<slug>.webp), o None si aún no existe."""
    ruta = f'logros/{slug}.webp'
    return ruta if finders.find(ruta) else None


def colores_de_gemas():
    from locales.models import TipoGema
    return {g.nombre: g.color_hex for g in TipoGema.objects.all()}


def _color(logro, desbloqueada, colores_gema):
    if not desbloqueada:
        return COLOR_BLOQUEADA
    if logro.regla == 'gema_tipo':
        return colores_gema.get(logro.parametros.get('gema'), FAMILIA_COLOR['gemas'])
    return FAMILIA_COLOR.get(logro.familia, FAMILIA_COLOR['primeros_pasos'])


def animacion_de(logro):
    """Video y póster del Explorador para un logro, según su rareza y familia."""
    if logro.rareza == 'poco_comun':
        plantilla, nombre = 'hallazgo', 'hallazgo'
    elif logro.rareza == 'raro':
        plantilla, nombre = 'fanfarria', 'fanfarria'
    elif logro.rareza == 'epico':
        plantilla, nombre = 'coronacion', 'coronacion'
    else:
        plantilla = 'destello'
        nombre = 'destello_' + POSES_DESTELLO.get(logro.familia, 'primeros_pasos')
    return {
        'plantilla': plantilla,
        'video': f'anim/logro_{nombre}.webm',
        'poster': f'anim/logro_{nombre}_poster.webp',
        'retardo': f'{RETARDO_INSIGNIA[plantilla]}s',
    }


def item_de_logro(logro, lu=None, colores_gema=None, nuevo=False):
    """Un logro con el estado del usuario (lu puede ser None si aún no hay progreso)."""
    colores_gema = colores_gema if colores_gema is not None else {}
    nivel = lu.nivel if lu else 0
    progreso = lu.progreso if lu else 0
    desbloqueada = nivel >= 1
    secreta = logro.secreto and not desbloqueada
    if desbloqueada:
        estado = 'desbloqueada'
    elif secreta:
        estado = 'secreta'
    elif progreso > 0:
        estado = 'progreso'
    else:
        estado = 'bloqueada'

    meta = logro.siguiente_umbral(nivel) or (max(logro.umbrales) if logro.umbrales else 1)
    pct = 100 if desbloqueada and logro.siguiente_umbral(nivel) is None else min(100, int(progreso * 100 / meta)) if meta else 0
    if desbloqueada:
        corte = 'tallado' if logro.niveles_totales == 1 else CORTES[min(3, nivel - 1)]
    else:
        corte = 'bruto'
    return {
        'logro': logro,
        'lu': lu,
        'pk': lu.pk if lu else None,
        'estado': estado,
        'nivel': nivel,
        'progreso': progreso,
        'meta': meta,
        'porcentaje': pct,
        'anillo': f'{CIRCUNFERENCIA * pct / 100:.1f} {CIRCUNFERENCIA}',
        'corte': corte,
        'color': _color(logro, desbloqueada, colores_gema),
        'cinta': (f'{min(progreso, meta)}/{meta}' if estado == 'progreso'
                  else f'{nivel}/{logro.niveles_totales}' if desbloqueada and logro.niveles_totales > 1 else ''),
        'nombre': '???' if secreta else logro.nombre,
        'descripcion': 'Logro secreto' if secreta else logro.descripcion,
        'fecha': lu.fecha_desbloqueo if lu and desbloqueada else None,
        'nuevo': nuevo,
        'animacion': animacion_de(logro),
        'imagen': imagen_de(logro.slug),
    }


def pendientes_de(usuario):
    """Logros desbloqueados y aún sin ver, del más común al más raro. Una sola consulta (+1 si hay gemas)."""
    lus = list(
        LogroUsuario.objects.filter(
            usuario=usuario, nivel__gte=1, visto=False, logro__activo=True
        ).select_related('logro')
    )
    lus.sort(key=lambda lu: (RAREZA_ORDEN.get(lu.logro.rareza, 0), lu.fecha_desbloqueo or timezone.now(), lu.pk))
    colores = colores_de_gemas() if any(lu.logro.regla == 'gema_tipo' for lu in lus) else {}
    return [item_de_logro(lu.logro, lu, colores, nuevo=True) for lu in lus]


def catalogo_de(usuario, ids_nuevos=frozenset()):
    """Todo el catálogo vigente agrupado por familia, con el estado del usuario."""
    from .servicios import logros_vigentes
    logros = list(logros_vigentes())
    lus = {lu.logro_id: lu for lu in LogroUsuario.objects.filter(usuario=usuario)}
    colores = colores_de_gemas()
    familias = []
    for clave, titulo in Logro.FAMILIAS:
        items = [
            item_de_logro(l, lus.get(l.pk), colores, nuevo=bool(lus.get(l.pk) and lus[l.pk].pk in ids_nuevos))
            for l in logros if l.familia == clave
        ]
        if items:
            familias.append({'clave': clave, 'titulo': titulo, 'items': items})
    todos = [i for f in familias for i in f['items']]
    return {
        'familias': familias,
        'desbloqueados': sum(1 for i in todos if i['estado'] == 'desbloqueada'),
        'total': len(todos),
    }
