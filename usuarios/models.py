import secrets

from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from locales.models import Local, Mood, TipoGema


class PerfilUsuario(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    nombre_explorador = models.CharField(max_length=50, blank=True)
    # Clave de usuarios/avatares.py: 'explorador-<pose>' o 'gema-<gema>'. Sin subida de fotos por ahora.
    avatar = models.CharField(max_length=30, default='explorador-hola')
    referido_por = models.ForeignKey(
        'locales.Local', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='usuarios_referidos'
    )
    fecha_registro = models.DateTimeField(auto_now_add=True)
    mood_favorito = models.ForeignKey(
        Mood, null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    codigo_invitacion = models.CharField(max_length=8, unique=True, null=True, blank=True, editable=False)
    invitado_por = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='perfiles_invitados'
    )

    ALFABETO_CODIGO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'

    @classmethod
    def generar_codigo(cls):
        while True:
            codigo = ''.join(secrets.choice(cls.ALFABETO_CODIGO) for _ in range(6))
            if not cls.objects.filter(codigo_invitacion=codigo).exists():
                return codigo

    def save(self, *args, **kwargs):
        if not self.codigo_invitacion:
            self.codigo_invitacion = self.generar_codigo()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre_explorador or self.user.username

    @property
    def nombre_visible(self):
        return self.nombre_explorador or self.user.username

    @property
    def avatar_info(self):
        from .avatares import avatar_de
        if not hasattr(self, '_avatar_info'):
            self._avatar_info = avatar_de(self)
        return self._avatar_info


@receiver(post_save, sender=User)
def crear_perfil_usuario(sender, instance, created, **kwargs):
    if created:
        PerfilUsuario.objects.get_or_create(user=instance)

class GemaColeccionada(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='gemas')
    local = models.ForeignKey(Local, on_delete=models.CASCADE)
    tipo_gema = models.ForeignKey(TipoGema, on_delete=models.PROTECT)
    fecha_obtenida = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('usuario', 'local')
        ordering = ['-fecha_obtenida']

    def __str__(self):
        return f"{self.usuario} · {self.tipo_gema.nombre} de {self.local.nombre}"


class QuieroIr(models.Model):
    """Lugares que el explorador guardó para visitar.

    Al escanear el QR del local se marca como cumplido (fecha_cumplido) en lugar de
    borrarse, para poder festejarlo y mostrar "Ya fuiste" en el pasaporte.
    """
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quiero_ir')
    local = models.ForeignKey(Local, on_delete=models.CASCADE, related_name='+')
    fecha_guardado = models.DateTimeField(auto_now_add=True)
    fecha_cumplido = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('usuario', 'local')
        ordering = ['-fecha_guardado']
        verbose_name = 'quiero ir'
        verbose_name_plural = 'quiero ir'

    def __str__(self):
        estado = 'cumplido' if self.fecha_cumplido else 'pendiente'
        return f"{self.usuario} quiere ir a {self.local.nombre} ({estado})"
