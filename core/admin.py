from django.contrib import admin

from .models import Postulacion


@admin.register(Postulacion)
class PostulacionAdmin(admin.ModelAdmin):
    list_display = ('nombre_negocio', 'tipo', 'nombre_contacto', 'telefono', 'via', 'creada', 'atendida')
    list_filter = ('atendida', 'tipo', 'via')
    list_editable = ('atendida',)
    search_fields = ('nombre_negocio', 'nombre_contacto', 'telefono', 'correo', 'ubicacion')
    readonly_fields = ('via', 'creada')
    fieldsets = (
        ('Negocio', {'fields': ('nombre_negocio', 'tipo', 'ubicacion', 'mensaje')}),
        ('Contacto', {'fields': ('nombre_contacto', 'telefono', 'correo')}),
        ('Seguimiento', {'fields': ('atendida', 'notas', 'via', 'creada')}),
    )
