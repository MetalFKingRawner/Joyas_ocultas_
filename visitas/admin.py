from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import CodigoQR, Visita, Resena


@admin.register(CodigoQR)
class CodigoQRAdmin(admin.ModelAdmin):
    list_display = ['local', 'ver_qr', 'fecha_creacion']
    readonly_fields = ['codigo_unico', 'ver_qr']

    @admin.display(description='Código QR')
    def ver_qr(self, obj):
        if not obj.pk:
            return '—'
        url = reverse('visitas:qr_imagen', args=[obj.codigo_unico])
        return format_html('<a href="{}" target="_blank">Ver / descargar QR</a>', url)


admin.site.register(Visita)
admin.site.register(Resena)
