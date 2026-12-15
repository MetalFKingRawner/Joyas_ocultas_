from django.db import models


class Postulacion(models.Model):
    """Un negocio que quiere unirse a Joyas Ocultas, enviado desde "Para negocios"."""

    TIPOS = [
        ('cafeteria', 'Cafetería'),
        ('restaurante', 'Restaurante / cocina'),
        ('bar', 'Bar / mezcalería'),
        ('postres', 'Panadería / postres'),
        ('aire_libre', 'Terraza / jardín'),
        ('otro', 'Otro'),
    ]
    VIAS = [('admin', 'Formulario'), ('whatsapp', 'WhatsApp')]

    nombre_negocio = models.CharField('nombre del negocio', max_length=120)
    tipo = models.CharField('tipo de negocio', max_length=20, choices=TIPOS)
    nombre_contacto = models.CharField('tu nombre', max_length=100)
    telefono = models.CharField('teléfono / WhatsApp', max_length=20)
    correo = models.EmailField('correo', blank=True)
    ubicacion = models.CharField('colonia o dirección', max_length=160, blank=True)
    mensaje = models.TextField('cuéntanos de tu negocio', blank=True, max_length=1000)
    via = models.CharField('enviada por', max_length=10, choices=VIAS, default='admin')
    atendida = models.BooleanField(default=False, help_text='Márcala cuando ya contactaste al negocio.')
    notas = models.TextField('notas internas', blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'postulación'
        verbose_name_plural = 'postulaciones'
        ordering = ['atendida', '-creada']

    def __str__(self):
        return self.nombre_negocio

    def texto_whatsapp(self):
        """Mensaje precargado para abrir WhatsApp con los datos del formulario."""
        lineas = [
            '¡Hola, Joyas Ocultas! Quiero postular mi negocio 💎',
            f'• Negocio: {self.nombre_negocio}',
            f'• Tipo: {self.get_tipo_display()}',
            f'• Contacto: {self.nombre_contacto}',
            f'• Teléfono: {self.telefono}',
        ]
        if self.correo:
            lineas.append(f'• Correo: {self.correo}')
        if self.ubicacion:
            lineas.append(f'• Ubicación: {self.ubicacion}')
        if self.mensaje:
            lineas.append(f'\n{self.mensaje}')
        return '\n'.join(lineas)
