from django.db import migrations


class Migration(migrations.Migration):
    """Elimina las insignias planas; las reemplaza la app `logros`."""

    dependencies = [
        ('usuarios', '0004_insignia_insigniausuario'),
    ]

    operations = [
        migrations.DeleteModel(name='InsigniaUsuario'),
        migrations.DeleteModel(name='Insignia'),
    ]
