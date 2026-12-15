"""Plataforma camaleónica: el momento del día (hora de Oaxaca) decide la atmósfera.

Cada momento cambia la paleta (por CSS, con <html data-momento="...">), los
textos de bienvenida, las poses del explorador y el orden de los moods.
Nunca oculta contenido: solo reacomoda y cambia el tono.

Horarios acordados:
    mañana      6:00 – 11:59
    tarde      12:00 – 18:59   (el aspecto de siempre)
    noche      19:00 – 23:59
    madrugada   0:00 –  5:59
"""
from django.conf import settings
from django.utils import timezone

# (clave, hora en que empieza). Se recorre de la última a la primera.
INICIOS = [('madrugada', 0), ('manana', 6), ('tarde', 12), ('noche', 19)]

POSE = 'img/momentos/{}.webp'

MOMENTOS = {
    'manana': {
        'nombre': 'Mañana',
        'tema': 'dia',
        'icono': 'sunrise',
        'saludo': 'Buenos días, explorador',
        'sub': 'Empieza el día en un rincón con alma: desayunos, buen café y lugares tranquilos, elegidos según cómo te sientes.',
        'frase_explorar': 'Para empezar el día: rincones con alma según cómo te sientes.',
        'moods': ['desayuno-tranquilo', 'para-concentrarse', 'antojo-dulce'],
        'poses': {
            'inicio': (POSE.format('manana_inicio'), 446, 640),
            'explorar': POSE.format('manana_explorar'),
            'sin_resultados': POSE.format('manana_sin_resultados'),
        },
    },
    'tarde': {
        'nombre': 'Tarde',
        'tema': 'dia',
        'icono': 'sun',
        'saludo': 'Rincones con alma cerca de ti',
        'sub': 'Descubre restaurantes y cafeterías elegidos según cómo te sientes hoy, y colecciona una gema en cada visita.',
        'frase_explorar': 'Rincones con alma elegidos según cómo te sientes hoy.',
        'moods': ['sabor-local', 'con-amigos', 'en-familia'],
        'poses': {
            'inicio': ('img/home_hero_saludo.webp', 483, 640),
            'explorar': 'img/nos_mapa.webp',
            'sin_resultados': 'img/pasaporte_lupa.webp',
        },
    },
    'noche': {
        'nombre': 'Noche',
        'tema': 'noche',
        'icono': 'moon',
        'saludo': 'Buenas noches, explorador',
        'sub': 'Cenas, mezcal y lugares para cerrar el día con buena compañía, elegidos según cómo te sientes.',
        'frase_explorar': 'Para cerrar el día: rincones con alma según cómo te sientes.',
        'moods': ['de-noche', 'cita-romantica', 'para-celebrar'],
        'poses': {
            'inicio': (POSE.format('noche_inicio'), 514, 640),
            'explorar': POSE.format('noche_explorar'),
            'sin_resultados': POSE.format('noche_sin_resultados'),
        },
    },
    'madrugada': {
        'nombre': 'Madrugada',
        'tema': 'noche',
        'icono': 'moon-stars',
        'saludo': '¿Aún despierto, explorador?',
        'sub': 'Para los desvelados: lugares que siguen abiertos y otros para planear tu próxima expedición.',
        'frase_explorar': 'Lugares para los desvelados y para planear tu próxima expedición.',
        'moods': ['de-noche', 'para-celebrar', 'antojo-dulce'],
        'poses': {
            'inicio': (POSE.format('madrugada_inicio'), 375, 640),
            'explorar': POSE.format('madrugada_explorar'),
            'sin_resultados': POSE.format('madrugada_sin_resultados'),
        },
    },
}

# En estas rutas la atmósfera no cambia: el admin de Django tiene sus propios estilos.
# El panel de negocios sí sigue la apariencia (auto, día o noche), pero su cartel del
# QR siempre se ve y se imprime claro (ver .jo-pn-cartel en style.css).
RUTAS_SIEMPRE_DE_DIA = ('/admin/',)
MOMENTO_FIJO = 'tarde'

CLAVE_PRUEBA = 'momento_prueba'

# Preferencia de apariencia del visitante (la guarda static/js/apariencia.js).
# Solo cambia la paleta (día u obsidiana); saludos, poses y moods siguen la hora.
COOKIE_APARIENCIA = 'jo_apariencia'
APARIENCIAS = {'auto': 'Automática', 'dia': 'Siempre de día', 'noche': 'Siempre de noche'}
ICONOS_APARIENCIA = {'auto': 'sun-moon', 'dia': 'sun', 'noche': 'moon'}


def clave_para(hora):
    """Momento ('manana', 'tarde', 'noche', 'madrugada') para una hora de 0 a 23."""
    for clave, inicio in reversed(INICIOS):
        if hora >= inicio:
            return clave
    return INICIOS[0][0]


def momento_de(clave, apariencia='auto', fijo=False):
    """Datos del momento. 'tema' es la paleta final; 'tema_auto', la que tocaría por la hora."""
    datos = MOMENTOS[clave]
    tema = {'dia': 'dia', 'noche': 'noche'}.get(apariencia, datos['tema'])
    return {'clave': clave, **datos, 'tema': tema, 'tema_auto': datos['tema'],
            'apariencia': apariencia, 'apariencia_nombre': APARIENCIAS.get(apariencia, APARIENCIAS['auto']),
            'apariencia_icono': ICONOS_APARIENCIA.get(apariencia, 'sun-moon'), 'fijo': fijo}


def momento_para_peticion(request):
    """Momento de esta página, según la hora de Oaxaca y la apariencia elegida.

    En modo DEBUG se puede probar otro momento con ?momento=manana (se recuerda
    en la sesión) y volver al automático con ?momento=auto.
    """
    if request.path.startswith(RUTAS_SIEMPRE_DE_DIA):
        return momento_de(MOMENTO_FIJO, fijo=True)

    apariencia = request.COOKIES.get(COOKIE_APARIENCIA, 'auto')
    if apariencia not in APARIENCIAS:
        apariencia = 'auto'

    if settings.DEBUG and hasattr(request, 'session'):
        pedido = request.GET.get('momento')
        if pedido in MOMENTOS:
            request.session[CLAVE_PRUEBA] = pedido
        elif pedido == 'auto':
            request.session.pop(CLAVE_PRUEBA, None)
        prueba = request.session.get(CLAVE_PRUEBA)
        if prueba in MOMENTOS:
            return momento_de(prueba, apariencia)

    return momento_de(clave_para(timezone.localtime().hour), apariencia)


def ordenar_moods(moods, momento):
    """Los moods del momento van primero (en su orden); el resto conserva el suyo."""
    preferidos = momento['moods']
    posicion = {slug: i for i, slug in enumerate(preferidos)}
    return sorted(moods, key=lambda m: posicion.get(m.slug, len(preferidos)))
