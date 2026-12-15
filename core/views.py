from urllib.parse import quote

from django.conf import settings
from django.shortcuts import redirect, render

from locales.models import Local, Mood
from locales.recomendacion import joyas_de_hoy
from logros.presentacion import catalogo_de
from usuarios.pasaporte import coleccion_de, proxima_meta, rango_de

from .forms import PostulacionForm
from .momentos import ordenar_moods


def home(request):
    locales_destacados = (
        Local.objects.filter(activo=True)
        .select_related('gema_principal')
        .prefetch_related('fotos')
        .order_by('?')[:6]
    )
    # Los moods del momento del día van primero (por la mañana, Desayuno tranquilo…).
    moods = ordenar_moods(Mood.objects.order_by('pk'), request.momento)

    explorador = None
    if request.user.is_authenticated:
        # Resumen del pasaporte para la tarjeta "Hola, …" de quien ya inició sesión.
        gemas = list(request.user.gemas.select_related('tipo_gema'))
        coleccion = coleccion_de(gemas)
        explorador = {
            'gemas': len(gemas),
            'rango': rango_de(len(gemas)),
            'coleccion': coleccion,
            'meta': proxima_meta(catalogo_de(request.user)),
        }
    else:
        coleccion = coleccion_de([])

    context = {
        'joyas_hoy': joyas_de_hoy(request.user, request.momento),
        'locales_destacados': locales_destacados,
        'moods': moods,
        'pose_inicio': request.momento['poses']['inicio'],  # (imagen, ancho, alto)
        'explorador': explorador,
        # Las 5 gemas ilustradas para la invitación al pasaporte.
        'gemas_muestra': coleccion['espacios'],
    }
    return render(request, 'core/home.html', context)


BENEFICIOS = [
    ('ti-camera', 'Fotos y storytelling', 'Visitamos tu local, tomamos fotos que antojan y contamos su historia por ti.'),
    ('ti-qrcode', 'QR y visitas reales', 'Cada escaneo es una visita real: sabes cuánta gente llegó por nosotros.'),
    ('ti-id-badge-2', 'Tarjeta de fidelidad', 'Tú eliges la recompensa y cada cuántas visitas, según tu propio margen.'),
    ('ti-chart-bar', 'Panel con tus datos', 'Visitas, horarios con más movimiento y clientes que regresan.'),
    ('ti-award', 'Insignia Socio Fundador', 'Para quienes creyeron desde el inicio. No se podrá obtener después.'),
]

PASOS = [
    ('ti-forms', 'Postulas tu negocio', 'Llenas el formulario de abajo; toma menos de un minuto.'),
    ('ti-coffee', 'Te visitamos', 'Platicamos contigo, conocemos tu lugar y armamos tu ficha con fotos.'),
    ('ti-qrcode', 'Recibes tu QR', 'Lo colocas en tu mostrador o mesas y queda listo para escanear.'),
    ('ti-map-pin-heart', 'Llegan exploradores', 'La gente te encuentra según su mood y cada visita suma a su pasaporte.'),
]

CAMINO = [
    ('rubi', 'ti-rocket', 'Piloto', '1 a 2 meses', 'Totalmente gratis mientras sumamos la mayor cantidad de joyas de Oaxaca.'),
    ('ambar', 'ti-star', 'Socios fundadores', 'Al terminar el piloto', 'Un mes extra gratis para quienes estuvieron desde el inicio, más su insignia permanente.'),
    ('jade', 'ti-door-enter', 'Si llegas después', 'Cuando quieras', 'Tu primer mes de prueba también es gratis, para que lo veas funcionar.'),
    ('zafiro', 'ti-heart-handshake', 'Después', 'Solo si te funciona', 'Una cuota mensual accesible que anunciaremos con anticipación. Sin contratos forzosos.'),
]

PIDE = [
    'Invitar a tus clientes a escanear tu QR.',
    'Cubrir tu propia cortesía de fidelidad: es tu inversión en clientes que regresan.',
    'Darnos feedback honesto: construimos la plataforma contigo.',
]

PROMETE = [
    'Nunca vendemos el primer lugar: el orden se basa en visitas y reseñas reales.',
    'Tus datos y los de tus clientes no se venden a nadie.',
    'Te avisamos con tiempo de cualquier cambio. Puedes salirte cuando quieras.',
]

PREGUNTAS = [
    ('¿Cuánto cuesta?', 'Durante el piloto, nada. Al terminar, los socios fundadores tienen un mes extra gratis y los negocios nuevos un mes de prueba. Después habrá una cuota mensual accesible que anunciaremos con anticipación; nada se cobra sin que lo sepas.'),
    ('¿Tengo que firmar un contrato?', 'No. Puedes salirte cuando quieras, sin penalizaciones.'),
    ('¿Qué tipo de negocios buscan?', 'Cafeterías, restaurantes, bares, panaderías, terrazas y emprendimientos con alma: lugares con historia o algo especial que merezca descubrirse.'),
    ('¿Necesito saber de tecnología?', 'Para nada. Nosotros armamos tu ficha y te damos tu QR impreso; tú solo lo colocas a la vista.'),
    ('¿Quién paga las recompensas de la tarjeta de fidelidad?', 'Tú decides la recompensa y la cubres tú, así que eliges una que se ajuste a tu margen: un café, un postre, un descuento.'),
    ('¿Cuándo empiezo a recibir visitas?', 'En cuanto tu ficha esté publicada y tu QR colocado, apareces en Explorar para quienes buscan tu mood.'),
]


def para_negocios(request):
    whatsapp = settings.WHATSAPP_NEGOCIOS
    if request.method == 'POST':
        form = PostulacionForm(request.POST)
        if form.is_valid():
            postulacion = form.save(commit=False)
            # Se guarda siempre en el admin, aunque se envíe por WhatsApp: así no se pierde ninguna.
            postulacion.via = 'whatsapp' if request.POST.get('via') == 'whatsapp' and whatsapp else 'admin'
            postulacion.save()
            if postulacion.via == 'whatsapp':
                return redirect(f'https://wa.me/{whatsapp}?text={quote(postulacion.texto_whatsapp())}')
            return redirect(f"{request.path}?enviado=1#postular")
    else:
        form = PostulacionForm()

    context = {
        'form': form,
        'enviado': request.GET.get('enviado') == '1',
        'whatsapp': whatsapp,
        'gemas': coleccion_de([])['espacios'],
        'beneficios': BENEFICIOS,
        'pasos': PASOS,
        'camino': CAMINO,
        'pide': PIDE,
        'promete': PROMETE,
        'preguntas': PREGUNTAS,
    }
    return render(request, 'core/para_negocios.html', context)


CREENCIAS = [
    ('Curaduría sobre saturación', 'Pocos lugares, pero extraordinarios. Cada joya se visita y se elige a mano.'),
    ('Confianza sobre ruido', 'Las reseñas solo las deja quien de verdad fue: cada una está ligada a una visita real.'),
    ('Comunidad sobre algoritmo', 'Conectamos personas con los espacios auténticos de su entorno, no con lo que más paga.'),
    ('Experiencia sobre frialdad', 'Fotos que antojan, historias reales y un trato cercano, como el de un buen anfitrión.'),
]

POSES = [
    ('img/pasaporte_lupa.webp', 'Buscando pistas'),
    ('img/pasaporte_cafe.webp', 'En su café favorito'),
    ('img/home_gema.webp', '¡Encontró una gema!'),
    ('img/pasaporte_megafono.webp', 'Corriendo la voz'),
    ('img/pasaporte_medalla.webp', 'Presumiendo logros'),
    ('img/home_hola.webp', 'Saludando exploradores'),
]


def nosotros(request):
    gemas = coleccion_de([])['espacios']
    # Cada creencia lleva una de las gemas ilustradas, en orden.
    creencias = [
        {'titulo': t, 'texto': x, 'gema': gemas[i % len(gemas)] if gemas else None}
        for i, (t, x) in enumerate(CREENCIAS)
    ]
    poses = [{'imagen': img, 'texto': txt} for img, txt in POSES]
    return render(request, 'core/nosotros.html', {'gemas': gemas, 'creencias': creencias, 'poses': poses})
