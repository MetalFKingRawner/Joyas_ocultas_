from django.core.management.base import BaseCommand

from logros.catalogo import CATALOGO_BETA
from logros.evaluadores import EVALUADORES
from logros.models import Logro


class Command(BaseCommand):
    help = 'Crea o actualiza los logros de la beta (por slug). Se puede repetir sin riesgo.'

    def handle(self, *args, **options):
        creados = actualizados = 0
        for orden, datos in enumerate(CATALOGO_BETA, start=1):
            datos = dict(datos)
            slug = datos.pop('slug')
            datos.setdefault('parametros', {})
            datos['orden'] = orden
            # Una regla sin evaluador queda inactiva hasta que exista (paso 3b).
            datos['activo'] = datos['regla'] in EVALUADORES
            _, creado = Logro.objects.update_or_create(slug=slug, defaults=datos)
            creados += creado
            actualizados += not creado
        inactivos = Logro.objects.filter(activo=False).count()
        self.stdout.write(self.style.SUCCESS(
            f'Logros: {creados} creados, {actualizados} actualizados, {inactivos} inactivos (esperan su evaluador).'
        ))
