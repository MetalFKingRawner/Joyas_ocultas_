from django import forms


class SelectConIconos(forms.Select):
    """Select cuyas opciones llevan data-icono (campo `icono` del objeto, p. ej. un Mood).

    static/js/selects.js lo muestra junto a cada opción de la lista desplegable.
    """

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        objeto = getattr(value, 'instance', None)
        icono = getattr(objeto, 'icono', '')
        if icono:
            opcion['attrs']['data-icono'] = icono
        return opcion
