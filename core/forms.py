from django import forms

from .models import Postulacion


class PostulacionForm(forms.ModelForm):
    class Meta:
        model = Postulacion
        fields = ['nombre_negocio', 'tipo', 'nombre_contacto', 'telefono', 'correo', 'ubicacion', 'mensaje']
        widgets = {
            'nombre_negocio': forms.TextInput(attrs={'placeholder': 'Ej. Café La Antigua', 'autocomplete': 'organization'}),
            'nombre_contacto': forms.TextInput(attrs={'placeholder': '¿Con quién hablamos?', 'autocomplete': 'name'}),
            'telefono': forms.TextInput(attrs={'placeholder': '951 123 4567', 'inputmode': 'tel', 'autocomplete': 'tel'}),
            'correo': forms.EmailInput(attrs={'placeholder': 'Opcional', 'autocomplete': 'email'}),
            'ubicacion': forms.TextInput(attrs={'placeholder': 'Ej. Jalatlaco, Centro…'}),
            'mensaje': forms.Textarea(attrs={'rows': 3, 'placeholder': '¿Qué hace especial a tu lugar? (opcional)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].choices = [('', 'Elige uno…')] + Postulacion.TIPOS

    def clean_telefono(self):
        tel = self.cleaned_data['telefono']
        if sum(c.isdigit() for c in tel) < 10:
            raise forms.ValidationError('Escribe un teléfono de al menos 10 dígitos.')
        return tel.strip()
