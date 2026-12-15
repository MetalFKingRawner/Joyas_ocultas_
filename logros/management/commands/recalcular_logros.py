from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from logros.servicios import evaluar_logros


class Command(BaseCommand):
    help = 'Reevalúa los logros de los usuarios con sus datos reales.'

    def add_arguments(self, parser):
        parser.add_argument('--usuario', help='Solo este nombre de usuario.')
        parser.add_argument('--marcar-vistos', action='store_true',
                            help='Los logros resultantes no aparecerán como nuevos.')

    def handle(self, *args, **options):
        User = get_user_model()
        usuarios = User.objects.filter(is_active=True)
        if options['usuario']:
            usuarios = usuarios.filter(username=options['usuario'])
            if not usuarios.exists():
                raise CommandError(f"No existe el usuario {options['usuario']}.")

        total = 0
        for usuario in usuarios.iterator():
            cambios = evaluar_logros(usuario)
            if options['marcar_vistos']:
                usuario.logros.filter(nivel__gte=1).update(visto=True)
            total += len(cambios)
        self.stdout.write(self.style.SUCCESS(
            f'{usuarios.count()} usuario(s) revisados, {total} logro(s) nuevos o con nivel más alto.'
        ))
