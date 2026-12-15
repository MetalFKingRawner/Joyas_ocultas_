"""Moods adicionales para la página principal. Se pueden editar o borrar desde el admin."""
from django.db import migrations

MOODS = [
    ('Con amigos', 'con-amigos', 'users-group', 'Mesas grandes, buen ambiente y para compartir.'),
    ('Desayuno tranquilo', 'desayuno-tranquilo', 'coffee', 'Un buen café y un desayuno sin prisas.'),
    ('Antojo dulce', 'antojo-dulce', 'ice-cream', 'Postres, pan dulce y algo rico para consentirte.'),
    ('Sabor local', 'sabor-local', 'chef-hat', 'Cocina de aquí, con recetas de toda la vida.'),
    ('Al aire libre', 'al-aire-libre', 'trees', 'Terrazas, jardines y mesas bajo el cielo.'),
]


def crear(apps, schema_editor):
    Mood = apps.get_model('locales', 'Mood')
    for nombre, slug, icono, descripcion in MOODS:
        Mood.objects.get_or_create(
            slug=slug, defaults={'nombre': nombre, 'icono': icono, 'descripcion': descripcion}
        )


def quitar(apps, schema_editor):
    Mood = apps.get_model('locales', 'Mood')
    # Solo se borran si siguen sin locales asignados.
    Mood.objects.filter(slug__in=[m[1] for m in MOODS], locales__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('locales', '0003_mood_slug'),
    ]

    operations = [
        migrations.RunPython(crear, quitar),
    ]
