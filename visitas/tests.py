import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from fidelidad.models import ProgresoFidelidad, TarjetaFidelidad
from locales.models import Local, TipoGema
from usuarios.models import GemaColeccionada
from .models import Resena, Visita


class ResenaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.url = f'/visitas/resena/{cls.local.slug}/'

    def setUp(self):
        self.client.login(username='ana', password='pw12345678')

    def test_sin_visita_no_se_puede_reseñar(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Resena.objects.count(), 0)

    def test_abrir_el_formulario_no_crea_reseña(self):
        Visita.objects.create(usuario=self.user, local=self.local)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Resena.objects.count(), 0)

    def test_formulario_no_ofrece_opcion_en_blanco(self):
        Visita.objects.create(usuario=self.user, local=self.local)
        valores = [v for v, _ in self.client.get(self.url).context['form'].fields['calificacion'].choices]
        self.assertEqual(valores, [1, 2, 3, 4, 5])

    def test_post_sin_calificacion_no_crea_reseña(self):
        Visita.objects.create(usuario=self.user, local=self.local)
        r = self.client.post(self.url, {'comentario': 'hola'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Resena.objects.count(), 0)

    def test_post_valido_crea_y_luego_edita_la_misma_reseña(self):
        Visita.objects.create(usuario=self.user, local=self.local)
        r = self.client.post(self.url, {'calificacion': 4, 'comentario': 'bien'})
        self.assertRedirects(r, f'/local/{self.local.slug}/#resenas', fetch_redirect_response=False)
        self.assertEqual(Resena.objects.get().calificacion, 4)
        self.assertContains(self.client.get(self.url), 'Edita tu reseña')
        self.client.post(self.url, {'calificacion': 2, 'comentario': 'regular'})
        self.assertEqual(Resena.objects.count(), 1)
        self.assertEqual(Resena.objects.get().calificacion, 2)


def a_las(*args):
    """Congela 'ahora' en una fecha/hora UTC."""
    return mock.patch(
        'django.utils.timezone.now',
        return_value=datetime.datetime(*args, tzinfo=datetime.timezone.utc),
    )


class LimiteDiarioTests(TestCase):
    """El "1 visita por día" se reinicia a medianoche en Oaxaca, no en UTC."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.url = f'/visitas/escanear/{cls.local.qr.codigo_unico}/'

    def escanear_a_las(self, *utc):
        with a_las(*utc):
            self.client.force_login(self.user)
            self.client.post(self.url)

    def test_5pm_y_7pm_del_mismo_dia_local_cuentan_una_sola_visita(self):
        self.escanear_a_las(2026, 12, 8, 23, 30)   # 17:30 en Oaxaca (8 dic)
        self.escanear_a_las(2026, 12, 9, 1, 30)    # 19:30 en Oaxaca (8 dic)
        self.assertEqual(Visita.objects.count(), 1)

    def test_pasada_la_medianoche_local_ya_cuenta_otra_visita(self):
        self.escanear_a_las(2026, 12, 9, 1, 30)    # 19:30 en Oaxaca (8 dic)
        self.escanear_a_las(2026, 12, 9, 6, 30)    # 00:30 en Oaxaca (9 dic)
        self.assertEqual(Visita.objects.count(), 2)


class EscaneoTests(TestCase):
    """Escanear (GET) solo confirma; registrar la visita es un POST."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='Calle 1 #2',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.codigo = cls.local.qr.codigo_unico
        cls.url = f'/visitas/escanear/{cls.codigo}/'

    def test_anonimo_va_a_la_bienvenida(self):
        r = self.client.get(self.url)
        self.assertRedirects(r, f'/visitas/bienvenida/{self.codigo}/', fetch_redirect_response=False)
        self.client.post(self.url)
        self.assertEqual(Visita.objects.count(), 0)

    def test_get_muestra_confirmacion_y_no_registra(self):
        self.client.force_login(self.user)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Café Test')
        self.assertContains(r, 'Calle 1 #2')
        self.assertContains(r, 'Registrar mi visita')
        self.assertEqual(Visita.objects.count(), 0)
        self.assertEqual(GemaColeccionada.objects.count(), 0)

    def test_post_registra_visita_y_gema(self):
        self.client.force_login(self.user)
        r = self.client.post(self.url)
        self.assertRedirects(r, f'/visitas/registrada/{self.local.slug}/', fetch_redirect_response=False)
        self.assertEqual(Visita.objects.count(), 1)
        self.assertEqual(GemaColeccionada.objects.count(), 1)

    def test_celebracion_de_gema_nueva_y_luego_de_regreso(self):
        tarjeta = TarjetaFidelidad.objects.create(local=self.local, visitas_requeridas=3, recompensa_descripcion='Café')
        self.client.force_login(self.user)
        r = self.client.post(self.url, follow=True)
        self.assertContains(r, 'Ganaste la gema Rubí')
        self.assertContains(r, 'Es tu primera gema Rubí')
        self.assertContains(r, '+1 sello en tu tarjeta')
        self.assertContains(r, 'Te faltan 2 visitas para: Café.')
        self.assertContains(r, 'Escribir mi reseña')
        # Recargar la celebración no registra otra visita
        self.client.get(f'/visitas/registrada/{self.local.slug}/')
        self.assertEqual(Visita.objects.count(), 1)
        # Otro día, la misma joya: festejo de regreso, sin "gema nueva"
        Visita.objects.update(fecha_hora=timezone.now() - datetime.timedelta(days=1))
        r = self.client.post(self.url, follow=True)
        self.assertContains(r, '¡Qué gusto verte de vuelta!')
        self.assertContains(r, 'Es tu visita número 2')
        self.assertEqual(ProgresoFidelidad.objects.get(tarjeta=tarjeta).visitas_acumuladas, 2)

    def test_celebracion_sin_visita_reciente_lleva_a_la_ficha(self):
        self.client.force_login(self.user)
        r = self.client.get(f'/visitas/registrada/{self.local.slug}/')
        self.assertRedirects(r, f'/local/{self.local.slug}/', fetch_redirect_response=False)

    def test_la_celebracion_no_muestra_la_hoja_de_logros(self):
        from logros.management.commands.seed_logros import Command
        Command().handle()
        self.client.force_login(self.user)
        r = self.client.post(self.url, follow=True)
        self.assertContains(r, 'También desbloqueaste')
        self.assertContains(r, 'Primera joya')
        self.assertNotContains(r, 'id="hojaLogro"')
        # En la siguiente pantalla sí aparece la hoja animada
        self.assertContains(self.client.get(f'/local/{self.local.slug}/'), 'id="hojaLogro"')

    def test_me_deje_llevar_solo_si_sorprendeme_eligio_la_joya(self):
        from logros.management.commands.seed_logros import Command
        from logros.models import LogroUsuario
        Command().handle()
        self.client.force_login(self.user)
        self.client.post(self.url)
        self.assertFalse(Visita.objects.get().por_sorpresa)
        self.assertFalse(LogroUsuario.objects.filter(usuario=self.user, logro__slug='me-deje-llevar').exists())

        otro = Local.objects.create(
            nombre='Sorpresa', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=self.local.gema_principal,
        )
        self.client.get('/explorar/sorprendeme/')  # la única sin visitar es "Sorpresa"
        r = self.client.post(f'/visitas/escanear/{otro.qr.codigo_unico}/', follow=True)
        self.assertTrue(Visita.objects.get(local=otro).por_sorpresa)
        self.assertContains(r, 'Te dejaste llevar por Sorpréndeme')
        self.assertTrue(LogroUsuario.objects.filter(usuario=self.user, logro__slug='me-deje-llevar', nivel=1).exists())

    def test_la_sorpresa_caduca(self):
        otro = Local.objects.create(
            nombre='Sorpresa', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=self.local.gema_principal,
        )
        self.client.force_login(self.user)
        sesion = self.client.session
        hace_8_dias = timezone.localdate() - datetime.timedelta(days=8)
        sesion['sorpresas'] = {str(otro.pk): hace_8_dias.isoformat()}
        sesion.save()
        self.client.post(f'/visitas/escanear/{otro.qr.codigo_unico}/')
        self.assertFalse(Visita.objects.get(local=otro).por_sorpresa)

    def test_segundo_post_el_mismo_dia_no_duplica(self):
        self.client.force_login(self.user)
        self.client.post(self.url)
        self.client.post(self.url)
        self.assertEqual(Visita.objects.count(), 1)

    def test_get_el_mismo_dia_avisa_que_ya_visito(self):
        self.client.force_login(self.user)
        self.client.post(self.url)
        r = self.client.get(self.url)
        self.assertContains(r, 'Ya registraste tu visita')
        self.assertNotContains(r, 'Registrar mi visita')

    def test_fidelidad_suma_una_vez_por_visita(self):
        tarjeta = TarjetaFidelidad.objects.create(local=self.local, visitas_requeridas=3, recompensa_descripcion='Café')
        self.client.force_login(self.user)
        self.client.post(self.url)
        self.client.post(self.url)  # mismo día: no suma
        self.assertEqual(ProgresoFidelidad.objects.get(tarjeta=tarjeta).visitas_acumuladas, 1)


class QrPublicoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.codigo = cls.local.qr.codigo_unico
        cls.img = f'/visitas/qr/{cls.codigo}.png'
        cls.detalle = f'/local/{cls.local.slug}/'
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.staff = User.objects.create_user('staff', password='pw12345678', is_staff=True)

    def test_sin_modo_demo_el_detalle_no_muestra_qr_ni_simulacion(self):
        self.client.force_login(self.user)
        r = self.client.get(self.detalle)
        self.assertNotContains(r, self.img)
        self.assertNotContains(r, 'Simular escaneo')
        self.assertNotContains(r, f'/visitas/escanear/{self.codigo}/')
        self.assertContains(r, 'Escanea el QR que encuentras en el local')

    @override_settings(MODO_DEMO=True)
    def test_con_modo_demo_el_detalle_muestra_qr_y_simulacion(self):
        self.client.force_login(self.user)
        r = self.client.get(self.detalle)
        self.assertContains(r, self.img)
        self.assertContains(r, 'Simular escaneo')

    def test_imagen_qr_solo_para_staff(self):
        self.assertEqual(self.client.get(self.img).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.img).status_code, 404)
        self.client.force_login(self.staff)
        r = self.client.get(self.img)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/png')

    @override_settings(MODO_DEMO=True)
    def test_imagen_qr_abierta_en_modo_demo(self):
        self.assertEqual(self.client.get(self.img).status_code, 200)

    def test_el_qr_apunta_a_la_url_de_escaneo(self):
        from visitas import views
        capturado = {}
        real = views.qrcode.make

        def espia(texto, *a, **k):
            capturado['t'] = texto
            return real(texto, *a, **k)

        self.client.force_login(self.staff)
        with mock.patch.object(views.qrcode, 'make', espia):
            self.client.get(self.img)
        self.assertEqual(capturado['t'], f'http://testserver/visitas/escanear/{self.codigo}/')

    def test_admin_ofrece_enlace_al_qr(self):
        admin_user = User.objects.create_superuser('root', 'r@r.com', 'pw12345678')
        self.client.force_login(admin_user)
        self.assertContains(self.client.get('/admin/visitas/codigoqr/'), self.img)
        self.assertEqual(self.client.get('/admin/visitas/codigoqr/add/').status_code, 200)


from decimal import Decimal
from django.test import override_settings as _override
from visitas.ubicacion import distancia_metros


@_override(MODO_DEMO=False, VERIFICAR_UBICACION=True)
class UbicacionAlRegistrarTests(TestCase):
    """La visita solo se registra si el navegador confirma que el explorador está en el local."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Ópalo', color_hex='#A8C3BC')
        cls.local = Local.objects.create(
            nombre='Café Zócalo', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(0), horario_cierre=datetime.time(23, 59),
            dias_operacion='L-D', gema_principal=gema,
            latitud=Decimal('17.060800'), longitud=Decimal('-96.725300'),
        )
        cls.url = f'/visitas/escanear/{cls.local.qr.codigo_unico}/'
        cls.user = User.objects.create_user('ubicado', password='pw12345678')

    def setUp(self):
        self.client.login(username='ubicado', password='pw12345678')

    def registrar(self, **datos):
        return self.client.post(self.url, datos, follow=True)

    def test_distancia(self):
        # Zócalo de Oaxaca → Santo Domingo: ~590 m en línea recta
        self.assertAlmostEqual(distancia_metros(17.0608, -96.7253, 17.0657, -96.7232), 590, delta=60)

    def test_la_confirmacion_pide_la_ubicacion(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'name="lat"')
        self.assertContains(r, 'No la guardamos')

    def test_en_el_local_si_registra(self):
        self.registrar(lat='17.0609', lng='-96.7254', precision='25')
        self.assertTrue(Visita.objects.filter(usuario=self.user, local=self.local).exists())

    def test_gps_impreciso_pero_cerca_si_registra(self):
        # A ~250 m, pero con 120 m de precisión: el margen lo cubre.
        self.registrar(lat='17.0631', lng='-96.7253', precision='120')
        self.assertTrue(Visita.objects.exists())

    def test_lejos_no_registra(self):
        r = self.registrar(lat='17.0800', lng='-96.7100', precision='15')
        self.assertFalse(Visita.objects.exists())
        self.assertContains(r, 'Parece que estás a 2.')
        self.assertContains(r, 'name="lat"')      # vuelve a la confirmación

    def test_sin_ubicacion_no_registra(self):
        r = self.registrar()
        self.assertFalse(Visita.objects.exists())
        self.assertContains(r, 'Permite el acceso a tu ubicación')

    def test_datos_basura_o_demasiado_imprecisos(self):
        for datos in [dict(lat='abc', lng='-96.7253', precision='10'),
                      dict(lat='95', lng='-96.7253', precision='10'),
                      dict(lat='nan', lng='nan', precision='10')]:
            self.registrar(**datos)
        r = self.registrar(lat='17.0608', lng='-96.7253', precision='5000')
        self.assertContains(r, 'No pudimos ubicarte con precisión')
        self.assertFalse(Visita.objects.exists())

    @_override(MODO_DEMO=True)
    def test_en_modo_demo_avisa_pero_registra(self):
        r = self.registrar(lat='19.4326', lng='-99.1332', precision='10')   # CDMX
        self.assertTrue(Visita.objects.exists())
        self.assertContains(r, 'Modo demo')

    @_override(VERIFICAR_UBICACION=False)
    def test_se_puede_desactivar(self):
        self.registrar()
        self.assertTrue(Visita.objects.exists())

    def test_local_sin_coordenadas_no_se_verifica(self):
        Local.objects.filter(pk=self.local.pk).update(latitud=None, longitud=None)
        self.assertNotContains(self.client.get(self.url), 'name="lat"')
        self.registrar()
        self.assertTrue(Visita.objects.exists())


class BienvenidaAlEscanearTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Turquesa', color_hex='#40E0D0')
        cls.local = Local.objects.create(
            nombre='Café Bienvenida', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(0), horario_cierre=datetime.time(23, 59),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.tarjeta = TarjetaFidelidad.objects.create(
            local=cls.local, visitas_requeridas=3, recompensa_descripcion='Café', bienvenida_descripcion='Pan dulce',
        )
        cls.url = f'/visitas/escanear/{cls.local.qr.codigo_unico}/'
        cls.user = User.objects.create_user('nueva', password='pw12345678')

    def test_primera_visita_gana_la_bienvenida(self):
        self.client.login(username='nueva', password='pw12345678')
        self.assertContains(self.client.get(self.url), 'Regalo de bienvenida')
        r = self.client.post(self.url, follow=True)
        self.assertContains(r, 'Pan dulce')
        p = ProgresoFidelidad.objects.get(usuario=self.user)
        self.assertEqual((p.visitas_acumuladas, p.bienvenida_disponible), (1, True))
