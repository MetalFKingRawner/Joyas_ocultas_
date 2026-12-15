from django import forms
from .models import Resena, CALIFICACION_CHOICES


class ResenaForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Sin opción en blanco ("---------") y sin calificación preseleccionada:
        # el usuario tiene que elegir sus estrellas.
        self.fields['calificacion'].choices = CALIFICACION_CHOICES

    class Meta:
        model = Resena
        fields = ['calificacion', 'comentario']
        widgets = {
            'calificacion': forms.RadioSelect,
            'comentario': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Cuéntale a otros exploradores cómo te fue...'}),
        }