from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from core.widgets import SelectConIconos
from locales.models import Mood


class RegistroForm(UserCreationForm):
    email = forms.EmailField(required=True)
    nombre_explorador = forms.CharField(max_length=50, required=False, label="Nombre de explorador")
    mood_favorito = forms.ModelChoiceField(
        queryset=Mood.objects.all(), required=False, empty_label='Elegir después', widget=SelectConIconos,
        label='¿Qué mood te mueve?',
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Orden, textos cortos y autocompletado pensados para el celular.
        self.order_fields(['username', 'email', 'nombre_explorador', 'mood_favorito', 'password1', 'password2'])
        f = self.fields
        f['username'].label = 'Usuario'
        f['username'].help_text = 'Sin espacios. Lo usarás para iniciar sesión.'
        f['username'].widget.attrs.update({'placeholder': 'ej. daniela_explora', 'autocomplete': 'username', 'autocapitalize': 'none'})
        f['email'].label = 'Correo'
        f['email'].widget.attrs.update({'placeholder': 'tucorreo@ejemplo.com', 'autocomplete': 'email'})
        f['nombre_explorador'].help_text = 'Así te saludaremos en la app.'
        f['nombre_explorador'].widget.attrs.update({'placeholder': 'ej. Daniela la admin'})
        f['password1'].label = 'Contraseña'
        f['password1'].widget.attrs.update({'autocomplete': 'new-password'})
        f['password2'].label = 'Repite tu contraseña'
        f['password2'].help_text = ''
        f['password2'].widget.attrs.update({'autocomplete': 'new-password'})

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Ese correo ya tiene una cuenta. ¿Quieres iniciar sesión?')
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.perfilusuario.nombre_explorador = self.cleaned_data.get('nombre_explorador', '')
            user.perfilusuario.mood_favorito = self.cleaned_data.get('mood_favorito')
            user.perfilusuario.save()
        return user


class PerfilForm(forms.Form):
    """Datos editables del perfil: parte vive en User y parte en PerfilUsuario."""
    nombre_explorador = forms.CharField(
        max_length=50, required=False, label='Nombre de explorador',
        widget=forms.TextInput(attrs={'placeholder': 'Cómo te verán en Joyas Ocultas'}),
    )
    first_name = forms.CharField(max_length=150, required=False, label='Nombre',
                                 widget=forms.TextInput(attrs={'autocomplete': 'given-name'}))
    last_name = forms.CharField(max_length=150, required=False, label='Apellido',
                                widget=forms.TextInput(attrs={'autocomplete': 'family-name'}))
    email = forms.EmailField(label='Correo', widget=forms.EmailInput(attrs={'autocomplete': 'email'}))
    mood_favorito = forms.ModelChoiceField(
        queryset=Mood.objects.order_by('pk'), required=False, empty_label='Sin elegir', widget=SelectConIconos,
        label='Tu mood favorito',
    )
    avatar = forms.ChoiceField(label='Avatar', widget=forms.RadioSelect)

    def __init__(self, *args, user, opciones_avatar, **kwargs):
        self.user = user
        perfil = user.perfilusuario
        kwargs.setdefault('initial', {
            'nombre_explorador': perfil.nombre_explorador,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'mood_favorito': perfil.mood_favorito,
            'avatar': perfil.avatar,
        })
        super().__init__(*args, **kwargs)
        # Solo se puede elegir un avatar desbloqueado (las gemas piden haberlas coleccionado).
        self.fields['avatar'].choices = [(o['clave'], o['nombre']) for o in opciones_avatar if not o['bloqueado']]

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        # Si no lo cambió no se valida: así una cuenta vieja con correo repetido
        # puede seguir editando su avatar o su nombre sin quedarse atorada.
        if email.lower() == (self.user.email or '').lower():
            return email
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('Ese correo ya lo usa otra cuenta.')
        return email

    def save(self):
        d = self.cleaned_data
        u = self.user
        u.first_name, u.last_name, u.email = d['first_name'], d['last_name'], d['email']
        u.save(update_fields=['first_name', 'last_name', 'email'])
        p = u.perfilusuario
        p.nombre_explorador, p.mood_favorito, p.avatar = d['nombre_explorador'], d['mood_favorito'], d['avatar']
        p.save(update_fields=['nombre_explorador', 'mood_favorito', 'avatar'])
