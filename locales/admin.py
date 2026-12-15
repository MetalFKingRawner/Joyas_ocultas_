from django import forms
from django.contrib import admin

from dashboard.models import AccesoNegocio
from .archivos_menu import preparar_archivo_menu
from .models import TipoGema, Mood, Local, FotoLocal, MenuPagina, Servicio


class FotoLocalInline(admin.TabularInline):
    model = FotoLocal
    extra = 1


class MenuPaginaForm(forms.ModelForm):
    class Meta:
        model = MenuPagina
        fields = ['archivo', 'titulo', 'orden']

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        # Solo un archivo recién subido pasa por la revisión (y la conversión a WEBP).
        if archivo and 'archivo' in self.changed_data:
            return preparar_archivo_menu(archivo)
        return archivo


class MenuPaginaInline(admin.TabularInline):
    """El menú tal cual lo tiene el negocio. El dueño lo administra desde su panel (pestaña Menú)."""
    model = MenuPagina
    form = MenuPaginaForm
    extra = 0
    fields = ['archivo', 'titulo', 'orden', 'actualizado', 'subido_por']
    readonly_fields = ['actualizado', 'subido_por']


@admin.register(Servicio)
class ServicioAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'icono', 'orden', 'activo', 'num_locales']
    list_editable = ['orden', 'activo']
    prepopulated_fields = {'slug': ('nombre',)}
    search_fields = ['nombre']

    @admin.display(description='Locales')
    def num_locales(self, obj):
        return obj.locales.count()


class AccesoNegocioInline(admin.TabularInline):
    """Cuentas que administran este local desde su panel (/panel/)."""
    model = AccesoNegocio
    extra = 0
    autocomplete_fields = ['usuario']
    readonly_fields = ['fecha']
    verbose_name = 'cuenta con acceso al panel'
    verbose_name_plural = 'Cuentas con acceso al panel de negocio'


@admin.register(Local)
class LocalAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'gema_principal', 'rango_precio', 'es_socio_fundador', 'es_ficticio', 'activo']
    list_filter = ['gema_principal', 'es_ficticio', 'activo', 'moods', 'servicios']
    search_fields = ['nombre', 'descripcion_corta']
    prepopulated_fields = {'slug': ('nombre',)}
    filter_horizontal = ['moods', 'servicios']
    inlines = [FotoLocalInline, MenuPaginaInline, AccesoNegocioInline]

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        for obj in instancias:
            if isinstance(obj, MenuPagina) and not obj.pk:
                obj.subido_por = request.user
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()  # una a una, para que también se borre su archivo
        formset.save_m2m()


admin.site.register(TipoGema)
admin.site.register(Mood)