from django.contrib import admin
from .models import Canje, NivelRecompensa, TarjetaFidelidad, ProgresoFidelidad


class NivelRecompensaInline(admin.TabularInline):
    model = NivelRecompensa
    extra = 0
    max_num = 2


@admin.register(TarjetaFidelidad)
class TarjetaFidelidadAdmin(admin.ModelAdmin):
    list_display = ['local', 'visitas_requeridas', 'recompensa_descripcion', 'al_completar', 'rondas_maximas', 'activa']
    inlines = [NivelRecompensaInline]


@admin.register(ProgresoFidelidad)
class ProgresoFidelidadAdmin(admin.ModelAdmin):
    list_display = ['usuario', 'tarjeta', 'visitas_acumuladas', 'ronda', 'completada', 'bienvenida_disponible']
    list_filter = ['tarjeta__local', 'completada']


@admin.register(Canje)
class CanjeAdmin(admin.ModelAdmin):
    list_display = ['usuario', 'tarjeta', 'recompensa', 'ronda', 'es_bienvenida', 'confirmado_por', 'fecha']
    list_filter = ['tarjeta__local', 'es_bienvenida']
    readonly_fields = ['fecha']
