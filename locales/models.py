from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver
from django.utils.text import slugify


# Además de los enlaces cortos (maps.app.goo.gl), se aceptan los largos de google.com/maps.
_HOSTS_GOOGLE = {'google.com', 'www.google.com', 'maps.google.com',
                 'google.com.mx', 'www.google.com.mx', 'maps.google.com.mx'}


def validar_enlace_google_maps(valor):
    """Solo enlaces https de Google Maps: evita que en "Cómo llegar" termine cualquier otro sitio."""
    partes = urlsplit(valor)
    host = (partes.hostname or '').lower()
    ruta = partes.path or ''
    valido = partes.scheme == 'https' and (
        (host == 'maps.app.goo.gl')
        or (host == 'goo.gl' and ruta.startswith('/maps'))
        or (host in _HOSTS_GOOGLE and (host.startswith('maps.') or ruta.startswith('/maps')))
    )
    if not valido:
        raise ValidationError(
            'Pega un enlace de Google Maps (por ejemplo https://maps.app.goo.gl/…). '
            'Lo obtienes en Google Maps con Compartir → Copiar vínculo.'
        )


def validar_enlace_seguro(valor):
    if urlsplit(valor).scheme != 'https':
        raise ValidationError('Usa un enlace que empiece con https://')


class TipoGema(models.Model):
    nombre = models.CharField(max_length=50)
    color_hex = models.CharField(max_length=7)
    descripcion = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.nombre


class Mood(models.Model):
    nombre = models.CharField(max_length=50)
    slug = models.SlugField(unique=True, blank=True, null=True)
    icono = models.CharField(max_length=50, blank=True)
    descripcion = models.CharField(max_length=200, blank=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Servicio(models.Model):
    """Algo concreto que el local tiene (wifi, estacionamiento…). Los moods son ocasiones;
    los servicios, hechos. El catálogo se administra en el admin y el dueño marca los suyos."""
    nombre = models.CharField(max_length=40)
    slug = models.SlugField(unique=True)
    icono = models.CharField(max_length=40, help_text='Nombre del ícono de Tabler sin "ti-", p. ej. wifi o paw.')
    descripcion = models.CharField(max_length=120, blank=True, help_text='Lo que ve el explorador al tocar el ícono.')
    orden = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['orden', 'nombre']

    def __str__(self):
        return self.nombre


class Local(models.Model):
    RANGO_PRECIO_CHOICES = [
        ('$', '$'),
        ('$$', '$$'),
        ('$$$', '$$$'),
    ]

    nombre = models.CharField(max_length=100)
    slug = models.SlugField(unique=True, blank=True)
    descripcion_corta = models.CharField(max_length=200)
    historia = models.TextField(help_text="Storytelling del fundador/local")

    direccion = models.CharField(max_length=200)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    google_maps_url = models.URLField(
        'enlace de Google Maps', max_length=500, blank=True, validators=[validar_enlace_google_maps],
        help_text='Opcional. Busca el negocio en Google Maps → Compartir → Copiar vínculo, y pégalo aquí. '
                  'Así "Cómo llegar" abre la ficha real del negocio. Si lo dejas vacío se usan las coordenadas.',
    )

    menu_url = models.URLField(
        'enlace a su menú', max_length=500, blank=True, validators=[validar_enlace_seguro],
        help_text='Opcional. Si el negocio ya tiene su menú en línea (su página, Google Drive, '
                  'Instagram…), pega el enlace y siempre estará al día.',
    )

    rango_precio = models.CharField(max_length=3, choices=RANGO_PRECIO_CHOICES, default='$')
    horario_apertura = models.TimeField()
    horario_cierre = models.TimeField()
    dias_operacion = models.CharField(max_length=100, help_text="Ej: Lun-Sáb")

    moods = models.ManyToManyField(Mood, related_name='locales')
    servicios = models.ManyToManyField(Servicio, related_name='locales', blank=True)
    gema_principal = models.ForeignKey(TipoGema, on_delete=models.PROTECT, related_name='locales_principales')

    es_camaleonico = models.BooleanField(default=False, help_text="¿Cambia de gema/mood según la hora?")
    gema_secundaria = models.ForeignKey(
        TipoGema, null=True, blank=True,
        related_name='locales_secundarios', on_delete=models.SET_NULL
    )

    es_socio_fundador = models.BooleanField(default=False)
    es_ficticio = models.BooleanField(default=True, help_text="Marca si es un local de demo, no un negocio real")
    activo = models.BooleanField(default=True)

    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre

    def abierto_a(self, hora):
        """¿Está abierto a esta hora local? Maneja horarios que cruzan la medianoche."""
        if self.horario_apertura <= self.horario_cierre:
            return self.horario_apertura <= hora <= self.horario_cierre
        return hora >= self.horario_apertura or hora <= self.horario_cierre


class FotoLocal(models.Model):
    local = models.ForeignKey(Local, related_name='fotos', on_delete=models.CASCADE)
    imagen = models.ImageField(upload_to='locales/')
    es_portada = models.BooleanField(default=False)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden']

    def __str__(self):
        return f"Foto de {self.local.nombre}"


MENU_EXTENSIONES = ['jpg', 'jpeg', 'png', 'webp', 'pdf']
MENU_MAX_MB = 10


def validar_peso_menu(archivo):
    if archivo.size > MENU_MAX_MB * 1024 * 1024:
        raise ValidationError(f'El archivo pesa más de {MENU_MAX_MB} MB. Compríme la foto o el PDF y vuelve a subirlo.')


class MenuPagina(models.Model):
    """Una hoja del menú tal cual la tiene el negocio: foto o PDF.

    A propósito no se capturan productos ni precios: cambiar el menú es cambiar el
    archivo, sin volver a teclear nada.
    """
    local = models.ForeignKey(Local, related_name='menu', on_delete=models.CASCADE)
    archivo = models.FileField(
        upload_to='menus/',
        validators=[FileExtensionValidator(MENU_EXTENSIONES), validar_peso_menu],
        help_text=f'Foto (JPG, PNG, WEBP) o PDF del menú, hasta {MENU_MAX_MB} MB.',
    )
    titulo = models.CharField(max_length=60, blank=True, help_text='Opcional. Ej: Bebidas, Desayunos.')
    orden = models.PositiveIntegerField(default=0)
    actualizado = models.DateTimeField(auto_now=True)
    # Quién la subió (el dueño desde su panel o el equipo de Joyas Ocultas desde el admin).
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
                                   on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['orden', 'pk']
        verbose_name = 'hoja del menú'
        verbose_name_plural = 'Menú (fotos o PDF)'

    def __str__(self):
        return self.titulo or f'Menú de {self.local.nombre}'

    @property
    def es_pdf(self):
        return self.archivo.name.lower().endswith('.pdf')


# Al borrar o reemplazar una hoja del menú se borra también su archivo, para no dejar
# archivos huérfanos ocupando el almacenamiento (también aplica al borrar el local).
@receiver(post_delete, sender=MenuPagina)
def _borrar_archivo_de_hoja(sender, instance, **kwargs):
    if instance.archivo:
        instance.archivo.delete(save=False)


@receiver(pre_save, sender=MenuPagina)
def _borrar_archivo_reemplazado(sender, instance, **kwargs):
    if not instance.pk:
        return
    anterior = MenuPagina.objects.filter(pk=instance.pk).values_list('archivo', flat=True).first()
    if anterior and anterior != instance.archivo.name:
        instance.archivo.storage.delete(anterior)