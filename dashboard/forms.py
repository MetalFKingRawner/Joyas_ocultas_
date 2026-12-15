from django import forms
from django.core.validators import MaxValueValidator, MinValueValidator

from fidelidad.models import MAX_NIVELES_INTERMEDIOS, NivelRecompensa, TarjetaFidelidad
from django.utils.html import format_html

from locales.archivos_menu import ACEPTA, MAX_HOJAS, preparar_archivo_menu
from locales.models import Local, MenuPagina, Mood, Servicio


class ServiciosField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, servicio):
        return format_html('<i class="ti ti-{}" aria-hidden="true"></i> {}', servicio.icono, servicio.nombre)


class LocalNegocioForm(forms.ModelForm):
    """Lo que el negocio puede cambiar por su cuenta.

    El nombre, la gema, las coordenadas, las fotos y las insignias (Pionero, etc.)
    los administra el equipo de Joyas Ocultas.
    """
    moods = forms.ModelMultipleChoiceField(
        queryset=Mood.objects.all(), widget=forms.CheckboxSelectMultiple, required=False,
        label='Moods', help_text='¿Para qué ocasiones es ideal tu local? Elige hasta 4.',
    )

    servicios = ServiciosField(
        queryset=Servicio.objects.filter(activo=True), widget=forms.CheckboxSelectMultiple, required=False,
        label='Servicios', help_text='Marca solo lo que de verdad tienes: los exploradores lo ven como íconos en tu ficha.',
    )

    class Meta:
        model = Local
        fields = [
            'descripcion_corta', 'historia', 'direccion', 'telefono', 'google_maps_url',
            'dias_operacion', 'horario_apertura', 'horario_cierre', 'rango_precio', 'moods', 'servicios',
        ]
        labels = {
            'descripcion_corta': 'Descripción corta',
            'historia': 'Su historia',
            'direccion': 'Dirección',
            'telefono': 'Teléfono',
            'google_maps_url': 'Enlace de Google Maps',
            'dias_operacion': 'Días que abren',
            'horario_apertura': 'Abre a las',
            'horario_cierre': 'Cierra a las',
            'rango_precio': 'Rango de precios',
        }
        help_texts = {
            'descripcion_corta': 'Una frase que aparece en las tarjetas de Explorar.',
            'historia': 'Cómo nació el lugar: es lo que más conecta con los exploradores.',
            'dias_operacion': 'Ej: Lun-Sáb o Todos los días',
        }
        widgets = {
            'historia': forms.Textarea(attrs={'rows': 7}),
            'horario_apertura': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
            'horario_cierre': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
            'rango_precio': forms.RadioSelect,
        }

    def clean_moods(self):
        moods = self.cleaned_data['moods']
        if len(moods) > 4:
            raise forms.ValidationError('Elige como máximo 4 moods: así tu local aparece donde más destaca.')
        return moods


class TarjetaForm(forms.ModelForm):
    """Tarjeta de fidelidad: premio final, hasta 2 niveles intermedios, rondas y bienvenida."""
    RONDAS = [('', 'Sin límite'), ('1', '1 vez'), ('2', '2 veces'), ('3', '3 veces'), ('5', '5 veces')]

    visitas_requeridas = forms.IntegerField(
        label='Visitas', validators=[MinValueValidator(2), MaxValueValidator(30)],
        help_text='Para llenarla (2 a 30).',
    )
    nivel1_visitas = forms.IntegerField(label='A las', required=False, min_value=1, max_value=29)
    nivel1_recompensa = forms.CharField(label='visitas', required=False, max_length=200)
    nivel2_visitas = forms.IntegerField(label='A las', required=False, min_value=1, max_value=29)
    nivel2_recompensa = forms.CharField(label='visitas', required=False, max_length=200)
    rondas = forms.ChoiceField(
        label='¿Cuántas veces puede llenarla cada cliente?', choices=RONDAS, required=False,
        help_text='Con un límite, tus clientes de siempre no reciben premios sin fin.',
    )

    class Meta:
        model = TarjetaFidelidad
        fields = ['recompensa_descripcion', 'visitas_requeridas', 'al_completar', 'bienvenida_descripcion', 'activa']
        labels = {
            'recompensa_descripcion': 'Premio al llenarla',
            'al_completar': 'Cuando la llenan y recogen sus premios…',
            'bienvenida_descripcion': 'Regalo de bienvenida (opcional)',
            'activa': 'Tarjeta activa',
        }
        help_texts = {
            'recompensa_descripcion': 'Ej: Un café gratis, 15% de descuento, postre de cortesía',
            'bienvenida_descripcion': 'Se lo gana un cliente nuevo en su primera visita. Ej: 10% de descuento.',
            'activa': 'Si la pausas, las visitas dejan de sumar sellos. Los premios ya ganados siguen valiendo.',
        }
        widgets = {'al_completar': forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tarjeta = self.instance
        if tarjeta.pk and not self.is_bound:
            for i, nivel in enumerate(tarjeta.niveles_intermedios.all()[:MAX_NIVELES_INTERMEDIOS], start=1):
                self.initial[f'nivel{i}_visitas'] = nivel.visitas
                self.initial[f'nivel{i}_recompensa'] = nivel.recompensa
            self.initial['rondas'] = '' if tarjeta.rondas_maximas is None else str(tarjeta.rondas_maximas)
        self.fields['al_completar'].required = False
        for nombre in ['nivel1_recompensa', 'nivel2_recompensa']:
            self.fields[nombre].widget.attrs['placeholder'] = 'Ej: Un café gratis'
        for nombre in ['nivel1_visitas', 'nivel2_visitas', 'visitas_requeridas']:
            self.fields[nombre].widget.attrs['inputmode'] = 'numeric'

    def clean_al_completar(self):
        return self.cleaned_data.get('al_completar') or 'reiniciar'

    def clean(self):
        datos = super().clean()
        total = datos.get('visitas_requeridas')
        niveles = []
        for i in (1, 2):
            visitas, recompensa = datos.get(f'nivel{i}_visitas'), (datos.get(f'nivel{i}_recompensa') or '').strip()
            if visitas is None and not recompensa:
                continue
            if visitas is None or not recompensa:
                self.add_error(f'nivel{i}_recompensa' if visitas else f'nivel{i}_visitas',
                               'Escribe las visitas y el premio de este nivel, o deja los dos vacíos.')
                continue
            if total and visitas >= total:
                self.add_error(f'nivel{i}_visitas', f'Debe ser menos de {total} (las visitas de la tarjeta completa).')
                continue
            niveles.append((visitas, recompensa))
        if len({v for v, _ in niveles}) < len(niveles):
            self.add_error('nivel2_visitas', 'Los dos niveles no pueden estar en la misma visita.')
        datos['niveles'] = sorted(niveles)
        if datos.get('al_completar') == 'terminar':
            datos['rondas'] = ''
        return datos

    def save(self, commit=True):
        tarjeta = super().save(commit=False)
        rondas = self.cleaned_data.get('rondas')
        tarjeta.rondas_maximas = int(rondas) if rondas else None
        tarjeta.save()
        tarjeta.niveles_intermedios.all().delete()
        NivelRecompensa.objects.bulk_create([
            NivelRecompensa(tarjeta=tarjeta, visitas=v, recompensa=r) for v, r in self.cleaned_data['niveles']
        ])
        return tarjeta

# ---------- Menú ----------

class VariosArchivosInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class VariosArchivosField(forms.FileField):
    """FileField que acepta varios archivos (patrón de la documentación de Django)."""
    def clean(self, data, initial=None):
        if isinstance(data, (list, tuple)):
            return [super(VariosArchivosField, self).clean(d, initial) for d in data]
        return [super().clean(data, initial)] if data else []


class SubirMenuForm(forms.Form):
    """Una o varias hojas a la vez. Cada archivo se revisa y se prepara (fotos a WEBP) al validar."""
    archivos = VariosArchivosField(
        required=False,
        label='Agregar hojas',
        widget=VariosArchivosInput(attrs={'accept': ACEPTA, 'multiple': True}),
        help_text='Fotos (JPG, PNG o WEBP) de hasta 10 MB o PDF de hasta 5 MB. Puedes elegir varias a la vez.',
    )

    def __init__(self, *args, local, **kwargs):
        self.local = local
        super().__init__(*args, **kwargs)

    def clean_archivos(self):
        archivos = self.cleaned_data.get('archivos') or []
        if not archivos:
            raise forms.ValidationError('Elige al menos un archivo.')
        lugar = MAX_HOJAS - self.local.menu.count()
        if len(archivos) > lugar:
            if lugar <= 0:
                raise forms.ValidationError(f'Ya tienes {MAX_HOJAS} hojas, el máximo. Elimina alguna para subir otra.')
            raise forms.ValidationError(f'Solo caben {lugar} hoja{"s" if lugar != 1 else ""} más (máximo {MAX_HOJAS}).')
        listos, errores = [], []
        for archivo in archivos:
            try:
                listos.append(preparar_archivo_menu(archivo))
            except forms.ValidationError as e:
                errores.extend(e.messages)
        if errores:
            raise forms.ValidationError(errores)
        return listos

    def save(self, usuario):
        siguiente = (self.local.menu.order_by('-orden').values_list('orden', flat=True).first() or 0) + 1
        return [
            MenuPagina.objects.create(local=self.local, archivo=archivo, orden=siguiente + i, subido_por=usuario)
            for i, archivo in enumerate(self.cleaned_data['archivos'])
        ]


class EnlaceMenuForm(forms.ModelForm):
    class Meta:
        model = Local
        fields = ['menu_url']
        labels = {'menu_url': 'Enlace a tu menú'}
        help_texts = {
            'menu_url': 'Opcional. Si ya tienes tu menú en línea (tu página, Google Drive, Instagram…), '
                        'pega el enlace: cuando lo cambies allá, aquí ya estará al día.',
        }
        widgets = {'menu_url': forms.URLInput(attrs={'placeholder': 'https://'})}
