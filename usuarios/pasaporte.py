"""Datos listos para pintar el pasaporte: rango, colección de gemas y próxima meta."""
from locales.models import TipoGema
from logros.models import Logro
from logros.presentacion import imagen_de

# (gemas mínimas, nombre del rango). Una gema por local visitado.
RANGOS = [
    (0, 'Explorador novato'),
    (1, 'Buscador de joyas'),
    (3, 'Cazador de gemas'),
    (6, 'Guardián de joyas'),
    (10, 'Leyenda joyera'),
]


def rango_de(total_gemas):
    """Rango actual, el siguiente y cuántas gemas faltan para él."""
    actual = RANGOS[0]
    siguiente = None
    for i, (minimo, nombre) in enumerate(RANGOS):
        if total_gemas >= minimo:
            actual = (minimo, nombre)
            siguiente = RANGOS[i + 1] if i + 1 < len(RANGOS) else None
    return {
        'nombre': actual[1],
        'nivel': RANGOS.index(actual) + 1,
        'siguiente': siguiente[1] if siguiente else None,
        'faltan': siguiente[0] - total_gemas if siguiente else 0,
    }


def coleccion_de(gemas):
    """Un espacio por tipo de gema: si ya la tiene, en qué locales y su ilustración."""
    por_tipo = {}
    for g in gemas:
        por_tipo.setdefault(g.tipo_gema_id, []).append(g)
    # La ilustración de cada gema es la del logro "<Gema> encontrada".
    slug_por_gema = {
        l.parametros.get('gema'): l.slug for l in Logro.objects.filter(regla='gema_tipo')
    }
    espacios = []
    for tipo in TipoGema.objects.order_by('pk'):
        mias = por_tipo.get(tipo.pk, [])
        slug = slug_por_gema.get(tipo.nombre)
        espacios.append({
            'tipo': tipo,
            'obtenida': bool(mias),
            'gemas': mias,
            'imagen': imagen_de(slug) if slug else None,
        })
    obtenidas = sum(1 for e in espacios if e['obtenida'])
    return {
        'espacios': espacios,
        'obtenidas': obtenidas,
        'faltantes': [e['tipo'].nombre for e in espacios if not e['obtenida']],
    }


def proxima_meta(catalogo):
    """El logro visible más cercano a completarse; si no hay ninguno empezado, el primero pendiente."""
    pendientes = [
        i for f in catalogo['familias'] for i in f['items'] if i['estado'] in ('progreso', 'bloqueada')
    ]
    if not pendientes:
        return None
    return max(pendientes, key=lambda i: (i['estado'] == 'progreso', i['porcentaje']))
