from django.contrib import admin

from .models import Logro, LogroUsuario


@admin.register(Logro)
class LogroAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'familia', 'rareza', 'regla', 'activo', 'orden']
    list_filter = ['familia', 'rareza', 'activo']
    search_fields = ['nombre', 'slug']
    prepopulated_fields = {'slug': ('nombre',)}


@admin.register(LogroUsuario)
class LogroUsuarioAdmin(admin.ModelAdmin):
    list_display = ['usuario', 'logro', 'nivel', 'progreso', 'fecha_desbloqueo', 'visto']
    list_filter = ['logro', 'visto']
    search_fields = ['usuario__username']
