from django.contrib.auth.models import User
from django.test import TestCase

DATOS = {
    'username': 'bob', 'email': 'b@b.com',
    'password1': 'Zx9!kLmP2qR', 'password2': 'Zx9!kLmP2qR',
}


class RegistroNextTests(TestCase):
    def test_next_externo_se_ignora(self):
        for malo in ['https://evil.example/x', '//evil.example/x', 'javascript:alert(1)']:
            User.objects.all().delete()
            self.client.logout()
            r = self.client.post('/cuenta/registro/', {**DATOS, 'next': malo})
            self.assertRedirects(r, '/', fetch_redirect_response=False, msg_prefix=malo)

    def test_next_interno_se_respeta(self):
        destino = '/visitas/escanear/abc123/'
        r = self.client.post(f'/cuenta/registro/?next={destino}', {**DATOS, 'next': destino})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], destino)


from locales.models import Mood
from logros.tests import BaseLogros
from usuarios.perfil import moods_de, top_lugares_de
from visitas.models import Resena, Visita


class PerfilTests(BaseLogros):
    def setUp(self):
        self.client.force_login(self.user)

    def test_perfil_pide_sesion(self):
        self.client.logout()
        r = self.client.get('/cuenta/perfil/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/cuenta/login/', r['Location'])

    def test_menu_del_usuario_enlaza_perfil_y_pasaporte(self):
        html = self.client.get('/').content.decode()
        self.assertIn('href="/cuenta/perfil/"', html)
        self.assertIn('href="/cuenta/pasaporte/"', html)
        self.assertIn('avatar_hola.webp', html)

    def test_mood_y_top_salen_de_las_visitas(self):
        cafe, amigos = Mood.objects.create(nombre='Cafecito'), Mood.objects.create(nombre='Con la banda')
        a, b = self.locales[0], self.locales[1]
        a.moods.add(cafe)
        b.moods.add(cafe, amigos)
        for _ in range(3):
            self.visitar(a)
        self.visitar(b)
        moods = moods_de(self.user)
        self.assertEqual([(m['mood'].nombre, m['visitas']) for m in moods], [('Cafecito', 4), ('Con la banda', 1)])
        self.assertEqual([(t['local'], t['visitas']) for t in top_lugares_de(self.user)], [(a, 3), (b, 1)])

    def test_explorador_comenta_si_el_mood_elegido_no_es_el_real(self):
        cafe, amigos = Mood.objects.create(nombre='Cafecito'), Mood.objects.create(nombre='Con la banda')
        self.locales[0].moods.add(cafe)
        self.visitar(self.locales[0])
        perfil = self.user.perfilusuario
        perfil.mood_favorito = amigos
        perfil.save()
        self.assertContains(self.client.get('/cuenta/perfil/'), 'Te tenemos ubicado')

    def test_cuenta_nueva_muestra_estados_vacios(self):
        html = self.client.get('/cuenta/perfil/').content.decode()
        self.assertIn('Aún no sabemos qué mood te mueve', html)
        self.assertIn('Tu bitácora está en blanco', html)

    def test_bitacora_muestra_gemas_y_resenas(self):
        self.visitar(self.locales[0])
        Resena.objects.create(usuario=self.user, local=self.locales[0], calificacion=4)
        html = self.client.get('/cuenta/perfil/').content.decode()
        self.assertIn('Encontraste un <strong>Rubí</strong>', html)
        self.assertIn('con 4 estrellas', html)

    def test_editar_datos_y_avatar_de_explorador(self):
        r = self.client.post('/cuenta/perfil/editar/', {
            'nombre_explorador': 'Ana Joyera', 'email': 'ana@ejemplo.test', 'avatar': 'explorador-cafe',
        })
        self.assertRedirects(r, '/cuenta/perfil/', fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'ana@ejemplo.test')
        self.assertEqual(self.user.perfilusuario.nombre_explorador, 'Ana Joyera')
        self.assertEqual(self.user.perfilusuario.avatar, 'explorador-cafe')

    def test_avatar_de_gema_se_desbloquea_al_coleccionarla(self):
        datos = {'email': 'ana@ejemplo.test', 'avatar': 'gema-zafiro'}
        r = self.client.post('/cuenta/perfil/editar/', datos)
        self.assertEqual(r.status_code, 200)  # Bloqueado: no tiene zafiro.
        self.visitar(self.locales[1])  # Local 1 es de Zafiro.
        self.client.post('/cuenta/perfil/editar/', datos)
        self.user.perfilusuario.refresh_from_db()
        self.assertEqual(self.user.perfilusuario.avatar, 'gema-zafiro')

    def test_correo_de_otra_cuenta_no_se_permite(self):
        User.objects.create_user('otro', email='otro@ejemplo.test', password='x')
        r = self.client.post('/cuenta/perfil/editar/', {'email': 'OTRO@ejemplo.test', 'avatar': 'explorador-hola'})
        self.assertContains(r, 'ya lo usa otra cuenta')

    def test_cambiar_contrasena(self):
        r = self.client.post('/cuenta/perfil/contrasena/', {
            'old_password': 'pw12345678', 'new_password1': 'Gm7!rubiZafiro', 'new_password2': 'Gm7!rubiZafiro',
        })
        self.assertRedirects(r, '/cuenta/perfil/', fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Gm7!rubiZafiro'))


class PantallasAccesoTests(TestCase):
    def test_login_fallido_muestra_aviso_amable(self):
        r = self.client.post('/cuenta/login/', {'username': 'nadie', 'password': 'mala'})
        self.assertContains(r, 'El usuario o la contraseña no coinciden')

    def test_login_conserva_next_en_el_enlace_a_registro(self):
        r = self.client.get('/cuenta/login/?next=/cuenta/perfil/')
        self.assertContains(r, '/cuenta/registro/?next=/cuenta/perfil/')

    def test_registro_con_invitacion_lo_menciona(self):
        self.assertContains(self.client.get('/cuenta/registro/?inv=ABC123'), 'invitación de un amigo')

    def test_registro_completo_sigue_funcionando(self):
        r = self.client.post('/cuenta/registro/', {**DATOS, 'nombre_explorador': 'Bob'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.objects.get(username='bob').perfilusuario.nombre_explorador, 'Bob')


class CorreoUnicoTests(TestCase):
    def test_registro_rechaza_correo_repetido(self):
        User.objects.create_user('ana', 'ana@ejemplo.com', 'x')
        r = self.client.post('/cuenta/registro/', {**DATOS, 'email': 'ANA@ejemplo.com'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Ese correo ya tiene una cuenta')
        self.assertFalse(User.objects.filter(username='bob').exists())

    def test_editar_perfil_sin_cambiar_correo_repetido_no_bloquea(self):
        from usuarios.forms import PerfilForm
        User.objects.create_user('ana', 'dup@ejemplo.com', 'x')
        bob = User.objects.create_user('bob2', 'dup@ejemplo.com', 'x')
        opciones = [{'clave': 'explorador-hola', 'nombre': 'Hola', 'bloqueado': False}]
        form = PerfilForm({'email': 'dup@ejemplo.com', 'avatar': 'explorador-hola'}, user=bob, opciones_avatar=opciones)
        self.assertTrue(form.is_valid(), form.errors)


class BarraNavegacionTests(TestCase):
    def test_marca_la_seccion_activa(self):
        self.assertContains(self.client.get('/nosotros/'), 'jo-nav-link--activo" aria-current="page"')

    def test_con_sesion_el_boton_movil_es_el_avatar(self):
        u = User.objects.create_user('nav', 'nav@ejemplo.com', 'x')
        self.client.force_login(u)
        self.assertContains(self.client.get('/'), 'jo-menu-toggle--avatar')


class FichaPasaporteTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('ficha', 'ficha@ejemplo.com', 'x')
        self.client.force_login(self.u)

    def _ficha_con(self, avatar):
        p = self.u.perfilusuario
        p.avatar = avatar
        p.save()
        return self.client.get('/cuenta/pasaporte/')

    def test_la_ficha_usa_el_explorador_del_avatar(self):
        r = self._ficha_con('explorador-festeja')
        self.assertContains(r, 'jo-pp-carnet-mascota" src="/static/img/neg_festeja.webp"')

    def test_con_avatar_de_gema_queda_el_explorador_de_siempre(self):
        from locales.models import TipoGema
        TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        r = self._ficha_con('gema-rubi')
        self.assertNotContains(r, '/static/img/home_hola.webp')
        self.assertContains(r, 'jo-pp-carnet-mascota" src="/static/img/pasaporte_orgulloso.webp"')


class ListasDesplegablesTests(TestCase):
    """Las opciones llevan su ícono para la lista con estilo (static/js/selects.js)."""

    def test_moods_con_icono_en_registro_y_explorar(self):
        from locales.models import Mood
        Mood.objects.get_or_create(slug='prueba-icono', defaults={'nombre': 'Prueba', 'icono': 'heart'})
        r = self.client.get('/cuenta/registro/')
        self.assertContains(r, 'data-icono="heart"')
        self.assertContains(r, 'js/selects.js')
        r = self.client.get('/explorar/')
        self.assertContains(r, 'data-icono="sort-a-z"')


# ---------- Quiero ir ----------

from django.utils import timezone

from usuarios.models import QuieroIr


class QuieroIrTests(BaseLogros):
    def setUp(self):
        self.local = self.locales[0]
        self.url = f'/cuenta/quiero-ir/{self.local.slug}/'
        self.client.force_login(self.user)

    def fetch(self, **extra):
        return self.client.post(self.url, {'next': '/explorar/'}, HTTP_X_REQUESTED_WITH='fetch', **extra)

    def test_guardar_y_quitar_con_fetch(self):
        r = self.fetch()
        self.assertEqual(r.json(), {'guardado': True, 'pendientes': 1})
        self.assertTrue(QuieroIr.objects.filter(usuario=self.user, local=self.local).exists())
        r = self.fetch()
        self.assertEqual(r.json(), {'guardado': False, 'pendientes': 0})
        self.assertFalse(QuieroIr.objects.exists())

    def test_sin_javascript_regresa_a_la_pagina(self):
        r = self.client.post(self.url, {'next': '/explorar/?mood=x'})
        self.assertRedirects(r, '/explorar/?mood=x', fetch_redirect_response=False)
        r = self.client.post(self.url, {'next': 'https://evil.example/'})
        self.assertRedirects(r, f'/local/{self.local.slug}/', fetch_redirect_response=False)

    def test_solo_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_anonimo_va_al_login(self):
        self.client.logout()
        r = self.client.post(self.url, {'next': '/explorar/'})
        self.assertEqual(r.status_code, 302)
        self.assertIn('/cuenta/login/?next=%2Fexplorar%2F', r['Location'])
        r = self.fetch()
        self.assertEqual(r.status_code, 401)
        self.assertIn('/cuenta/login/', r.json()['login'])
        self.assertFalse(QuieroIr.objects.exists())

    def test_tarjeta_y_ficha_muestran_el_estado(self):
        html = self.client.get('/explorar/').content.decode()
        self.assertIn(f'action="{self.url}"', html)
        self.assertIn('aria-pressed="false"', html)
        self.assertNotIn('{#', html)  # un comentario de plantilla mal cerrado se vería como texto
        QuieroIr.objects.create(usuario=self.user, local=self.local)
        ficha = self.client.get(f'/local/{self.local.slug}/').content.decode()
        self.assertIn('En tu lista', ficha)
        self.assertIn('aria-pressed="true"', ficha)

    def test_anonimo_ve_enlace_al_login_en_la_tarjeta(self):
        self.client.logout()
        html = self.client.get('/explorar/').content.decode()
        self.assertIn('Inicia sesión para guardar', html)
        self.assertNotIn('data-quiero-ir', html)

    def test_pasaporte_lista_pendientes_y_cumplidos(self):
        QuieroIr.objects.create(usuario=self.user, local=self.local)
        QuieroIr.objects.create(usuario=self.user, local=self.locales[1], fecha_cumplido=timezone.now())
        r = self.client.get('/cuenta/pasaporte/')
        self.assertEqual(r.context['quiero_ir'][0].local, self.local)
        self.assertEqual([q.local for q in r.context['quiero_ir_cumplidos']], [self.locales[1]])
        self.assertContains(r, '1 pendiente')
        self.assertContains(r, 'Ya fuiste')

    def test_pasaporte_vacio_invita_a_guardar(self):
        self.assertContains(self.client.get('/cuenta/pasaporte/'), 'Arma tu lista de pendientes')

    def test_escanear_lo_marca_cumplido_y_se_festeja(self):
        QuieroIr.objects.create(usuario=self.user, local=self.local)
        r = self.client.post(f'/visitas/escanear/{self.local.qr.codigo_unico}/', follow=True)
        self.assertTrue(QuieroIr.objects.get().fecha_cumplido)
        self.assertContains(r, 'Tachaste un pendiente')

    def test_escanear_sin_tenerlo_guardado_no_lo_festeja(self):
        r = self.client.post(f'/visitas/escanear/{self.local.qr.codigo_unico}/', follow=True)
        self.assertNotContains(r, 'Tachaste un pendiente')
        self.assertFalse(QuieroIr.objects.exists())

    def test_volver_a_guardar_uno_cumplido_lo_deja_pendiente(self):
        QuieroIr.objects.create(usuario=self.user, local=self.local, fecha_cumplido=timezone.now())
        self.assertEqual(self.fetch().json(), {'guardado': True, 'pendientes': 1})
        self.assertIsNone(QuieroIr.objects.get().fecha_cumplido)

    def test_filtro_mi_lista_en_explorar(self):
        QuieroIr.objects.create(usuario=self.user, local=self.local)
        QuieroIr.objects.create(usuario=self.user, local=self.locales[1], fecha_cumplido=timezone.now())
        r = self.client.get('/explorar/?quiero_ir=1')
        self.assertEqual([x['local'] for x in r.context['resultados']], [self.local])  # solo pendientes
        self.assertTrue(r.context['hay_filtros'])
        self.client.logout()
        r = self.client.get('/explorar/?quiero_ir=1')  # sin sesión el filtro no aplica
        self.assertEqual(len(r.context['resultados']), len(self.locales))