"""Evaluadores: cada uno calcula el progreso de un usuario para un tipo de regla.

Solo cuentan visitas confirmadas por QR y reseñas de locales realmente visitados.
Registrar un evaluador nuevo es lo único que hace falta para activar una regla.
"""
from collections import namedtuple

EVENTOS = {'visita', 'resena', 'registro', 'perfil', 'busqueda_mood', 'referido'}

Evaluador = namedtuple('Evaluador', ['funcion', 'eventos'])
EVALUADORES = {}


def evaluador(regla, *eventos):
    def registrar(funcion):
        EVALUADORES[regla] = Evaluador(funcion, frozenset(eventos))
        return funcion
    return registrar


@evaluador('visitas_totales', 'visita')
def visitas_totales(usuario, parametros):
    from visitas.models import Visita
    return Visita.objects.filter(usuario=usuario).count()


@evaluador('locales_distintos', 'visita')
def locales_distintos(usuario, parametros):
    from visitas.models import Visita
    return Visita.objects.filter(usuario=usuario).values('local').distinct().count()


@evaluador('gemas_distintas', 'visita')
def gemas_distintas(usuario, parametros):
    from usuarios.models import GemaColeccionada
    return GemaColeccionada.objects.filter(usuario=usuario).values('tipo_gema').distinct().count()


@evaluador('gema_tipo', 'visita')
def gema_tipo(usuario, parametros):
    from usuarios.models import GemaColeccionada
    return GemaColeccionada.objects.filter(
        usuario=usuario, tipo_gema__nombre=parametros.get('gema')
    ).count()


@evaluador('visitas_sorpresa', 'visita')
def visitas_sorpresa(usuario, parametros):
    from visitas.models import Visita
    return Visita.objects.filter(usuario=usuario, por_sorpresa=True).values('local').distinct().count()


@evaluador('quiero_ir_cumplidos', 'visita')
def quiero_ir_cumplidos(usuario, parametros):
    from usuarios.models import QuieroIr
    # Se marcan al escanear el QR del lugar (visitas/views.py), antes de evaluar los logros.
    return QuieroIr.objects.filter(usuario=usuario, fecha_cumplido__isnull=False).count()


@evaluador('resenas_verificadas', 'resena')
def resenas_verificadas(usuario, parametros):
    from visitas.models import Resena
    return Resena.objects.filter(
        usuario=usuario, local__visitas__usuario=usuario
    ).values('local').distinct().count()


# También al editar el perfil: quien se registró sin mood puede elegirlo después y ganarlo.
@evaluador('registro_con_mood', 'registro', 'perfil')
def registro_con_mood(usuario, parametros):
    from usuarios.models import PerfilUsuario
    return PerfilUsuario.objects.filter(user=usuario, mood_favorito__isnull=False).count()


@evaluador('busquedas_mood_dias', 'busqueda_mood')
def busquedas_mood_dias(usuario, parametros):
    from .models import BusquedaMood
    return BusquedaMood.objects.filter(usuario=usuario).count()


@evaluador('invitados_verificados', 'referido')
def invitados_verificados(usuario, parametros):
    from usuarios.models import PerfilUsuario
    # Un invitado cuenta solo cuando ya tiene al menos una visita confirmada por QR.
    return PerfilUsuario.objects.filter(
        invitado_por=usuario, user__visitas__isnull=False
    ).exclude(user=usuario).distinct().count()
