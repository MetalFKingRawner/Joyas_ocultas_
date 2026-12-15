import os
import datetime

from django.contrib.auth.models import User
from django.test import TestCase

from locales.models import Local, TipoGema


class PanelAccesoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.url = f'/panel/{cls.local.slug}/'
        cls.normal = User.objects.create_user('normal', password='pw12345678')
        cls.staff = User.objects.create_user('staff', password='pw12345678', is_staff=True)

    def test_anonimo_es_enviado_al_login(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)
        self.assertIn('/cuenta/login/', r['Location'])

    def test_usuario_normal_recibe_403(self):
        self.client.login(username='normal', password='pw12345678')
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_staff_puede_ver_el_panel(self):
        self.client.login(username='staff', password='pw12345678')
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_enlace_al_panel_solo_para_staff(self):
        enlace = f'href="{self.url}"'
        self.assertNotContains(self.client.get(f'/local/{self.local.slug}/'), enlace)
        self.client.login(username='normal', password='pw12345678')
        self.assertNotContains(self.client.get(f'/local/{self.local.slug}/'), enlace)
        self.client.login(username='staff', password='pw12345678')
        self.assertContains(self.client.get(f'/local/{self.local.slug}/'), enlace)


from django.test import override_settings

from dashboard.models import AccesoNegocio
from fidelidad.models import Canje, ProgresoFidelidad, TarjetaFidelidad
from visitas.models import Visita


class PanelNegocioTests(TestCase):
    """Cuentas de negocio: cada dueño ve y administra solo sus locales."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Jade', color_hex='#00A86B')
        datos = dict(descripcion_corta='x', historia='x', direccion='x',
                     horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
                     dias_operacion='L-D', gema_principal=gema)
        cls.local = Local.objects.create(nombre='Café Dueño', **datos)
        cls.otro = Local.objects.create(nombre='Otro Local', **datos)
        cls.dueno = User.objects.create_user('dueno', password='pw12345678')
        cls.vecino = User.objects.create_user('vecino', password='pw12345678')
        cls.cliente = User.objects.create_user('cliente', password='pw12345678')
        AccesoNegocio.objects.create(usuario=cls.dueno, local=cls.local)
        AccesoNegocio.objects.create(usuario=cls.vecino, local=cls.otro)
        cls.tarjeta = TarjetaFidelidad.objects.create(local=cls.local, visitas_requeridas=3, recompensa_descripcion='Un café')

    def entrar(self, usuario):
        self.client.login(username=usuario, password='pw12345678')

    def test_el_dueno_ve_todas_las_secciones_de_su_local(self):
        self.entrar('dueno')
        for seccion in ['', 'resenas/', 'fidelidad/', 'qr/', 'editar/']:
            with self.subTest(seccion=seccion):
                self.assertEqual(self.client.get(f'/panel/{self.local.slug}/{seccion}').status_code, 200)

    def test_el_dueno_no_puede_abrir_el_panel_de_otro_local(self):
        self.entrar('dueno')
        for seccion in ['', 'resenas/', 'fidelidad/', 'qr/', 'editar/']:
            with self.subTest(seccion=seccion):
                self.assertEqual(self.client.get(f'/panel/{self.otro.slug}/{seccion}').status_code, 403)

    def test_inicio_lleva_directo_a_su_unico_local(self):
        self.entrar('dueno')
        self.assertRedirects(self.client.get('/panel/'), f'/panel/{self.local.slug}/')

    def test_inicio_sin_negocio_invita_a_postularse(self):
        self.entrar('cliente')
        self.assertContains(self.client.get('/panel/'), 'aún no está ligada a un negocio')

    def test_menu_y_ficha_muestran_el_panel_al_dueno(self):
        self.entrar('dueno')
        r = self.client.get(f'/local/{self.local.slug}/')
        self.assertContains(r, 'Mi negocio')
        self.assertContains(r, f'href="/panel/{self.local.slug}/"')
        self.assertNotContains(self.client.get(f'/local/{self.otro.slug}/'), f'href="/panel/{self.otro.slug}/"')

    def test_estadisticas_del_periodo(self):
        Visita.objects.create(usuario=self.cliente, local=self.local)
        Visita.objects.create(usuario=self.vecino, local=self.otro)
        self.entrar('dueno')
        r = self.client.get(f'/panel/{self.local.slug}/?dias=30')
        self.assertEqual(r.context['total'], 1)
        self.assertEqual(r.context['unicos'], 1)
        self.assertEqual(r.context['nuevos'], 1)
        self.assertEqual(r.context['dias'], 30)

    def test_entregar_recompensa_en_caja(self):
        progreso = ProgresoFidelidad.objects.create(usuario=self.cliente, tarjeta=self.tarjeta, visitas_acumuladas=3)
        self.entrar('dueno')
        url = f'/panel/{self.local.slug}/fidelidad/'
        self.assertContains(self.client.get(url), 'Premios por entregar')
        r = self.client.post(url, {'accion': 'entregar', 'progreso': progreso.pk}, follow=True)
        self.assertContains(r, 'Entregaste')  # noqa
        progreso.refresh_from_db()
        self.assertEqual((progreso.visitas_acumuladas, progreso.recompensas_canjeadas), (0, 1))
        canje = Canje.objects.get()
        self.assertEqual((canje.usuario, canje.confirmado_por, canje.recompensa), (self.cliente, self.dueno, 'Un café'))
        # Doble clic: no se entrega dos veces.
        self.client.post(url, {'accion': 'entregar', 'progreso': progreso.pk})
        self.assertEqual(Canje.objects.count(), 1)

    def test_no_puede_entregar_recompensas_de_otro_local(self):
        tarjeta_otro = TarjetaFidelidad.objects.create(local=self.otro, visitas_requeridas=3, recompensa_descripcion='Pan')
        progreso = ProgresoFidelidad.objects.create(usuario=self.cliente, tarjeta=tarjeta_otro, visitas_acumuladas=3)
        self.entrar('dueno')
        r = self.client.post(f'/panel/{self.local.slug}/fidelidad/', {'accion': 'entregar', 'progreso': progreso.pk})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Canje.objects.exists())

    def test_configurar_la_tarjeta(self):
        self.entrar('dueno')
        url = f'/panel/{self.local.slug}/fidelidad/'
        self.client.post(url, {'accion': 'tarjeta', 'recompensa_descripcion': 'Postre gratis', 'visitas_requeridas': 5, 'activa': 'on'})
        self.tarjeta.refresh_from_db()
        self.assertEqual((self.tarjeta.recompensa_descripcion, self.tarjeta.visitas_requeridas), ('Postre gratis', 5))
        r = self.client.post(url, {'accion': 'tarjeta', 'recompensa_descripcion': 'x', 'visitas_requeridas': 1})
        self.assertContains(r, 'jo-pn-error')

    def test_editar_la_ficha_sin_tocar_nombre_ni_gema(self):
        self.entrar('dueno')
        r = self.client.post(f'/panel/{self.local.slug}/editar/', {
            'nombre': 'Hackeado', 'descripcion_corta': 'Café de olla y pan', 'historia': 'Nació en 1990.',
            'direccion': 'Calle 5', 'telefono': '9511234567', 'google_maps_url': '',
            'dias_operacion': 'Lun-Sáb', 'horario_apertura': '08:00', 'horario_cierre': '21:00', 'rango_precio': '$$',
        })
        self.assertRedirects(r, f'/panel/{self.local.slug}/editar/')
        self.local.refresh_from_db()
        self.assertEqual(self.local.nombre, 'Café Dueño')
        self.assertEqual(self.local.descripcion_corta, 'Café de olla y pan')
        self.assertEqual(self.local.horario_apertura, datetime.time(8))

    @override_settings(MODO_DEMO=False)
    def test_qr_descargable_solo_para_su_negocio(self):
        url = f'/visitas/qr/{self.local.qr.codigo_unico}.png'
        self.entrar('vecino')
        self.assertEqual(self.client.get(url).status_code, 404)
        self.entrar('dueno')
        r = self.client.get(url + '?descargar=1')
        self.assertEqual(r['Content-Type'], 'image/png')
        self.assertIn('attachment', r['Content-Disposition'])

    def test_las_visitas_del_equipo_no_cuentan(self):
        self.entrar('dueno')
        url = f'/visitas/escanear/{self.local.qr.codigo_unico}/'
        self.assertContains(self.client.get(url), 'Eres parte del equipo')
        self.client.post(url)
        self.assertFalse(Visita.objects.filter(usuario=self.dueno).exists())
        # En otro local sí es un explorador más.
        self.client.post(f'/visitas/escanear/{self.otro.qr.codigo_unico}/')
        self.assertTrue(Visita.objects.filter(usuario=self.dueno, local=self.otro).exists())


class RolesYEquipoTests(TestCase):
    """Dueño(a) administra todo; el equipo solo opera (estadísticas, reseñas, entregar, ver QR)."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Ámbar', color_hex='#FFBF00')
        datos = dict(descripcion_corta='x', historia='x', direccion='x',
                     horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
                     dias_operacion='L-D', gema_principal=gema)
        cls.local = Local.objects.create(nombre='Panadería Roles', **datos)
        cls.otro = Local.objects.create(nombre='Ajeno', **datos)
        cls.dueno = User.objects.create_user('duena', password='pw12345678', email='duena@ejemplo.com')
        cls.mesero = User.objects.create_user('mesero', password='pw12345678')
        cls.nuevo = User.objects.create_user('Nuevo_Cajero', password='pw12345678', email='cajero@ejemplo.com')
        cls.ajeno = User.objects.create_user('ajeno', password='pw12345678')
        AccesoNegocio.objects.create(usuario=cls.dueno, local=cls.local, rol='dueno')
        AccesoNegocio.objects.create(usuario=cls.mesero, local=cls.local, rol='equipo')
        cls.acceso_ajeno = AccesoNegocio.objects.create(usuario=cls.ajeno, local=cls.otro, rol='equipo')
        cls.tarjeta = TarjetaFidelidad.objects.create(local=cls.local, visitas_requeridas=3, recompensa_descripcion='Concha')
        cls.base = f'/panel/{cls.local.slug}/'

    def entrar(self, usuario):
        self.client.login(username=usuario, password='pw12345678')

    def test_equipo_ve_lo_operativo(self):
        self.entrar('mesero')
        for seccion in ['', 'resenas/', 'fidelidad/', 'qr/']:
            with self.subTest(seccion=seccion):
                self.assertEqual(self.client.get(self.base + seccion).status_code, 200)

    def test_equipo_no_edita_ficha_ni_equipo(self):
        self.entrar('mesero')
        self.assertEqual(self.client.get(self.base + 'editar/').status_code, 403)
        self.assertEqual(self.client.get(self.base + 'equipo/').status_code, 403)
        r = self.client.get(self.base)
        self.assertNotContains(r, self.base + 'editar/')
        self.assertNotContains(r, self.base + 'equipo/')
        self.assertContains(r, 'jo-pn-rol')

    def test_equipo_no_configura_la_tarjeta_pero_si_entrega(self):
        self.entrar('mesero')
        url = self.base + 'fidelidad/'
        r = self.client.get(url)
        self.assertContains(r, 'La configura el dueño(a)')
        self.assertNotContains(r, 'name="recompensa_descripcion"')
        r = self.client.post(url, {'accion': 'tarjeta', 'recompensa_descripcion': 'Nada', 'visitas_requeridas': 20, 'activa': 'on'})
        self.assertEqual(r.status_code, 403)
        self.tarjeta.refresh_from_db()
        self.assertEqual(self.tarjeta.recompensa_descripcion, 'Concha')
        cliente = User.objects.create_user('cliente_r', password='pw12345678')
        progreso = ProgresoFidelidad.objects.create(usuario=cliente, tarjeta=self.tarjeta, visitas_acumuladas=3)
        self.client.post(url, {'accion': 'entregar', 'progreso': progreso.pk})
        self.assertEqual(Canje.objects.get().confirmado_por, self.mesero)

    @override_settings(MODO_DEMO=False)
    def test_qr_del_equipo_sin_descarga(self):
        self.entrar('mesero')
        r = self.client.get(self.base + 'qr/')
        self.assertContains(r, '<svg class="jo-pn-qr-svg"')
        self.assertContains(r, 'jo-pn-qr-protegido')
        self.assertNotContains(r, '/visitas/qr/')          # ni <img> ni enlace de descarga
        self.assertNotContains(r, 'Generar QR nuevo')
        self.assertEqual(self.client.get(f'/visitas/qr/{self.local.qr.codigo_unico}.png').status_code, 404)

    @override_settings(MODO_DEMO=False)
    def test_dueno_descarga_y_regenera_el_qr(self):
        self.entrar('duena')
        r = self.client.get(self.base + 'qr/')
        self.assertContains(r, '?descargar=1')
        self.assertContains(r, 'Generar QR nuevo')
        anterior = self.local.qr.codigo_unico
        r = self.client.post(self.base + 'qr/', {'accion': 'regenerar'}, follow=True)
        self.assertContains(r, 'Generamos tu QR nuevo')
        self.local.qr.refresh_from_db()
        self.assertNotEqual(self.local.qr.codigo_unico, anterior)
        self.assertEqual(self.client.get(f'/visitas/escanear/{anterior}/').status_code, 404)
        self.assertEqual(self.client.get(f'/visitas/escanear/{self.local.qr.codigo_unico}/').status_code, 200)

    def test_equipo_no_puede_regenerar(self):
        self.entrar('mesero')
        anterior = self.local.qr.codigo_unico
        self.assertEqual(self.client.post(self.base + 'qr/', {'accion': 'regenerar'}).status_code, 403)
        self.local.qr.refresh_from_db()
        self.assertEqual(self.local.qr.codigo_unico, anterior)

    def test_agregar_por_usuario_o_correo(self):
        self.entrar('duena')
        url = self.base + 'equipo/'
        self.assertContains(self.client.get(url), '@mesero')
        r = self.client.post(url, {'accion': 'agregar', 'identificador': '@nuevo_cajero'}, follow=True)
        self.assertContains(r, 'ya puede entrar al panel')
        acceso = AccesoNegocio.objects.get(usuario=self.nuevo)
        self.assertEqual((acceso.local, acceso.rol), (self.local, 'equipo'))
        acceso.delete()
        self.client.post(url, {'accion': 'agregar', 'identificador': 'CAJERO@ejemplo.com'})
        self.assertTrue(AccesoNegocio.objects.filter(usuario=self.nuevo, local=self.local, rol='equipo').exists())

    def test_agregar_cuenta_inexistente_o_repetida(self):
        self.entrar('duena')
        url = self.base + 'equipo/'
        r = self.client.post(url, {'accion': 'agregar', 'identificador': 'cajero@ejemplo'}, follow=True)
        self.assertContains(r, 'No encontramos una cuenta')
        r = self.client.post(url, {'accion': 'agregar', 'identificador': 'mesero'}, follow=True)
        self.assertContains(r, 'ya tiene acceso')
        self.assertEqual(AccesoNegocio.objects.filter(local=self.local).count(), 2)

    def test_quitar_solo_al_equipo_de_su_local(self):
        self.entrar('duena')
        url = self.base + 'equipo/'
        acceso_dueno = AccesoNegocio.objects.get(usuario=self.dueno)
        self.assertEqual(self.client.post(url, {'accion': 'quitar', 'acceso': acceso_dueno.pk}).status_code, 404)
        self.assertEqual(self.client.post(url, {'accion': 'quitar', 'acceso': self.acceso_ajeno.pk}).status_code, 404)
        self.client.post(url, {'accion': 'quitar', 'acceso': AccesoNegocio.objects.get(usuario=self.mesero).pk})
        self.assertFalse(AccesoNegocio.objects.filter(usuario=self.mesero).exists())
        self.assertTrue(AccesoNegocio.objects.filter(pk=self.acceso_ajeno.pk).exists())
        # Ya sin acceso, el mesero no entra al panel.
        self.entrar('mesero')
        self.assertEqual(self.client.get(self.base).status_code, 403)


class TarjetaPorNivelesPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Topacio', color_hex='#FFC87C')
        cls.local = Local.objects.create(
            nombre='Cafetería Niveles', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(0), horario_cierre=datetime.time(23, 59),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.dueno = User.objects.create_user('duena_niveles', password='pw12345678')
        AccesoNegocio.objects.create(usuario=cls.dueno, local=cls.local)
        cls.url = f'/panel/{cls.local.slug}/fidelidad/'

    def setUp(self):
        self.client.login(username='duena_niveles', password='pw12345678')

    def guardar(self, **extra):
        datos = {'accion': 'tarjeta', 'recompensa_descripcion': '15% de descuento', 'visitas_requeridas': 10,
                 'al_completar': 'reiniciar', 'rondas': '', 'activa': 'on'}
        datos.update(extra)
        return self.client.post(self.url, datos)

    def test_crear_con_niveles_rondas_y_bienvenida(self):
        r = self.guardar(nivel1_visitas=3, nivel1_recompensa='Café', nivel2_visitas=6, nivel2_recompensa='Postre',
                         rondas='2', bienvenida_descripcion='Galleta de regalo')
        self.assertRedirects(r, self.url)
        t = TarjetaFidelidad.objects.get(local=self.local)
        self.assertEqual([(n['visitas'], n['recompensa']) for n in t.niveles()],
                         [(3, 'Café'), (6, 'Postre'), (10, '15% de descuento')])
        self.assertEqual((t.rondas_maximas, t.bienvenida_descripcion), (2, 'Galleta de regalo'))
        # Al volver a abrir, el formulario trae los niveles guardados.
        r = self.client.get(self.url)
        self.assertContains(r, 'value="Postre"')

    def test_niveles_invalidos(self):
        r = self.guardar(nivel1_visitas=12, nivel1_recompensa='Café')
        self.assertContains(r, 'Debe ser menos de 10')
        r = self.guardar(nivel1_visitas=4)
        self.assertContains(r, 'o deja los dos vacíos')
        r = self.guardar(nivel1_visitas=4, nivel1_recompensa='A', nivel2_visitas=4, nivel2_recompensa='B')
        self.assertContains(r, 'misma visita')
        self.assertFalse(TarjetaFidelidad.objects.exists())

    def test_terminar_ignora_el_limite_de_rondas(self):
        self.guardar(al_completar='terminar', rondas='3')
        t = TarjetaFidelidad.objects.get(local=self.local)
        self.assertEqual((t.rondas_maximas, t.rondas_totales), (None, 1))

    def test_quitar_niveles(self):
        self.guardar(nivel1_visitas=3, nivel1_recompensa='Café')
        self.guardar()
        self.assertEqual(len(TarjetaFidelidad.objects.get(local=self.local).niveles()), 1)

    def test_entregar_un_premio_especifico(self):
        self.guardar(nivel1_visitas=2, nivel1_recompensa='Café', bienvenida_descripcion='Galleta')
        t = TarjetaFidelidad.objects.get(local=self.local)
        cliente = User.objects.create_user('cliente_niv', password='pw12345678')
        p = ProgresoFidelidad.objects.create(usuario=cliente, tarjeta=t, visitas_acumuladas=2, bienvenida_disponible=True)
        r = self.client.get(self.url)
        self.assertContains(r, 'Entregar: Café')
        self.assertContains(r, 'Entregar: Galleta')
        self.client.post(self.url, {'accion': 'entregar', 'progreso': p.pk, 'clave': 'bienvenida'})
        c = Canje.objects.get()
        self.assertTrue(c.es_bienvenida)
        p.refresh_from_db()
        self.assertFalse(p.bienvenida_disponible)


import io  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from PIL import Image  # noqa: E402

from locales.models import MenuPagina, Servicio  # noqa: E402

MEDIA_PRUEBAS = tempfile.mkdtemp(prefix='jo_media_pruebas_')


def foto_subida(nombre='menu.jpg', tam=(3000, 1500), formato='JPEG', exif_gps=False):
    imagen = Image.new('RGB', tam, (240, 230, 210))
    b = io.BytesIO()
    extra = {}
    if exif_gps:
        exif = Image.Exif()
        exif[0x8825] = {1: 'N', 2: (17.0, 3.0, 36.0)}  # GPSInfo
        extra['exif'] = exif.tobytes()
    imagen.save(b, formato, **extra)
    return SimpleUploadedFile(nombre, b.getvalue(), content_type='image/jpeg')


@override_settings(MEDIA_ROOT=MEDIA_PRUEBAS)
class MenuPanelTests(TestCase):
    """El dueño sube y administra su menú; las fotos se reducen a WEBP y los archivos viejos se borran."""

    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Ámbar', color_hex='#FFBF00')
        cls.local = Local.objects.create(
            nombre='Fonda Menú', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema)
        cls.dueno = User.objects.create_user('duena_menu', password='pw12345678')
        cls.mesero = User.objects.create_user('mesero_menu', password='pw12345678')
        AccesoNegocio.objects.create(usuario=cls.dueno, local=cls.local, rol='dueno')
        AccesoNegocio.objects.create(usuario=cls.mesero, local=cls.local, rol='equipo')
        cls.url = f'/panel/{cls.local.slug}/menu/'

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_PRUEBAS, ignore_errors=True)

    def subir(self, *archivos):
        return self.client.post(self.url, {'accion': 'subir', 'archivos': list(archivos)}, follow=True)

    def test_el_equipo_no_entra_y_no_ve_la_pestana(self):
        self.client.force_login(self.mesero)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        r = self.client.get(f'/panel/{self.local.slug}/')
        self.assertNotContains(r, self.url)

    def test_foto_se_reduce_a_webp_sin_exif(self):
        self.client.force_login(self.dueno)
        r = self.subir(foto_subida(exif_gps=True))
        self.assertContains(r, '1 hoja nueva')
        hoja = MenuPagina.objects.get(local=self.local)
        self.assertTrue(hoja.archivo.name.endswith('.webp'))
        self.assertEqual(hoja.subido_por, self.dueno)
        with Image.open(hoja.archivo.path) as im:
            self.assertEqual(im.format, 'WEBP')
            self.assertEqual(max(im.size), 2000)
            self.assertNotIn(0x8825, im.getexif())

    def test_varias_a_la_vez_y_pdf(self):
        self.client.force_login(self.dueno)
        pdf = SimpleUploadedFile('carta.pdf', b'%PDF-1.4\n%%EOF', content_type='application/pdf')
        r = self.subir(foto_subida('a.png', formato='PNG'), pdf)
        self.assertContains(r, '2 hojas nuevas')
        nombres = [h.archivo.name for h in self.local.menu.all()]
        self.assertTrue(nombres[0].endswith('.webp') and nombres[1].endswith('.pdf'))

    def test_rechaza_lo_que_no_es_foto_ni_pdf(self):
        self.client.force_login(self.dueno)
        falso = SimpleUploadedFile('menu.jpg', b'<script>alert(1)</script>', content_type='image/jpeg')
        r = self.subir(falso)
        self.assertContains(r, 'no se pudo leer como imagen')
        pdf_falso = SimpleUploadedFile('menu.pdf', b'hola', content_type='application/pdf')
        self.assertContains(self.subir(pdf_falso), 'no parece un PDF')
        svg = SimpleUploadedFile('menu.svg', b'<svg/>', content_type='image/svg+xml')
        self.assertContains(self.subir(svg), 'no es una foto')
        self.assertFalse(MenuPagina.objects.exists())

    def test_limite_de_peso_y_de_hojas(self):
        self.client.force_login(self.dueno)
        grande = SimpleUploadedFile('grande.pdf', b'%PDF-' + b'0' * (5 * 1024 * 1024), content_type='application/pdf')
        self.assertContains(self.subir(grande), 'pesa más de 5 MB')
        for i in range(6):
            MenuPagina.objects.create(local=self.local, archivo=f'menus/x{i}.webp', orden=i)
        r = self.subir(foto_subida())
        self.assertContains(r, 'Llegaste al máximo de 6 hojas')
        self.assertEqual(self.local.menu.count(), 6)

    def test_eliminar_borra_el_archivo(self):
        self.client.force_login(self.dueno)
        self.subir(foto_subida())
        hoja = MenuPagina.objects.get()
        ruta = hoja.archivo.path
        self.assertTrue(os.path.exists(ruta))
        self.client.post(self.url, {'accion': 'eliminar', 'hoja': hoja.pk})
        self.assertFalse(MenuPagina.objects.exists())
        self.assertFalse(os.path.exists(ruta))

    def test_titulo_y_mover(self):
        self.client.force_login(self.dueno)
        a = MenuPagina.objects.create(local=self.local, archivo='menus/a.webp', orden=1)
        b = MenuPagina.objects.create(local=self.local, archivo='menus/b.webp', orden=2)
        self.client.post(self.url, {'accion': 'titulo', 'hoja': b.pk, 'titulo': '  Bebidas  '})
        self.client.post(self.url, {'accion': 'mover', 'hoja': b.pk, 'direccion': 'arriba'})
        self.assertEqual([h.pk for h in self.local.menu.all()], [b.pk, a.pk])
        b.refresh_from_db()
        self.assertEqual(b.titulo, 'Bebidas')

    def test_no_toca_hojas_de_otro_local(self):
        otro = Local.objects.create(
            nombre='Otro', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=self.local.gema_principal)
        ajena = MenuPagina.objects.create(local=otro, archivo='menus/ajena.webp')
        self.client.force_login(self.dueno)
        r = self.client.post(self.url, {'accion': 'eliminar', 'hoja': ajena.pk})
        self.assertEqual(r.status_code, 404)
        self.assertTrue(MenuPagina.objects.filter(pk=ajena.pk).exists())

    def test_enlace_del_menu(self):
        self.client.force_login(self.dueno)
        self.client.post(self.url, {'accion': 'enlace', 'menu_url': 'https://ejemplo.com/carta'})
        self.local.refresh_from_db()
        self.assertEqual(self.local.menu_url, 'https://ejemplo.com/carta')
        r = self.client.post(self.url, {'accion': 'enlace', 'menu_url': 'javascript:alert(1)'})
        self.assertEqual(r.status_code, 200)
        self.local.refresh_from_db()
        self.assertEqual(self.local.menu_url, 'https://ejemplo.com/carta')


class ServiciosPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Ámbar', color_hex='#FFBF00')
        cls.local = Local.objects.create(
            nombre='Café Servicios', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema)
        cls.dueno = User.objects.create_user('duena_serv', password='pw12345678')
        AccesoNegocio.objects.create(usuario=cls.dueno, local=cls.local, rol='dueno')

    def test_el_dueno_marca_sus_servicios(self):
        wifi = Servicio.objects.get(slug='wifi')  # viene del catálogo inicial (migración)
        self.client.force_login(self.dueno)
        url = f'/panel/{self.local.slug}/editar/'
        r = self.client.get(url)
        self.assertContains(r, 'ti ti-wifi')
        datos = dict(descripcion_corta='x', historia='x', direccion='x', telefono='', google_maps_url='',
                     dias_operacion='L-D', horario_apertura='09:00', horario_cierre='20:00', rango_precio='$',
                     servicios=[wifi.pk])
        self.client.post(url, datos)
        self.assertEqual(list(self.local.servicios.all()), [wifi])
