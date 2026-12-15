from django.contrib import admin
from .models import PerfilUsuario, GemaColeccionada, QuieroIr

admin.site.register(PerfilUsuario)
admin.site.register(GemaColeccionada)


@admin.register(QuieroIr)
class QuieroIrAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'local', 'fecha_guardado', 'fecha_cumplido')
    list_filter = ('fecha_cumplido',)
    search_fields = ('usuario__username', 'local__nombre')
