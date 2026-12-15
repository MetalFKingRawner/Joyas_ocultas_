import datetime
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from locales.models import Local, TipoGema
from usuarios.models import GemaColeccionada
from visitas.models import CodigoQR, Resena, Visita
from .models import Logro, LogroUsuario
from .servicios import evaluar_logros

GEMAS = [('Rubí', '#C41E3A'), ('Zafiro', '#0F52BA'), ('Jade', '#00A86B'),
         ('Amatista', '#9966CC'), ('Ámbar', '#FFBF00')]


def crear_local(nombre, gema):
    return Local.objects.create(
        nombre=nombre, descripcion_corta='x', historia='x', direccion='x',
        horario_apertura=datetime.time(8), horario_cierre=datetime.time(22),
        dias_operacion='L-D', gema_principal=gema,
    )


class BaseLogros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gemas = {n: TipoGema.objects.create(nombre=n, color_hex=c) for n, c in GEMAS}
        cls.locales = [crear_local(f'Local {i}', cls.gemas[n]) for i, (n, _) in enumerate(GEMAS)]
        cls.locales.append(crear_local('Local extra', cls.gemas['Rubí']))
        cls.user = User.objects.create_user('ana', password='pw12345678')
        call_command('seed_logros', stdout=StringIO())

    def visitar(self, local, usuario=None):
        usuario = usuario or self.user
        Visita.objects.create(usuario=usuario, local=local)
        GemaColeccionada.objects.get_or_create(
            usuario=usuario, local=local, defaults={'tipo_gema': local.gema_principal})

    def slugs(self, cambios):
        return {lu.logro.slug for lu in cambios}


class SeedTests(BaseLogros):
    def test_seed_crea_15_y_es_repetible(self):
        self.assertEqual(Logro.objects.count(), 15)
        call_command('seed_logros', stdout=StringIO())
        self.assertEqual(Logro.objects.count(), 15)

    def test_los_15_estan_activos(self):
        self.assertEqual(Logro.objects.filter(activo=True).count(), 15)

    def test_regla_sin_evaluador_queda_inactiva(self):
        Logro.objects.filter(slug='primera-joya').update(regla='visitas_totales')
        from logros.catalogo import CATALOGO_BETA
        CATALOGO_BETA.append(dict(slug='x', nombre='X', familia='gemas', regla='inexistente', umbrales=[1], descripcion='x'))
        try:
            call_command('seed_logros', stdout=StringIO())
        finally:
            CATALOGO_BETA.pop()
        self.assertFalse(Logro.objects.get(slug='x').activo)


class EvaluadorTests(BaseLogros):
    def test_sin_actividad_no_hay_logros(self):
        self.assertEqual(evaluar_logros(self.user), [])
        self.assertFalse(LogroUsuario.objects.exists())

    def test_primera_visita(self):
        self.visitar(self.locales[0])
        cambios = evaluar_logros(self.user, 'visita')
        self.assertEqual(self.slugs(cambios), {'primera-joya', 'rubi-encontrado'})
        lu = LogroUsuario.objects.get(logro__slug='primera-joya')
        self.assertEqual((lu.nivel, lu.progreso, lu.visto), (1, 1, False))
        self.assertIsNotNone(lu.fecha_desbloqueo)

    def test_idempotente(self):
        self.visitar(self.locales[0])
        evaluar_logros(self.user, 'visita')
        self.assertEqual(evaluar_logros(self.user, 'visita'), [])
        self.assertEqual(LogroUsuario.objects.filter(nivel__gte=1).count(), 2)

    def test_exploracion_cuenta_locales_distintos_no_visitas(self):
        self.visitar(self.locales[0])
        Visita.objects.create(usuario=self.user, local=self.locales[0])  # repetida
        Visita.objects.create(usuario=self.user, local=self.locales[0])
        evaluar_logros(self.user, 'visita')
        self.assertFalse(LogroUsuario.objects.filter(logro__slug='doble-hallazgo', nivel__gte=1).exists())
        progreso = LogroUsuario.objects.get(logro__slug='doble-hallazgo')
        self.assertEqual((progreso.progreso, progreso.nivel), (1, 0))

    def test_doble_hallazgo_y_coleccion(self):
        for local in self.locales[:3]:
            self.visitar(local)
        self.assertIn('doble-hallazgo', self.slugs(evaluar_logros(self.user, 'visita')))
        for local in self.locales[3:6]:
            self.visitar(local)
        self.assertIn('coleccion-en-marcha', self.slugs(evaluar_logros(self.user, 'visita')))

    def test_maestro_joyero_necesita_las_cinco_gemas(self):
        for local in self.locales[:4]:
            self.visitar(local)
        evaluar_logros(self.user, 'visita')
        self.assertFalse(LogroUsuario.objects.filter(logro__slug='maestro-joyero', nivel__gte=1).exists())
        self.visitar(self.locales[4])
        self.assertIn('maestro-joyero', self.slugs(evaluar_logros(self.user, 'visita')))

    def test_dos_locales_de_la_misma_gema_no_dan_maestro(self):
        self.visitar(self.locales[0])
        self.visitar(self.locales[5])  # otro Rubí
        evaluar_logros(self.user)
        self.assertEqual(LogroUsuario.objects.get(logro__slug='maestro-joyero').progreso, 1)

    def test_resena_verificada_requiere_visita(self):
        Resena.objects.create(usuario=self.user, local=self.locales[0], calificacion=4)
        evaluar_logros(self.user, 'resena')
        self.assertFalse(LogroUsuario.objects.filter(logro__slug='voz-verificada').exists())
        self.visitar(self.locales[0])
        self.assertIn('voz-verificada', self.slugs(evaluar_logros(self.user, 'resena')))

    def test_el_evento_filtra_reglas(self):
        self.visitar(self.locales[0])
        Resena.objects.create(usuario=self.user, local=self.locales[0], calificacion=5)
        self.assertEqual(self.slugs(evaluar_logros(self.user, 'resena')), {'voz-verificada'})

    def test_el_progreso_nunca_baja(self):
        for local in self.locales[:3]:
            self.visitar(local)
        evaluar_logros(self.user)
        Visita.objects.filter(local=self.locales[2]).delete()
        evaluar_logros(self.user)
        lu = LogroUsuario.objects.get(logro__slug='doble-hallazgo')
        self.assertEqual((lu.nivel, lu.progreso), (1, 3))

    def test_niveles_multiples(self):
        logro = Logro.objects.get(slug='primera-joya')
        logro.umbrales = [1, 2, 3]
        logro.save()
        self.visitar(self.locales[0])
        self.assertEqual(evaluar_logros(self.user, 'visita')[0].nivel_anterior, 0)
        LogroUsuario.objects.update(visto=True)
        self.visitar(self.locales[1])
        cambio = [c for c in evaluar_logros(self.user, 'visita') if c.logro.slug == 'primera-joya'][0]
        self.assertEqual((cambio.nivel_anterior, cambio.nivel), (1, 2))
        self.assertFalse(LogroUsuario.objects.get(logro=logro).visto)

    def test_logro_inactivo_o_fuera_de_fecha_no_cuenta(self):
        self.visitar(self.locales[0])
        Logro.objects.filter(slug='primera-joya').update(activo=False)
        Logro.objects.filter(slug='rubi-encontrado').update(fin=timezone.now() - datetime.timedelta(days=1))
        self.assertEqual(evaluar_logros(self.user, 'visita'), [])

    def test_logros_son_por_usuario(self):
        otro = User.objects.create_user('beto', password='pw12345678')
        self.visitar(self.locales[0])
        evaluar_logros(self.user)
        self.assertEqual(evaluar_logros(otro), [])

    def test_consultas_no_crecen_con_el_catalogo(self):
        self.visitar(self.locales[0])
        with CaptureQueriesContext(connection) as ctx:
            evaluar_logros(self.user, 'visita')
        self.assertLess(len(ctx), 40)


class RecalcularTests(BaseLogros):
    def test_recalcular_otorga_y_marca_vistos(self):
        self.visitar(self.locales[0])
        call_command('recalcular_logros', '--marcar-vistos', stdout=StringIO())
        self.assertTrue(LogroUsuario.objects.filter(nivel__gte=1).exists())
        self.assertFalse(LogroUsuario.objects.filter(nivel__gte=1, visto=False).exists())


class SeedDemoTests(BaseLogros):
    def test_requiere_modo_demo(self):
        from django.core.management.base import CommandError
        with override_settings(DEBUG=False, MODO_DEMO=False):
            with self.assertRaises(CommandError):
                call_command('seed_demo', stdout=StringIO())

    @override_settings(MODO_DEMO=True)
    def test_cubre_gemas_sin_local_y_es_repetible(self):
        Local.objects.filter(gema_principal__nombre__in=['Jade', 'Ámbar']).delete()
        call_command('seed_demo', stdout=StringIO())
        for nombre in ['Jade', 'Ámbar']:
            demo = Local.objects.get(gema_principal__nombre=nombre)
            self.assertTrue(demo.es_ficticio)
            self.assertTrue(CodigoQR.objects.filter(local=demo).exists())
        total = Local.objects.count()
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Local.objects.count(), total)


@override_settings(MODO_DEMO=False)
class IntegracionTests(BaseLogros):
    def setUp(self):
        self.client.login(username='ana', password='pw12345678')

    def test_escaneo_desbloquea_y_avisa_una_sola_vez(self):
        local = self.locales[0]
        url = f'/visitas/escanear/{local.qr.codigo_unico}/'
        r = self.client.post(url, follow=True)
        # La pantalla de celebración los lista; la hoja animada sale en la siguiente pantalla
        self.assertContains(r, 'Primera joya')
        self.assertNotContains(r, 'id="hojaLogro"')
        self.assertContains(self.client.get(f'/local/{local.slug}/'), 'id="hojaLogro"')
        self.assertTrue(LogroUsuario.objects.filter(usuario=self.user, logro__slug='rubi-encontrado').exists())
        r = self.client.post(url, follow=True)  # mismo día: no repite
        self.assertEqual(LogroUsuario.objects.filter(usuario=self.user, nivel__gte=1).count(), 2)

    def test_resena_dispara_voz_verificada(self):
        local = self.locales[0]
        self.client.post(f'/visitas/escanear/{local.qr.codigo_unico}/')
        r = self.client.post(f'/visitas/resena/{local.slug}/', {'calificacion': 4, 'comentario': 'rico'}, follow=True)
        self.assertTrue(LogroUsuario.objects.filter(usuario=self.user, logro__slug='voz-verificada', nivel__gte=1).exists())

    def test_pasaporte_muestra_logros(self):
        local = self.locales[0]
        self.client.post(f'/visitas/escanear/{local.qr.codigo_unico}/')
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, 'Primera joya')


from locales.models import Mood  # noqa: E402
from .models import BusquedaMood  # noqa: E402

DATOS_REGISTRO = {
    'username': 'nuevo', 'email': 'n@x.com', 'password1': 'Clave-segura-8271', 'password2': 'Clave-segura-8271',
}


class Fase3bBase(BaseLogros):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mood = Mood.objects.create(nombre='Tranquilo')
        cls.mood2 = Mood.objects.create(nombre='Social')
        for local in cls.locales:
            local.moods.add(cls.mood)


@override_settings(MODO_DEMO=False)
class RegistroMoodTests(Fase3bBase):
    def test_registro_con_mood_da_primer_destello(self):
        r = self.client.post('/cuenta/registro/', {**DATOS_REGISTRO, 'mood_favorito': self.mood.pk}, follow=True)
        u = User.objects.get(username='nuevo')
        self.assertEqual(u.perfilusuario.mood_favorito, self.mood)
        self.assertTrue(LogroUsuario.objects.filter(usuario=u, logro__slug='primer-destello', nivel=1).exists())
        self.assertContains(r, 'id="hojaLogro"')
        self.assertContains(r, 'Primer destello')

    def test_mood_es_opcional(self):
        self.client.post('/cuenta/registro/', DATOS_REGISTRO)
        u = User.objects.get(username='nuevo')
        self.assertIsNone(u.perfilusuario.mood_favorito)
        self.assertFalse(LogroUsuario.objects.filter(usuario=u, logro__slug='primer-destello').exists())

    def test_elegir_mood_despues_en_el_perfil_da_primer_destello(self):
        self.client.post('/cuenta/registro/', DATOS_REGISTRO)
        u = User.objects.get(username='nuevo')
        datos = {'nombre_explorador': u.perfilusuario.nombre_explorador or 'Nuevo',
                 'first_name': '', 'last_name': '', 'email': u.email, 'avatar': u.perfilusuario.avatar}
        # Guardar el perfil sin mood todavía no lo da...
        self.client.post('/cuenta/perfil/editar/', {**datos, 'mood_favorito': ''})
        self.assertFalse(LogroUsuario.objects.filter(usuario=u, logro__slug='primer-destello').exists())
        # ...elegirlo después, sí (y se celebra con la hoja del logro).
        r = self.client.post('/cuenta/perfil/editar/', {**datos, 'mood_favorito': self.mood.pk}, follow=True)
        self.assertTrue(LogroUsuario.objects.filter(usuario=u, logro__slug='primer-destello', nivel=1).exists())
        self.assertContains(r, 'Primer destello')


@override_settings(MODO_DEMO=False)
class BusquedaMoodTests(Fase3bBase):
    def setUp(self):
        self.client.login(username='ana', password='pw12345678')

    def buscar(self):
        return self.client.get(f'/explorar/?mood={self.mood.slug}')

    def test_url_explorar(self):
        self.assertEqual(self.buscar().status_code, 200)

    def test_un_registro_por_dia(self):
        self.buscar(); self.buscar(); self.buscar()
        self.assertEqual(BusquedaMood.objects.filter(usuario=self.user).count(), 1)

    def test_tres_dias_distintos_dan_lupa(self):
        from unittest import mock
        for dia in (1, 2, 3):
            fecha = timezone.now().replace(year=2026, month=3, day=dia, hour=12)
            with mock.patch('django.utils.timezone.now', return_value=fecha):
                self.buscar()
        self.assertEqual(BusquedaMood.objects.filter(usuario=self.user).count(), 3)
        self.assertTrue(LogroUsuario.objects.filter(usuario=self.user, logro__slug='con-lupa-en-mano', nivel=1).exists())

    def test_dos_dias_no_bastan(self):
        from unittest import mock
        for dia in (1, 2):
            fecha = timezone.now().replace(year=2026, month=3, day=dia, hour=12)
            with mock.patch('django.utils.timezone.now', return_value=fecha):
                self.buscar()
        self.assertFalse(LogroUsuario.objects.filter(usuario=self.user, logro__slug='con-lupa-en-mano', nivel__gte=1).exists())

    def test_anonimo_y_mood_inexistente_no_registran(self):
        self.client.logout()
        self.buscar()
        self.client.login(username='ana', password='pw12345678')
        self.client.get('/explorar/?mood=no-existe')
        self.assertEqual(BusquedaMood.objects.count(), 0)


@override_settings(MODO_DEMO=False)
class InvitacionTests(Fase3bBase):
    def test_codigo_unico_generado(self):
        a = User.objects.create_user('a1', password='pw12345678').perfilusuario
        b = User.objects.create_user('b1', password='pw12345678').perfilusuario
        self.assertEqual(len(a.codigo_invitacion), 6)
        self.assertNotEqual(a.codigo_invitacion, b.codigo_invitacion)

    def registrar(self, codigo):
        self.client.logout()
        return self.client.post(f'/cuenta/registro/?inv={codigo}', DATOS_REGISTRO)

    def test_invitado_queda_ligado(self):
        self.registrar(self.user.perfilusuario.codigo_invitacion.lower())
        nuevo = User.objects.get(username='nuevo')
        self.assertEqual(nuevo.perfilusuario.invitado_por, self.user)

    def test_codigo_inexistente_se_ignora(self):
        self.registrar('ZZZZZZ')
        self.assertIsNone(User.objects.get(username='nuevo').perfilusuario.invitado_por)

    def test_registrarse_no_basta_ni_vale_la_primera_visita_sin_invitacion(self):
        self.registrar(self.user.perfilusuario.codigo_invitacion)
        evaluar_logros(self.user, 'referido')
        self.assertFalse(LogroUsuario.objects.filter(usuario=self.user, logro__slug='guia-de-joyas', nivel__gte=1).exists())

    def test_primera_visita_del_invitado_desbloquea_al_invitador(self):
        self.registrar(self.user.perfilusuario.codigo_invitacion)
        local = self.locales[0]
        url = f'/visitas/escanear/{local.qr.codigo_unico}/'
        self.client.post(url)
        lu = LogroUsuario.objects.get(usuario=self.user, logro__slug='guia-de-joyas')
        self.assertEqual((lu.nivel, lu.progreso, lu.visto), (1, 1, False))
        self.client.post(f'/visitas/escanear/{self.locales[1].qr.codigo_unico}/')
        self.assertEqual(LogroUsuario.objects.get(pk=lu.pk).progreso, 1)

    def test_no_hay_auto_invitacion(self):
        propio = self.user.perfilusuario
        propio.invitado_por = self.user
        propio.save()
        self.visitar(self.locales[0])
        evaluar_logros(self.user, 'referido')
        self.assertFalse(LogroUsuario.objects.filter(usuario=self.user, logro__slug='guia-de-joyas', nivel__gte=1).exists())

    def test_invitacion_y_local_referente_conviven(self):
        self.client.logout()
        local = self.locales[0]
        self.client.post(f'/cuenta/registro/?inv={self.user.perfilusuario.codigo_invitacion}&ref={local.slug}', DATOS_REGISTRO)
        p = User.objects.get(username='nuevo').perfilusuario
        self.assertEqual((p.invitado_por, p.referido_por), (self.user, local))

    def test_pasaporte_muestra_enlace(self):
        self.client.login(username='ana', password='pw12345678')
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, f'?inv={self.user.perfilusuario.codigo_invitacion}')


from django.urls import reverse  # noqa: E402
from .presentacion import catalogo_de, item_de_logro, pendientes_de  # noqa: E402


@override_settings(MODO_DEMO=False)
class HojaYPasaporteTests(Fase3bBase):
    def setUp(self):
        self.client.login(username='ana', password='pw12345678')
        self.home = '/'

    def desbloquear(self, n=1):
        for local in self.locales[:n]:
            self.visitar(local)
        evaluar_logros(self.user)

    def test_sin_logros_no_hay_hoja_ni_punto(self):
        r = self.client.get(self.home)
        self.assertNotContains(r, 'id="hojaLogro"')
        self.assertNotContains(r, 'jo-dot')

    def test_anonimo_no_ve_hoja(self):
        self.desbloquear()
        self.client.logout()
        self.assertNotContains(self.client.get(self.home), 'id="hojaLogro"')

    def test_hoja_y_punto_aparecen_con_logro_sin_ver(self):
        self.desbloquear()
        r = self.client.get(self.home)
        self.assertContains(r, 'id="hojaLogro"')
        self.assertContains(r, 'jo-dot')

    def test_hoja_muestra_primero_el_mas_comun_y_tope_de_3(self):
        self.desbloquear(6)  # primera-joya, 5 gemas, doble hallazgo, colección, maestro...
        items = pendientes_de(self.user)
        self.assertGreater(len(items), 3)
        rarezas = [i['logro'].rareza for i in items]
        orden = {'comun': 0, 'poco_comun': 1, 'raro': 2, 'epico': 3}
        self.assertEqual(rarezas, sorted(rarezas, key=orden.get))
        r = self.client.get(self.home)
        self.assertContains(r, 'Siguiente (2 más)')
        self.assertContains(r, 'jo-dot')

    def test_cerrar_marca_vista_y_no_repite(self):
        self.desbloquear()
        ids = ','.join(str(i['pk']) for i in pendientes_de(self.user))
        r = self.client.post(reverse('logros:vistos'), {'ids': ids})
        self.assertEqual((r.status_code, r.content), (200, b''))
        self.assertFalse(LogroUsuario.objects.filter(usuario=self.user, nivel__gte=1, visto=False).exists())
        self.assertNotContains(self.client.get(self.home), 'id="hojaLogro"')

    def test_siguiente_devuelve_la_hoja_del_resto(self):
        self.desbloquear(6)
        items = pendientes_de(self.user)[:3]
        r = self.client.post(reverse('logros:vistos'), {
            'ids': items[0]['pk'], 'resto': f"{items[1]['pk']},{items[2]['pk']}"})
        self.assertContains(r, items[1]['nombre'])
        self.assertContains(r, 'Siguiente (1 más)')
        self.assertTrue(LogroUsuario.objects.get(pk=items[0]['pk']).visto)
        self.assertFalse(LogroUsuario.objects.get(pk=items[1]['pk']).visto)

    def test_cerrar_con_fondo_o_escape_solo_descarta_el_actual(self):
        # Antes, tocar fuera de la hoja marcaba como vistos todos los logros de la cola.
        self.desbloquear(6)
        items = pendientes_de(self.user)[:3]
        r = self.client.get(self.home)
        resto = f"{items[1]['pk']},{items[2]['pk']}"
        self.assertContains(r, f'"ids": "{items[0]["pk"]}", "resto": "{resto}"', count=1)
        self.assertContains(r, '1 de 3')
        self.assertNotContains(r, f'"ids": "{items[0]["pk"]},')

    def test_siguiente_avanza_el_contador(self):
        self.desbloquear(6)
        items = pendientes_de(self.user)[:3]
        r = self.client.post(reverse('logros:vistos'), {
            'ids': items[0]['pk'], 'resto': f"{items[1]['pk']},{items[2]['pk']}", 'posicion': '1', 'total': '3'})
        self.assertContains(r, '2 de 3')
        r = self.client.post(reverse('logros:vistos'), {
            'ids': items[1]['pk'], 'resto': items[2]['pk'], 'posicion': '2', 'total': '3'})
        self.assertContains(r, '3 de 3')
        self.assertContains(r, '>Cerrar</button>')

    def test_no_se_marcan_logros_ajenos(self):
        otro = User.objects.create_user('beto', password='pw12345678')
        self.visitar(self.locales[0], otro)
        evaluar_logros(otro)
        ajenos = list(LogroUsuario.objects.filter(usuario=otro).values_list('pk', flat=True))
        self.client.post(reverse('logros:vistos'), {'ids': ','.join(map(str, ajenos))})
        self.assertFalse(LogroUsuario.objects.filter(usuario=otro, nivel__gte=1, visto=True).exists())

    def test_requiere_login_y_post(self):
        self.assertEqual(self.client.get(reverse('logros:vistos')).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(reverse('logros:vistos'), {'ids': '1'}).status_code, 302)

    def test_respuesta_htmx_no_consulta_pendientes(self):
        self.desbloquear()
        r = self.client.get('/explorar/', HTTP_HX_REQUEST='true')
        self.assertNotContains(r, 'id="hojaLogro"')
        self.assertTrue(LogroUsuario.objects.filter(usuario=self.user, visto=False).exists())

    def test_pasaporte_muestra_la_hoja_y_etiqueta_nuevo_una_sola_vez(self):
        self.desbloquear()
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, 'jo-logro-nuevo')
        self.assertContains(r, 'id="hojaLogro"')  # la animación también sale aquí
        r2 = self.client.get('/cuenta/pasaporte/')
        self.assertNotContains(r2, 'jo-logro-nuevo')
        self.assertNotContains(r2, 'id="hojaLogro"')
        self.assertNotContains(r2, 'jo-dot')

    def test_pasaporte_estados_y_contador(self):
        self.visitar(self.locales[0]); self.visitar(self.locales[1])
        evaluar_logros(self.user)
        cat = catalogo_de(self.user)
        por_slug = {i['logro'].slug: i for f in cat['familias'] for i in f['items']}
        self.assertEqual(por_slug['primera-joya']['estado'], 'desbloqueada')
        self.assertEqual(por_slug['doble-hallazgo']['estado'], 'progreso')
        self.assertEqual(por_slug['doble-hallazgo']['cinta'], '2/3')
        self.assertEqual(por_slug['jade-encontrado']['estado'], 'bloqueada')
        self.assertEqual(cat['total'], 15)
        self.assertEqual(cat['desbloqueados'], 3)
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, '<strong>3</strong> de 15 desbloqueados', html=False)
        self.assertContains(r, 'Llevas 2 de 3')

    def test_logro_secreto_se_oculta_hasta_desbloquearse(self):
        logro = Logro.objects.get(slug='jade-encontrado')
        logro.secreto = True
        logro.save()
        item = item_de_logro(logro)
        self.assertEqual((item['estado'], item['nombre']), ('secreta', '???'))
        self.assertNotIn('Jade', item['descripcion'])

    def test_color_de_logro_de_gema_viene_de_la_gema(self):
        self.visitar(self.locales[1])  # Zafiro
        evaluar_logros(self.user)
        zaf = [i for i in pendientes_de(self.user) if i['logro'].slug == 'zafiro-encontrado'][0]
        self.assertEqual(zaf['color'], '#0F52BA')

    def test_consultas_de_la_hoja_son_constantes(self):
        self.desbloquear(6)
        with CaptureQueriesContext(connection) as c1:
            self.client.get(self.home)
        for i in range(3):
            Logro.objects.create(slug=f'extra{i}', nombre='E', familia='gemas', regla='visitas_totales',
                                 umbrales=[1], descripcion='x')
        evaluar_logros(self.user)
        with CaptureQueriesContext(connection) as c2:
            self.client.get(self.home)
        self.assertLessEqual(len(c2), len(c1) + 1)


from django.contrib.staticfiles import finders  # noqa: E402
from .presentacion import animacion_de  # noqa: E402


class AnimacionesTests(Fase3bBase):
    def anim(self, slug):
        return animacion_de(Logro.objects.get(slug=slug))

    def test_rareza_y_familia_eligen_la_animacion(self):
        casos = {
            'primera-joya': 'logro_destello_primeros_pasos',
            'rubi-encontrado': 'logro_destello_gemas',
            'ambar-encontrado': 'logro_destello_gemas',
            'doble-hallazgo': 'logro_hallazgo',
            'voz-verificada': 'logro_hallazgo',
            'coleccion-en-marcha': 'logro_fanfarria',
            'guia-de-joyas': 'logro_fanfarria',
            'maestro-joyero': 'logro_coronacion',
        }
        for slug, base in casos.items():
            a = self.anim(slug)
            self.assertEqual(a['video'], f'anim/{base}.webm', slug)
            self.assertEqual(a['poster'], f'anim/{base}_poster.webp', slug)

    def test_destello_por_familia(self):
        for familia, esperado in [('exploracion', 'exploracion'), ('comunidad', 'comunidad'),
                                  ('constancia', 'primeros_pasos'), ('temporada', 'primeros_pasos')]:
            logro = Logro(slug='t', nombre='t', familia=familia, rareza='comun', regla='visitas_totales', umbrales=[1])
            self.assertEqual(animacion_de(logro)['video'], f'anim/logro_destello_{esperado}.webm')

    def test_todos_los_archivos_existen(self):
        for slug in Logro.objects.values_list('slug', flat=True):
            a = self.anim(slug)
            self.assertIsNotNone(finders.find(a['video']), a['video'])
            self.assertIsNotNone(finders.find(a['poster']), a['poster'])

    def test_la_insignia_entra_segun_la_plantilla(self):
        self.assertEqual(self.anim('primera-joya')['retardo'], '0.25s')
        self.assertEqual(self.anim('doble-hallazgo')['retardo'], '1.9s')
        self.assertEqual(self.anim('maestro-joyero')['retardo'], '1.25s')

    @override_settings(MODO_DEMO=False)
    def test_la_hoja_pinta_video_y_poster(self):
        self.client.login(username='ana', password='pw12345678')
        self.visitar(self.locales[0])
        evaluar_logros(self.user)
        r = self.client.get('/')
        self.assertContains(r, '<video class="jo-sheet-video"')
        self.assertContains(r, 'logro_destello_primeros_pasos.webm')
        self.assertContains(r, 'logro_destello_primeros_pasos_poster.webp')
        self.assertContains(r, '--retardo: 0.25s')


from django.template.loader import render_to_string  # noqa: E402
from .presentacion import imagen_de  # noqa: E402


class IlustracionesTests(Fase3bBase):
    def pintar(self, item, size=84):
        return render_to_string('logros/_insignia.html', {'item': item, 'size': size})

    def test_cada_logro_del_catalogo_tiene_su_ilustracion(self):
        for slug in Logro.objects.values_list('slug', flat=True):
            self.assertEqual(imagen_de(slug), f'logros/{slug}.webp', slug)
            self.assertIsNotNone(finders.find(f'logros/{slug}.webp'), slug)

    def test_las_ilustraciones_son_512_con_transparencia(self):
        from PIL import Image
        for slug in Logro.objects.values_list('slug', flat=True):
            im = Image.open(finders.find(f'logros/{slug}.webp'))
            self.assertEqual(im.size, (512, 512), slug)
            self.assertEqual(im.mode, 'RGBA', slug)
            self.assertEqual(im.getpixel((0, 0))[3], 0, slug)

    def test_primera_joya_y_primer_destello_no_estan_intercambiados(self):
        # primer-destello es la estrella con gema; primera-joya la roca con cristales (no se confunden por tamaño de archivo)
        from PIL import Image
        a = Image.open(finders.find('logros/primer-destello.webp')).convert('RGBA')
        b = Image.open(finders.find('logros/primera-joya.webp')).convert('RGBA')
        # la roca es gris en la parte baja; la estrella, anaranjada
        px_a = a.getpixel((256, 300))
        px_b = b.getpixel((200, 400))
        self.assertGreater(px_a[0] - px_a[2], 60)           # naranja/amarillo
        self.assertLess(abs(px_b[0] - px_b[2]), 40)         # gris

    def test_sin_ilustracion_se_conserva_la_gema_con_icono(self):
        logro = Logro(slug='sin-imagen', nombre='Sin imagen', familia='constancia', rareza='comun',
                      regla='visitas_totales', umbrales=[1], icono='flame')
        html = self.pintar(item_de_logro(logro))
        self.assertIn('jo-ins-marco', html)
        self.assertNotIn('jo-ins-arte', html)

    def test_con_ilustracion_no_hay_marco_por_rareza(self):
        for slug in ('rubi-encontrado', 'coleccion-en-marcha', 'maestro-joyero'):
            lu = LogroUsuario(usuario=self.user, logro=Logro.objects.get(slug=slug), nivel=1, progreso=1)
            html = self.pintar(item_de_logro(lu.logro, lu, {}))
            self.assertIn(f'logros/{slug}.webp', html)
            self.assertNotIn('jo-ins-marco', html)
            self.assertNotIn('<polygon', html)

    def test_estados_de_la_insignia_con_ilustracion(self):
        logro = Logro.objects.get(slug='doble-hallazgo')
        sin = self.pintar(item_de_logro(logro))
        self.assertIn('jo-ins-bloqueada', sin)
        self.assertIn('jo-ins-candado', sin)
        self.assertNotIn('jo-ins-rareza', sin)
        prog = self.pintar(item_de_logro(logro, LogroUsuario(usuario=self.user, logro=logro, nivel=0, progreso=2)))
        self.assertIn('jo-ins-progreso', prog)
        self.assertIn('jo-ins-anillo-svg', prog)
        self.assertIn('2/3', prog)
        ok = self.pintar(item_de_logro(logro, LogroUsuario(usuario=self.user, logro=logro, nivel=1, progreso=3)))
        self.assertIn('jo-ins-desbloqueada', ok)
        self.assertIn('jo-ins-rareza-poco_comun', ok)
        self.assertNotIn('jo-ins-candado', ok)

    def test_logro_comun_desbloqueado_no_lleva_distintivo_de_rareza(self):
        logro = Logro.objects.get(slug='rubi-encontrado')
        ok = self.pintar(item_de_logro(logro, LogroUsuario(usuario=self.user, logro=logro, nivel=1, progreso=1), {}))
        self.assertNotIn('jo-ins-rareza', ok)

    def test_logro_secreto_bloqueado_no_revela_su_nombre_en_la_insignia(self):
        logro = Logro.objects.get(slug='maestro-joyero')
        logro.secreto = True
        html = self.pintar(item_de_logro(logro))
        self.assertIn('jo-ins-secreta', html)
        self.assertIn('aria-label="???"', html)
        self.assertNotIn('Maestro', html)
        self.assertNotIn('maestro-joyero', html)  # ni la ruta de la imagen


from usuarios.pasaporte import proxima_meta, rango_de  # noqa: E402


class PasaporteRediseñoTests(BaseLogros):
    def setUp(self):
        self.client.login(username='ana', password='pw12345678')

    def test_rangos_por_gemas(self):
        self.assertEqual(rango_de(0)['nombre'], 'Explorador novato')
        self.assertEqual((rango_de(0)['siguiente'], rango_de(0)['faltan']), ('Buscador de joyas', 1))
        self.assertEqual(rango_de(4)['nombre'], 'Cazador de gemas')
        self.assertEqual(rango_de(4)['faltan'], 2)
        self.assertEqual(rango_de(12)['nombre'], 'Leyenda joyera')
        self.assertIsNone(rango_de(12)['siguiente'])

    def test_usuario_nuevo_ve_estado_vacio(self):
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, 'Tu colección empieza aquí')
        self.assertContains(r, 'Explorador novato')
        self.assertContains(r, '0 de 5 tipos')

    def test_coleccion_carnet_y_meta(self):
        self.visitar(self.locales[0]); self.visitar(self.locales[5]); self.visitar(self.locales[1])
        evaluar_logros(self.user)
        r = self.client.get('/cuenta/pasaporte/')
        self.assertContains(r, '2 de 5 tipos')
        self.assertContains(r, '×2')  # dos locales Rubí
        self.assertContains(r, 'Cazador de gemas')
        self.assertContains(r, 'Tu próxima meta')
        self.assertContains(r, 'Local extra')
        self.assertNotContains(r, 'Tu colección empieza aquí')

    def test_meta_prefiere_el_logro_mas_avanzado(self):
        self.visitar(self.locales[0]); self.visitar(self.locales[1])
        evaluar_logros(self.user)
        meta = proxima_meta(catalogo_de(self.user))
        self.assertEqual(meta['estado'], 'progreso')
        self.assertEqual(meta['logro'].slug, 'doble-hallazgo')  # 2 de 3 = 66 %


# ---------- Palabra de explorador (Quiero ir cumplidos) ----------

class PalabraDeExploradorTests(BaseLogros):
    def test_sube_de_nivel_con_los_quiero_ir_cumplidos(self):
        from usuarios.models import QuieroIr
        logro = Logro.objects.get(slug='palabra-de-explorador')
        self.assertEqual((logro.umbrales, logro.activo), ([1, 5, 10], True))
        QuieroIr.objects.create(usuario=self.user, local=self.locales[0])  # pendiente: no cuenta
        self.assertNotIn('palabra-de-explorador', self.slugs(evaluar_logros(self.user, 'visita')))
        QuieroIr.objects.filter(usuario=self.user).update(fecha_cumplido=timezone.now())
        self.assertIn('palabra-de-explorador', self.slugs(evaluar_logros(self.user, 'visita')))
        self.assertEqual(LogroUsuario.objects.get(usuario=self.user, logro=logro).nivel, 1)
        for local in self.locales[1:5]:
            QuieroIr.objects.create(usuario=self.user, local=local, fecha_cumplido=timezone.now())
        evaluar_logros(self.user, 'visita')
        self.assertEqual(LogroUsuario.objects.get(usuario=self.user, logro=logro).nivel, 2)

    def test_escanear_un_pendiente_lo_desbloquea(self):
        from usuarios.models import QuieroIr
        local = self.locales[0]
        QuieroIr.objects.create(usuario=self.user, local=local)
        self.client.force_login(self.user)
        self.client.post(f'/visitas/escanear/{local.qr.codigo_unico}/')
        self.assertTrue(LogroUsuario.objects.filter(
            usuario=self.user, logro__slug='palabra-de-explorador', nivel=1).exists())