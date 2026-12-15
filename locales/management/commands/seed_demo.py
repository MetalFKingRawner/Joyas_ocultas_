import datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from locales.models import Local, Mood, TipoGema


class Command(BaseCommand):
    help = 'Crea un local de demostración (ficticio) por cada gema que aún no tenga uno.'

    def add_arguments(self, parser):
        parser.add_argument('--forzar', action='store_true',
                            help='Permite correrlo fuera de DEBUG/MODO_DEMO.')

    def handle(self, *args, **options):
        if not (settings.DEBUG or settings.MODO_DEMO or options['forzar']):
            raise CommandError('Solo para desarrollo o demo. Usa --forzar si de verdad lo quieres aquí.')

        mood = Mood.objects.first()
        creados = 0
        for gema in TipoGema.objects.all():
            if Local.objects.filter(gema_principal=gema, activo=True).exists():
                continue
            nombre = f'Demo {gema.nombre}'
            local, creado = Local.objects.get_or_create(
                slug=f'demo-{slugify(gema.nombre)}',
                defaults=dict(
                    nombre=nombre,
                    descripcion_corta=f'Local de demostración de gema {gema.nombre}.',
                    historia='Local ficticio para probar la colección completa.',
                    direccion='Dirección de demostración, Oaxaca',
                    horario_apertura=datetime.time(8), horario_cierre=datetime.time(22),
                    dias_operacion='Lun-Dom', gema_principal=gema, es_ficticio=True,
                ),
            )
            if creado:
                creados += 1
                if mood:
                    local.moods.add(mood)
        self.stdout.write(self.style.SUCCESS(f'{creados} local(es) de demostración creados.'))
