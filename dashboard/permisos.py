"""Quién puede ver y administrar el panel de cada local.

- Staff de Joyas Ocultas: todo, en todos los locales.
- Dueño(a): todo en su local (editar ficha, configurar fidelidad, descargar/regenerar QR, equipo).
- Equipo: estadísticas, reseñas, entregar recompensas y ver el QR (sin descargarlo).
"""
from locales.models import Local

from .models import AccesoNegocio


def locales_que_gestiona(user):
    """Locales cuyo panel puede abrir: el equipo de Joyas Ocultas (staff) ve todos."""
    if not user.is_authenticated:
        return Local.objects.none()
    if user.is_staff:
        return Local.objects.all()
    return Local.objects.filter(accesos__usuario=user).distinct()


def rol_en(user, local):
    """'staff', 'dueno', 'equipo' o None."""
    if not user.is_authenticated:
        return None
    if user.is_staff:
        return 'staff'
    return AccesoNegocio.objects.filter(usuario=user, local=local).values_list('rol', flat=True).first()


def puede_gestionar(user, local):
    return rol_en(user, local) is not None


def es_dueno(user, local):
    """Dueño(a) del local o staff: puede cambiar la ficha, la tarjeta, el QR y el equipo."""
    return rol_en(user, local) in ('staff', 'dueno')


def es_del_equipo(user, local):
    """¿La cuenta pertenece al negocio? (sus visitas a ese local no cuentan; el staff sí puede probar)."""
    return user.is_authenticated and AccesoNegocio.objects.filter(usuario=user, local=local).exists()
