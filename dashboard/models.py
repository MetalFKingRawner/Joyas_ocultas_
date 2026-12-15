from django.conf import settings
from django.db import models


class AccesoNegocio(models.Model):
    """Une una cuenta con un local: esa persona administra el local desde su panel.

    Una cuenta con al menos un acceso es una "cuenta de negocio". Puede seguir explorando
    como cualquier usuario, pero sus visitas a su propio local no cuentan.
    El equipo de Joyas Ocultas da los accesos desde el admin (en la ficha del local).
    """
    ROLES = [
        ('dueno', 'Dueño(a)'),
        ('equipo', 'Equipo'),
    ]
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='accesos_negocio')
    local = models.ForeignKey('locales.Local', on_delete=models.CASCADE, related_name='accesos')
    rol = models.CharField(max_length=10, choices=ROLES, default='dueno')
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'acceso al panel de negocio'
        verbose_name_plural = 'accesos al panel de negocio'
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'local'], name='acceso_unico_por_local'),
        ]

    def __str__(self):
        return f'{self.usuario} · {self.local} ({self.get_rol_display()})'
