import datetime
import random
from urllib.parse import quote

from django.conf import settings
from django.db.models import Avg, Case, Count, IntegerField, Prefetch, Q, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from core.momentos import ordenar_moods
from dashboard.permisos import puede_gestionar
from fidelidad.models import ProgresoFidelidad
from logros.models import BusquedaMood
from logros.servicios import evaluar_logros
from visitas.models import Visita
from .models import FotoLocal, Local, Mood, Servicio, TipoGema


def _fotos_con_portada_primero():
    return Prefetch('fotos', queryset=FotoLocal.objects.order_by('-es_portada', 'orden'))


# ---------- Explorar ----------

ORDENES = [
    ('recomendados', 'Recomendados'),
    # "Más cercanos" lo ordena el navegador con la ubicación del usuario (que nunca llega al
    # servidor); aquí se responde como "recomendados" y el JS reacomoda las tarjetas.
    ('cercanos', 'Más cercanos'),
    ('calificados', 'Mejor calificados'),
    ('nuevos', 'Más nuevos'),
    ('nombre', 'De la A a la Z'),
]
ICONOS_ORDEN = {'recomendados': 'sparkles', 'cercanos': 'map-pin', 'calificados': 'star',
                'nuevos': 'clock', 'nombre': 'sort-a-z'}
PRECIOS = ['$', '$$', '$$$']

# Encabezado de Explorar: frase y pose del explorador para cada mood (por su slug).
# Un mood nuevo que no esté aquí usa su descripción del admin y la pose general.
ENCABEZADO_GENERAL = {
    'frase': 'Rincones con alma elegidos según cómo te sientes hoy.',
    'pose': 'img/nos_mapa.webp',
}
ENCABEZADOS_MOOD = {
    'cita-romantica': ('Lugares para sorprender a alguien especial.', 'img/neg_guino.webp'),
    'para-concentrarse': ('Rincones tranquilos para leer, estudiar o trabajar.', 'img/perfil_libreta.webp'),
    'escondido-y-unico': ('Joyas que casi nadie conoce todavía.', 'img/pasaporte_lupa.webp'),
    'con-amigos': ('Mesas grandes y buen ambiente para compartir.', 'img/neg_llamando.webp'),
    'desayuno-tranquilo': ('Un buen café y un desayuno sin prisas.', 'img/pasaporte_cafe.webp'),
    'antojo-dulce': ('Postres y pan dulce para consentirte.', 'img/neg_festeja.webp'),
    'sabor-local': ('Cocina de aquí, con recetas de toda la vida.', 'img/pasaporte_orgulloso.webp'),
    'en-familia': ('Lugares para ir con toda la familia, peques incluidos.', 'img/home_hola.webp'),
    'para-celebrar': ('Para brindar por algo que vale la pena.', 'img/pasaporte_medalla.webp'),
    'de-noche': ('Mezcal, música y buen ambiente para cerrar el día.', 'img/home_binoculares.webp'),
}


# Moods que se volvieron servicios (migración 0008): slug del mood -> slug del servicio.
MOODS_RETIRADOS = {'pet-friendly': 'pet-friendly', 'al-aire-libre': 'terraza'}


def _encabezado(mood, momento=None):
    """Frase y pose del encabezado. Sin mood, las del momento del día (plataforma camaleónica)."""
    general = ENCABEZADO_GENERAL
    if momento:
        general = {'frase': momento['frase_explorar'], 'pose': momento['poses']['explorar']}
    if not mood:
        return general
    frase, pose = ENCABEZADOS_MOOD.get(mood.slug, (mood.descripcion, general['pose']))
    return {'frase': frase or general['frase'], 'pose': pose}


def _leer_filtros(request):
    g = request.GET
    orden = g.get('orden', 'recomendados')
    gema = g.get('gema', '')
    return {
        'mood': g.get('mood', ''),
        'q': g.get('q', '').strip()[:60],
        'abierto': g.get('abierto') == '1',
        'descubrir': g.get('descubrir') == '1' and request.user.is_authenticated,
        'gema_nueva': g.get('gema_nueva') == '1' and request.user.is_authenticated,
        'quiero_ir': g.get('quiero_ir') == '1' and request.user.is_authenticated,
        'precio': [p for p in g.getlist('precio') if p in PRECIOS],
        'gema': int(gema) if gema.isdigit() else None,
        'servicio': list(dict.fromkeys(s for s in g.getlist('servicio') if s))[:5],
        'orden': orden if orden in dict(ORDENES) else 'recomendados',
        'vista': 'mapa' if g.get('vista') == 'mapa' else 'lista',
    }


def _con_datos_de_tarjeta(qs):
    """Lo que necesita una tarjeta de local, sin consultas extra por cada una."""
    return (
        qs.select_related('gema_principal')
        .prefetch_related(_fotos_con_portada_primero(), 'moods')
        .annotate(promedio=Avg('resenas__calificacion'), num_resenas=Count('resenas', distinct=True))
    )


def _lo_mio(user):
    """Locales visitados, tipos de gema coleccionados y "Quiero ir" pendientes (vacío sin sesión)."""
    if not user.is_authenticated:
        return set(), set(), set()
    return (
        set(Visita.objects.filter(usuario=user).values_list('local_id', flat=True)),
        set(user.gemas.values_list('tipo_gema_id', flat=True)),
        set(user.quiero_ir.filter(fecha_cumplido__isnull=True).values_list('local_id', flat=True)),
    )


def _tarjeta(local, ahora, user, visitados, tipos_mios, mood=None, quiero_ir=frozenset()):
    """Datos de una tarjeta (locales/_tarjeta_local.html) para un local de _con_datos_de_tarjeta()."""
    moods_local = list(local.moods.all())
    if mood:  # el mood elegido va primero entre sus etiquetas
        moods_local.sort(key=lambda m: m.pk != mood.pk)
    return {
        'local': local,
        'foto': next(iter(local.fotos.all()), None),
        'abierto_ahora': local.abierto_a(ahora),
        'moods': moods_local[:3],
        'promedio': local.promedio,
        'num_resenas': local.num_resenas,
        'visitada': local.pk in visitados,
        'gema_nueva': user.is_authenticated and local.gema_principal_id not in tipos_mios,
        'quiero_ir': local.pk in quiero_ir,
    }


def _buscar(request, f):
    """Aplica mood, búsqueda, filtros y orden. Devuelve (mood, mood_desconocido, resultados)."""
    ahora = timezone.localtime().time()
    qs = Local.objects.filter(activo=True)

    mood = None
    mood_desconocido = False
    if f['mood']:
        mood = Mood.objects.filter(slug=f['mood']).first()
        if mood:
            qs = qs.filter(moods=mood)
        else:
            # Un mood que no existe no deja la lista vacía: se muestran todas las joyas.
            mood_desconocido = True
    if f['q']:
        qs = qs.filter(Q(nombre__icontains=f['q']) | Q(descripcion_corta__icontains=f['q']))
    if f['precio']:
        qs = qs.filter(rango_precio__in=f['precio'])
    if f['gema']:
        qs = qs.filter(gema_principal_id=f['gema'])
    for slug in f['servicio']:  # todos los elegidos (wifi Y estacionamiento)
        qs = qs.filter(servicios__slug=slug, servicios__activo=True)

    visitados, tipos_mios, quiero_ir = _lo_mio(request.user)
    if f['descubrir']:
        qs = qs.exclude(pk__in=visitados)
    if f['gema_nueva']:
        qs = qs.exclude(gema_principal_id__in=tipos_mios)
    if f['quiero_ir']:
        qs = qs.filter(pk__in=quiero_ir)

    qs = _con_datos_de_tarjeta(qs).order_by('nombre')

    resultados = []
    for local in qs:
        r = _tarjeta(local, ahora, request.user, visitados, tipos_mios, mood, quiero_ir)
        if f['abierto'] and not r['abierto_ahora']:
            continue
        resultados.append(r)

    # sort() es estable: cada criterio se aplica sobre el anterior (A-Z queda como desempate).
    if f['orden'] == 'calificados':
        resultados.sort(key=lambda r: (-(r['promedio'] or 0), -r['num_resenas']))
    elif f['orden'] == 'nuevos':
        resultados.sort(key=lambda r: r['local'].fecha_creacion, reverse=True)
    elif f['orden'] in ('recomendados', 'cercanos'):
        # Abiertos primero; dentro de cada grupo, socios fundadores y luego mejor calificados.
        resultados.sort(key=lambda r: (not r['abierto_ahora'], not r['local'].es_socio_fundador,
                                       -(r['promedio'] or 0)))
    return mood, mood_desconocido, resultados


def explorar(request):
    f = _leer_filtros(request)
    # Moods que pasaron a ser servicios: los enlaces viejos siguen funcionando.
    if f['mood'] in MOODS_RETIRADOS and not Mood.objects.filter(slug=f['mood']).exists():
        params = request.GET.copy()
        params.pop('mood')
        params.setlist('servicio', [MOODS_RETIRADOS[f['mood']]])
        return redirect(f"{reverse('locales:explorar')}?{params.urlencode()}")
    mood_seleccionado, mood_desconocido, resultados = _buscar(request, f)

    if mood_seleccionado and request.user.is_authenticated:
        # Un registro por usuario y día: "Con lupa en mano" cuenta días distintos.
        _, nueva = BusquedaMood.objects.get_or_create(
            usuario=request.user, fecha=timezone.localdate(),
            defaults={'mood': mood_seleccionado},
        )
        if nueva:
            evaluar_logros(request.user, 'busqueda_mood')

    hay_filtros = bool(f['q'] or f['abierto'] or f['descubrir'] or f['gema_nueva'] or f['quiero_ir'] or f['precio'] or f['gema']
                       or f['servicio'])
    context = {
        'moods': ordenar_moods(Mood.objects.all(), request.momento),
        'gemas': TipoGema.objects.order_by('pk'),
        'servicios': Servicio.objects.filter(activo=True),
        'mood_seleccionado': mood_seleccionado,
        'mood_desconocido': mood_desconocido,
        'resultados': resultados,
        'filtros': f,
        'hay_filtros': hay_filtros,
        'ordenes': [(valor, nombre, ICONOS_ORDEN.get(valor, '')) for valor, nombre in ORDENES],
        'precios': PRECIOS,
        'encabezado': _encabezado(mood_seleccionado, request.momento),
    }
    return render(request, 'locales/explorar.html', context)


def sorprendeme(request):
    """Elige al azar una joya con los mismos filtros de Explorar; de preferencia, una sin visitar."""
    _, _, resultados = _buscar(request, _leer_filtros(request))
    if not resultados:
        return redirect(f"{reverse('locales:explorar')}?{request.GET.urlencode()}")
    sin_visitar = [r for r in resultados if not r['visitada']]
    elegido = random.choice(sin_visitar or resultados)
    recordar_sorpresa(request, elegido['local'])
    return redirect('locales:detalle', slug=elegido['local'].slug)


DIAS_SORPRESA = 7  # para el logro "Me dejé llevar": la visita debe ocurrir en esos días


def recordar_sorpresa(request, local):
    """Guarda en la sesión qué joya eligió Sorpréndeme y cuándo (solo las de los últimos días)."""
    hoy = timezone.localdate()
    sorpresas = {
        pk: fecha for pk, fecha in request.session.get('sorpresas', {}).items()
        if (hoy - datetime.date.fromisoformat(fecha)).days < DIAS_SORPRESA
    }
    sorpresas[str(local.pk)] = hoy.isoformat()
    # Como mucho las 10 más recientes, para que la sesión no crezca.
    request.session['sorpresas'] = dict(sorted(sorpresas.items(), key=lambda kv: kv[1])[-10:])


def tomar_sorpresa(request, local):
    """¿Sorpréndeme eligió esta joya hace pocos días? Si sí, la quita de la sesión y devuelve True."""
    sorpresas = request.session.get('sorpresas', {})
    fecha = sorpresas.pop(str(local.pk), None)
    if fecha is None:
        return False
    request.session['sorpresas'] = sorpresas
    return (timezone.localdate() - datetime.date.fromisoformat(fecha)).days < DIAS_SORPRESA


def detalle_local(request, slug):
    local = get_object_or_404(
        Local.objects.select_related('gema_principal', 'qr', 'tarjeta_fidelidad'),
        slug=slug, activo=True,
    )
    ahora = timezone.localtime().time()
    fotos = list(local.fotos.order_by('-es_portada', 'orden'))
    menu = list(local.menu.all())
    moods = list(local.moods.all())
    servicios = list(local.servicios.filter(activo=True))
    resenas = list(local.resenas.select_related('usuario__perfilusuario'))
    promedio = sum(r.calificacion for r in resenas) / len(resenas) if resenas else None
    # Cuántas reseñas tiene cada calificación, de 5 a 1 estrellas (para las barritas).
    distribucion = [
        {'estrellas': n, 'cuantas': c, 'porcentaje': round(c * 100 / len(resenas)) if resenas else 0}
        for n in range(5, 0, -1)
        for c in [sum(1 for r in resenas if r.calificacion == n)]
    ]

    ha_visitado = False
    mis_visitas = 0
    mi_resena = None
    tengo_esta_gema = False
    en_quiero_ir = False
    if request.user.is_authenticated:
        mis_visitas = Visita.objects.filter(usuario=request.user, local=local).count()
        ha_visitado = mis_visitas > 0
        mi_resena = next((r for r in resenas if r.usuario_id == request.user.pk), None)
        tengo_esta_gema = request.user.gemas.filter(tipo_gema=local.gema_principal).exists()
        en_quiero_ir = request.user.quiero_ir.filter(local=local, fecha_cumplido__isnull=True).exists()

    tarjeta_fidelidad = getattr(local, 'tarjeta_fidelidad', None)
    progreso_fidelidad = None
    if tarjeta_fidelidad and request.user.is_authenticated:
        # Solo se lee: ver la página no crea filas en la base. Sin progreso guardado
        # se muestra uno en cero.
        progreso_fidelidad = (
            ProgresoFidelidad.objects.filter(usuario=request.user, tarjeta=tarjeta_fidelidad).first()
            or ProgresoFidelidad(usuario=request.user, tarjeta=tarjeta_fidelidad)
        )
        # Tarjeta pausada: solo se muestra si tiene premios ya ganados por recoger.
        if not tarjeta_fidelidad.activa and not progreso_fidelidad.recompensa_disponible:
            progreso_fidelidad = None

    context = {
        'local': local,
        'foto_principal': fotos[0] if fotos else None,
        'galeria': fotos[1:],
        'menu': menu,
        'menu_imagenes': [p for p in menu if not p.es_pdf],
        'menu_actualizado': max((p.actualizado for p in menu), default=None),
        'moods': moods,
        'servicios': servicios,
        'resenas': resenas,
        'promedio': promedio,
        'distribucion': distribucion,
        'estrellas_promedio': int(promedio + 0.5) if promedio else 0,
        'abierto_ahora': local.abierto_a(ahora),
        'ha_visitado': ha_visitado,
        'mis_visitas': mis_visitas,
        'tengo_esta_gema': tengo_esta_gema,
        'en_quiero_ir': en_quiero_ir,
        'mi_resena': mi_resena,
        'tarjeta_fidelidad': tarjeta_fidelidad,
        'progreso_fidelidad': progreso_fidelidad,
        'fidelidad': progreso_fidelidad.estado() if progreso_fidelidad else None,
        'como_llegar': _como_llegar(local),
        'telefono_tel': ''.join(c for c in local.telefono if c.isdigit() or c == '+'),
        'parecidos': _parecidos(local, moods, ahora, request.user),
        'puede_gestionar': puede_gestionar(request.user, local),
        'modo_demo': settings.MODO_DEMO,
    }
    return render(request, 'locales/detalle.html', context)


def _como_llegar(local):
    """Enlaces para abrir la ruta en Google Maps y Waze (en el celular abren la app).

    Si el local tiene su enlace de Google Maps, se usa ese: abre la ficha real del negocio.
    Con solo coordenadas, Google puede "pegar" el punto al negocio de al lado.
    """
    google, waze = None, None
    if local.latitud is not None and local.longitud is not None:
        destino = f'{local.latitud},{local.longitud}'
        google = f'https://www.google.com/maps/dir/?api=1&destination={destino}'
        waze = f'https://waze.com/ul?ll={destino}&navigate=yes'
    if local.google_maps_url:
        google = local.google_maps_url
    elif not google:  # sin enlace ni coordenadas, Google Maps busca la dirección escrita
        google = f'https://www.google.com/maps/search/?api=1&query={quote(local.direccion + ", Oaxaca")}'
    return {'google': google, 'waze': waze}


def _parecidos(local, moods, ahora, user, cuantos=3):
    """Joyas para "Te podría gustar": primero las que comparten más moods, luego la misma gema."""
    ids_moods = [m.pk for m in moods]
    qs = (
        _con_datos_de_tarjeta(Local.objects.filter(activo=True).exclude(pk=local.pk))
        .annotate(
            comunes=Count('moods', filter=Q(moods__in=ids_moods), distinct=True),
            misma_gema=Case(When(gema_principal=local.gema_principal_id, then=1), default=0,
                            output_field=IntegerField()),
        )
        .order_by('-comunes', '-misma_gema', '-es_socio_fundador', 'nombre')[:cuantos]
    )
    visitados, tipos_mios, quiero_ir = _lo_mio(user)
    return [_tarjeta(l, ahora, user, visitados, tipos_mios, quiero_ir=quiero_ir) for l in qs]
