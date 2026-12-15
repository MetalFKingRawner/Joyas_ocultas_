from django.conf import settings
from django.db import models


class Logro(models.Model):
    FAMILIAS = [
        ('primeros_pasos', 'Primeros pasos'),
        ('gemas', 'Gemas'),
        ('exploracion', 'Exploración'),
        ('comunidad', 'Comunidad'),
        ('constancia', 'Constancia'),
        ('secretos', 'Secretos'),
        ('temporada', 'Temporada'),
    ]
    RAREZAS = [
        ('comun', 'Común'),
        ('poco_comun', 'Poco común'),
        ('raro', 'Raro'),
        ('epico', 'Épico'),
    ]
    # Cada regla tiene su evaluador en logros/evaluadores.py. Las que aún no
    # tienen evaluador (marcadas abajo) se cargan inactivas hasta el paso 3b.
    REGLAS = [
        ('visitas_totales', 'Visitas verificadas'),
        ('locales_distintos', 'Locales distintos visitados'),
        ('gemas_distintas', 'Gemas distintas coleccionadas'),
        ('gema_tipo', 'Locales de una gema concreta'),
        ('resenas_verificadas', 'Reseñas verificadas'),
        ('registro_con_mood', 'Registro con mood elegido (3b)'),
        ('busquedas_mood_dias', 'Días con búsqueda por mood (3b)'),
        ('invitados_verificados', 'Invitados con primera visita (3b)'),
        ('visitas_sorpresa', 'Visitas a joyas elegidas por Sorpréndeme'),
        ('quiero_ir_cumplidos', 'Lugares de «Quiero ir» cumplidos'),
    ]

    slug = models.SlugField(unique=True)
    nombre = models.CharField(max_length=60)
    descripcion = models.CharField(max_length=200, help_text='La regla en una frase.')
    familia = models.CharField(max_length=20, choices=FAMILIAS)
    rareza = models.CharField(max_length=12, choices=RAREZAS, default='comun')
    icono = models.CharField(max_length=50, default='award', help_text='Nombre de icono Tabler.')
    regla = models.CharField(max_length=30, choices=REGLAS)
    parametros = models.JSONField(default=dict, blank=True, help_text='Ej: {"gema": "Rubí"}')
    umbrales = models.JSONField(
        default=list,
        help_text='Progreso necesario por nivel, en orden. Ej: [1] o [3, 6, 10, 15].',
    )
    secreto = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    inicio = models.DateTimeField(null=True, blank=True)
    fin = models.DateTimeField(null=True, blank=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden', 'id']

    def __str__(self):
        return self.nombre

    @property
    def niveles_totales(self):
        return len(self.umbrales)

    def nivel_para(self, progreso):
        return sum(1 for u in sorted(self.umbrales) if progreso >= u)

    def siguiente_umbral(self, nivel):
        umbrales = sorted(self.umbrales)
        return umbrales[nivel] if nivel < len(umbrales) else None


class LogroUsuario(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='logros')
    logro = models.ForeignKey(Logro, on_delete=models.CASCADE, related_name='desbloqueos')
    nivel = models.PositiveSmallIntegerField(default=0)
    progreso = models.PositiveIntegerField(default=0)
    fecha_desbloqueo = models.DateTimeField(null=True, blank=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    visto = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'logro'], name='logro_unico_por_usuario'),
        ]
        ordering = ['-fecha_desbloqueo']

    def __str__(self):
        return f'{self.usuario} · {self.logro.nombre} (nivel {self.nivel})'


class BusquedaMood(models.Model):
    """Un día en que el usuario filtró por mood (máximo un registro por usuario y día)."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='busquedas_mood')
    # SET_NULL: si un mood se retira, el día de búsqueda sigue contando para "Con lupa en mano".
    mood = models.ForeignKey('locales.Mood', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    fecha = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'fecha'], name='busqueda_mood_unica_por_dia'),
        ]

    def __str__(self):
        return f'{self.usuario} · {self.mood} · {self.fecha}'
