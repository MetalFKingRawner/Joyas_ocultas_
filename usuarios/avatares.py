"""Avatares del perfil: caras de El Explorador (libres) y gemas (se desbloquean al coleccionarlas).

La clave se guarda en PerfilUsuario.avatar: 'explorador-<pose>' o 'gema-<slug de la gema>'.
"""
from django.utils.text import slugify

from locales.models import TipoGema

from .pasaporte import coleccion_de

POR_DEFECTO = 'explorador-hola'

# (pose, nombre visible). Imagen: static/img/avatares/avatar_<pose>.webp
EXPLORADORES = [
    ('hola', '¡Hola!'),
    ('lupa', 'Detective'),
    ('cafe', 'Cafetero'),
    ('guino', 'Guiño'),
    ('festeja', 'Festejo'),
    ('llamando', 'Chismoso'),
    ('pensando', 'Pensativo'),
    ('libreta', 'Cronista'),
    ('orgulloso', 'Orgulloso'),
    ('confundido', 'Despistado'),
    ('rubi', 'Cazagemas'),
]
FONDO_EXPLORADOR = '#F4C9A0'

# Cuerpo completo de cada pose (la misma imagen de donde salió la cara del avatar).
# Se usa en la ficha del pasaporte: (ruta en static, ancho, alto).
CUERPOS = {
    'hola': ('img/home_hola.webp', 484, 640),
    'lupa': ('img/pasaporte_lupa.webp', 416, 560),
    'cafe': ('img/pasaporte_cafe.webp', 331, 560),
    'guino': ('img/neg_guino.webp', 499, 640),
    'festeja': ('img/neg_festeja.webp', 414, 640),
    'llamando': ('img/neg_llamando.webp', 515, 640),
    'pensando': ('img/perfil_pensando.webp', 343, 640),
    'libreta': ('img/perfil_libreta.webp', 383, 640),
    'orgulloso': ('img/pasaporte_orgulloso.webp', 332, 560),
    'confundido': ('img/nos_confundido.webp', 454, 640),
    'rubi': ('img/neg_rubi.webp', 408, 640),
}
# Si el avatar es una gema, la ficha muestra al explorador de siempre.
CUERPO_POR_DEFECTO = 'orgulloso'


def _cuerpo(pose):
    imagen, ancho, alto = CUERPOS.get(pose, CUERPOS[CUERPO_POR_DEFECTO])
    return {'imagen': imagen, 'ancho': ancho, 'alto': alto}


def _explorador(pose, nombre):
    return {
        'clave': f'explorador-{pose}',
        'nombre': nombre,
        'imagen': f'img/avatares/avatar_{pose}.webp',
        'cuerpo': _cuerpo(pose),
        'color': FONDO_EXPLORADOR,
        'es_gema': False,
        'bloqueado': False,
    }


def opciones_de(user):
    """Todos los avatares, marcando como bloqueadas las gemas que el usuario aún no tiene."""
    opciones = [_explorador(p, n) for p, n in EXPLORADORES]
    gemas = list(user.gemas.select_related('tipo_gema')) if user.is_authenticated else []
    for e in coleccion_de(gemas)['espacios']:
        opciones.append({
            'clave': f'gema-{slugify(e["tipo"].nombre)}',
            'nombre': e['tipo'].nombre,
            'imagen': e['imagen'],
            'color': e['tipo'].color_hex,
            'es_gema': True,
            'bloqueado': not e['obtenida'],
        })
    return opciones


def avatar_de(perfil):
    """Datos para pintar el avatar de un perfil; si la clave ya no es válida, el de por defecto."""
    clave = perfil.avatar or POR_DEFECTO
    if clave.startswith('explorador-'):
        pose = clave.removeprefix('explorador-')
        nombres = dict(EXPLORADORES)
        if pose in nombres:
            return _explorador(pose, nombres[pose])
    elif clave.startswith('gema-'):
        slug = clave.removeprefix('gema-')
        for e in coleccion_de([])['espacios']:
            if slugify(e['tipo'].nombre) == slug:
                return {
                    'clave': clave, 'nombre': e['tipo'].nombre, 'imagen': e['imagen'],
                    'cuerpo': _cuerpo(CUERPO_POR_DEFECTO),
                    'color': e['tipo'].color_hex, 'es_gema': True, 'bloqueado': False,
                }
    return _explorador('hola', dict(EXPLORADORES)['hola'])
