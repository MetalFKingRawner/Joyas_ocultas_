from django.db import migrations
from django.db.models import F


def recortar_sellos(apps, schema_editor):
    """Antes los sellos podían pasar del total de la tarjeta; ahora se detienen al llenarla."""
    Progreso = apps.get_model('fidelidad', 'ProgresoFidelidad')
    # (update() no admite F() con joins, así que va uno por uno: son pocos.)
    for p in Progreso.objects.filter(visitas_acumuladas__gt=F('tarjeta__visitas_requeridas')).select_related('tarjeta'):
        p.visitas_acumuladas = p.tarjeta.visitas_requeridas
        p.save(update_fields=['visitas_acumuladas'])


class Migration(migrations.Migration):

    dependencies = [
        ('fidelidad', '0004_niveles_rondas_bienvenida'),
    ]

    operations = [
        migrations.RunPython(recortar_sellos, migrations.RunPython.noop),
    ]
