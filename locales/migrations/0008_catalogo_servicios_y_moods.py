"""Catálogo inicial de servicios y reacomodo de moods.

Regla: un mood es una ocasión ("para qué voy"); un servicio, un hecho comprobable.
- "Pet-friendly" y "Al aire libre" pasan a ser servicios (sus locales los conservan).
- Entran moods nuevos para ocasiones que no estaban cubiertas.
"""
from django.db import migrations

# slug, nombre, ícono de Tabler, descripción (lo que ve el explorador al tocarlo)
SERVICIOS = [
    ('wifi', 'Wifi', 'wifi', 'Hay internet inalámbrico para clientes.'),
    ('enchufes', 'Enchufes para laptop', 'plug', 'Hay contactos cerca de las mesas para cargar tu equipo.'),
    ('estacionamiento', 'Estacionamiento', 'parking', 'Hay dónde estacionarse en el local o muy cerca.'),
    ('pet-friendly', 'Pet-friendly', 'paw', 'Tu mascota es bienvenida de verdad, no solo tolerada.'),
    ('terraza', 'Terraza o aire libre', 'trees', 'Mesas en terraza, jardín o bajo el cielo.'),
    ('area-de-ninos', 'Área de niños', 'horse-toy', 'Un espacio para que las y los peques jueguen.'),
    ('juegos-de-mesa', 'Juegos de mesa', 'chess', 'Tienen juegos de mesa para pasar el rato.'),
    ('spot-para-fotos', 'Spot para fotos', 'camera', 'Un rincón pensado para la foto del recuerdo.'),
    ('musica-en-vivo', 'Música en vivo', 'microphone-2', 'Algunos días hay música en vivo.'),
    ('accesible', 'Acceso con silla de ruedas', 'wheelchair', 'Entrada y paso cómodos para silla de ruedas.'),
    ('opciones-veganas', 'Opciones veganas', 'leaf', 'Hay platillos o bebidas sin ingredientes de origen animal.'),
    ('para-llevar', 'Para llevar', 'paper-bag', 'Puedes pedir para llevar.'),
    ('reservaciones', 'Reservaciones', 'calendar-check', 'Aceptan reservaciones.'),
    ('pago-con-tarjeta', 'Pago con tarjeta', 'credit-card', 'Aceptan tarjeta de débito o crédito.'),
    ('transferencia', 'Transferencia', 'building-bank', 'Aceptan pago por transferencia.'),
]

# mood que se retira -> servicio que lo reemplaza
MOODS_A_SERVICIO = {'pet-friendly': 'pet-friendly', 'al-aire-libre': 'terraza'}

MOODS_NUEVOS = [
    ('En familia', 'en-familia', 'friends', 'Para ir con peques, abuelos y toda la familia.'),
    ('Para celebrar', 'para-celebrar', 'confetti', 'Cumpleaños, logros y brindis que merecen un buen lugar.'),
    ('De noche', 'de-noche', 'moon-stars', 'Mezcal, música y buen ambiente para cerrar el día.'),
]


def adelante(apps, schema_editor):
    Servicio = apps.get_model('locales', 'Servicio')
    Mood = apps.get_model('locales', 'Mood')
    Local = apps.get_model('locales', 'Local')

    for orden, (slug, nombre, icono, descripcion) in enumerate(SERVICIOS):
        Servicio.objects.update_or_create(slug=slug, defaults=dict(
            nombre=nombre, icono=icono, descripcion=descripcion, orden=orden * 10, activo=True,
        ))

    for slug_mood, slug_servicio in MOODS_A_SERVICIO.items():
        mood = Mood.objects.filter(slug=slug_mood).first()
        if not mood:
            continue
        servicio = Servicio.objects.get(slug=slug_servicio)
        for local in Local.objects.filter(moods=mood):
            local.servicios.add(servicio)
        # Quien lo tenía de mood favorito queda "sin elegir" (SET_NULL) y puede elegir otro;
        # sus días de búsqueda siguen contando para el logro (BusquedaMood.mood es SET_NULL).
        mood.delete()

    Mood.objects.filter(slug='para-concentrarse').update(
        descripcion='Tranquilo, ideal para leer, estudiar o trabajar.')

    for nombre, slug, icono, descripcion in MOODS_NUEVOS:
        Mood.objects.get_or_create(slug=slug, defaults=dict(nombre=nombre, icono=icono, descripcion=descripcion))


def atras(apps, schema_editor):
    Servicio = apps.get_model('locales', 'Servicio')
    Mood = apps.get_model('locales', 'Mood')
    Local = apps.get_model('locales', 'Local')
    Mood.objects.filter(slug__in=[m[1] for m in MOODS_NUEVOS], locales__isnull=True).delete()
    regresan = {
        'pet-friendly': ('Pet-friendly', 'paw', 'Tu mascota es bienvenida de verdad, no solo tolerada'),
        'al-aire-libre': ('Al aire libre', 'trees', 'Terrazas, jardines y mesas bajo el cielo.'),
    }
    for slug_mood, slug_servicio in MOODS_A_SERVICIO.items():
        nombre, icono, descripcion = regresan[slug_mood]
        mood, _ = Mood.objects.get_or_create(slug=slug_mood, defaults=dict(nombre=nombre, icono=icono, descripcion=descripcion))
        for local in Local.objects.filter(servicios__slug=slug_servicio):
            local.moods.add(mood)
    Servicio.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ('locales', '0007_servicios'),
        ('logros', '0004_busqueda_sin_mood_borrado'),
        ('usuarios', '0007_avatar_perfil'),  # para que el mood favorito quede en blanco al retirar un mood
    ]

    operations = [migrations.RunPython(adelante, atras)]
