from django.contrib import admin

from .models import AccesoNegocio


@admin.register(AccesoNegocio)
class AccesoNegocioAdmin(admin.ModelAdmin):
    list_display = ['usuario', 'local', 'rol', 'fecha']
    list_filter = ['rol', 'local']
    search_fields = ['usuario__username', 'usuario__email', 'local__nombre']
    autocomplete_fields = ['usuario']
    readonly_fields = ['fecha']
