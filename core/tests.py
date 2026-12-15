import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import TestCase


class RecursosEstaticosTests(TestCase):
    def test_todo_lo_que_los_templates_piden_con_static_existe(self):
        pedidos = {}
        for plantilla in Path(settings.BASE_DIR, 'templates').rglob('*.html'):
            for ruta in re.findall(r"\{% static '([^']+)' %\}", plantilla.read_text(encoding='utf-8')):
                pedidos.setdefault(ruta, plantilla.name)
        self.assertTrue(pedidos)
        faltan = {r: t for r, t in pedidos.items() if not finders.find(r)}
        self.assertEqual(faltan, {}, 'Archivos estáticos referenciados que no existen')

    def test_home_y_nosotros_usan_webp_y_no_los_png_pesados(self):
        for url in ('/', '/nosotros/'):
            html = self.client.get(url).content.decode()
            self.assertIn('.webp', html, url)
            self.assertNotRegex(html, r'img/explorador[^"\']*\.png', url)


from locales.models import Local, Mood  # noqa: E402
from logros.tests import BaseLogros  # noqa: E402
from usuarios.models import GemaColeccionada  # noqa: E402


class PaginaPrincipalTests(BaseLogros):
    def test_visitante_ve_invitacion_a_crear_pasaporte_y_no_la_tarjeta_hola(self):
        html = self.client.get('/').content.decode()
        self.assertIn('Crear mi pasaporte', html)
        self.assertNotIn('jo-hola-nombre', html)
        # Las 5 gemas ilustradas de la invitación al pasaporte
        self.assertEqual(html.count('class="jo-pase-gema"'), 5)

    def test_con_sesion_muestra_hola_con_rango_y_gemas(self):
        GemaColeccionada.objects.create(usuario=self.user, local=self.locales[0], tipo_gema=self.locales[0].gema_principal)
        self.client.force_login(self.user)
        html = self.client.get('/').content.decode()
        self.assertIn('Hola, ana', html)
        self.assertIn('Buscador de joyas', html)
        self.assertEqual(html.count('jo-hola-gema-falta'), 4)
        self.assertIn('Ver mi pasaporte', html)
        self.assertNotIn('Crear mi pasaporte', html)

    def test_se_ven_todos_los_moods(self):
        nuevos = [Mood.objects.create(nombre=f'Mood {i}') for i in range(6)]
        html = self.client.get('/').content.decode()
        for mood in Mood.objects.all():
            self.assertIn(f'?mood={mood.slug}"', html)
        self.assertTrue(nuevos)

    def test_local_sin_foto_usa_el_color_de_su_gema(self):
        html = self.client.get('/').content.decode()
        self.assertIn('jo-foto-gema', html)
        self.assertNotIn('Foto real de', html)
        detalle = self.client.get(f'/local/{self.locales[0].slug}/').content.decode()
        self.assertIn(f'--gema: {self.locales[0].gema_principal.color_hex}', detalle)

    def test_pie_de_pagina_compartido(self):
        for url in ('/', '/explorar/', '/nosotros/', '/para-negocios/'):
            html = self.client.get(url).content.decode()
            self.assertIn('jo-pie-redes', html, url)

    def test_mood_sin_locales_muestra_mensaje_amable(self):
        Mood.objects.create(nombre='Vacío total', slug='vacio-total')
        html = self.client.get('/explorar/?mood=vacio-total').content.decode()
        self.assertIn('El explorador sigue buscando', html)


class NosotrosTests(BaseLogros):
    def test_explica_cada_gema_con_su_descripcion_del_admin(self):
        rubi = self.gemas['Rubí']
        rubi.descripcion = 'Cafeterías con alma'
        rubi.save()
        html = self.client.get('/nosotros/').content.decode()
        self.assertEqual(html.count('class="jo-nos-gema"'), len(self.gemas))
        self.assertIn('Cafeterías con alma', html)

    def test_cuatro_creencias_y_la_tira_de_poses(self):
        html = self.client.get('/nosotros/').content.decode()
        self.assertEqual(html.count('class="jo-nos-creencia"'), 4)
        self.assertEqual(html.count('class="jo-nos-pose"'), 6)

    def test_cierre_invita_a_registrarse_solo_a_visitantes(self):
        self.assertContains(self.client.get('/nosotros/'), 'Crear mi pasaporte')
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get('/nosotros/'), 'Crear mi pasaporte')


from django.test import override_settings

from core.models import Postulacion


class ParaNegociosTests(BaseLogros):
    datos = {
        'nombre_negocio': 'Café La Antigua',
        'tipo': 'cafeteria',
        'nombre_contacto': 'Ana',
        'telefono': '951 123 4567',
        'ubicacion': 'Jalatlaco',
    }

    def test_ya_no_muestra_tabla_de_precios(self):
        html = self.client.get('/para-negocios/').content.decode()
        self.assertNotIn('$199', html)
        self.assertIn('Socios fundadores', html)
        self.assertIn('jo-neg-pregunta', html)

    def test_postulacion_se_guarda_en_admin(self):
        r = self.client.post('/para-negocios/', {**self.datos, 'via': 'admin'})
        self.assertRedirects(r, '/para-negocios/?enviado=1#postular', fetch_redirect_response=False)
        p = Postulacion.objects.get()
        self.assertEqual((p.nombre_negocio, p.via, p.atendida), ('Café La Antigua', 'admin', False))
        self.assertContains(self.client.get('/para-negocios/?enviado=1'), 'Recibimos tu postulación')

    def test_telefono_corto_no_se_guarda(self):
        r = self.client.post('/para-negocios/', {**self.datos, 'telefono': '123'})
        self.assertContains(r, 'al menos 10 dígitos')
        self.assertFalse(Postulacion.objects.exists())

    @override_settings(WHATSAPP_NEGOCIOS='')
    def test_sin_numero_no_hay_boton_de_whatsapp(self):
        self.assertNotContains(self.client.get('/para-negocios/'), 'Enviar vía WhatsApp')
        # Aunque alguien fuerce via=whatsapp, se guarda como formulario normal.
        self.client.post('/para-negocios/', {**self.datos, 'via': 'whatsapp'})
        self.assertEqual(Postulacion.objects.get().via, 'admin')

    @override_settings(WHATSAPP_NEGOCIOS='5219511234567')
    def test_whatsapp_guarda_y_abre_chat_con_mensaje_precargado(self):
        self.assertContains(self.client.get('/para-negocios/'), 'Enviar vía WhatsApp')
        r = self.client.post('/para-negocios/', {**self.datos, 'via': 'whatsapp'})
        self.assertTrue(r['Location'].startswith('https://wa.me/5219511234567?text='))
        self.assertIn('Caf%C3%A9%20La%20Antigua', r['Location'])
        self.assertEqual(Postulacion.objects.get().via, 'whatsapp')


# ============ PLATAFORMA CAMALEÓNICA ============
import datetime  # noqa: E402
from unittest import mock  # noqa: E402

from django.test import override_settings  # noqa: E402
from django.utils import timezone  # noqa: E402

from .momentos import MOMENTOS, clave_para  # noqa: E402


def _a_las(hora):
    """Parchea la hora de Oaxaca a la hora dada (hoy)."""
    momento = timezone.make_aware(datetime.datetime(2026, 12, 12, hora, 30))
    return mock.patch('core.momentos.timezone.localtime', return_value=momento)


class MomentosTests(TestCase):
    def test_horarios_acordados(self):
        esperado = {0: 'madrugada', 5: 'madrugada', 6: 'manana', 11: 'manana', 12: 'tarde',
                    18: 'tarde', 19: 'noche', 23: 'noche'}
        for hora, clave in esperado.items():
            self.assertEqual(clave_para(hora), clave, hora)

    def test_todas_las_poses_existen(self):
        for clave, m in MOMENTOS.items():
            imagen = m['poses']['inicio'][0]
            for ruta in (imagen, m['poses']['explorar'], m['poses']['sin_resultados']):
                self.assertTrue(finders.find(ruta), f'{clave}: falta {ruta}')

    def test_la_pagina_lleva_el_momento_y_su_pose(self):
        Mood.objects.get_or_create(slug='desayuno-tranquilo', defaults={'nombre': 'Desayuno tranquilo'})
        Mood.objects.get_or_create(slug='de-noche', defaults={'nombre': 'De noche'})
        with _a_las(8):
            html = self.client.get('/').content.decode()
        self.assertIn('data-momento="manana"', html)
        self.assertIn('Buenos días, explorador', html)
        self.assertIn('img/momentos/manana_inicio.webp', html)
        self.assertLess(html.index('?mood=desayuno-tranquilo'), html.index('?mood=de-noche'))

        with _a_las(21):
            html = self.client.get('/').content.decode()
        self.assertIn('data-momento="noche"', html)
        self.assertLess(html.index('?mood=de-noche'), html.index('?mood=desayuno-tranquilo'))

    def test_explorar_cambia_encabezado_y_sin_resultados(self):
        with _a_las(2):
            html = self.client.get('/explorar/?q=nada-que-exista').content.decode()
        self.assertIn('data-momento="madrugada"', html)
        self.assertIn('img/momentos/madrugada_explorar.webp', html)
        self.assertIn('img/momentos/madrugada_sin_resultados.webp', html)

    def test_el_panel_sigue_la_hora_y_el_admin_no(self):
        from django.test import RequestFactory
        from .momentos import momento_para_peticion
        with _a_las(22):
            panel = momento_para_peticion(RequestFactory().get('/panel/mi-local/qr/'))
            self.assertEqual((panel['clave'], panel['tema'], panel['fijo']), ('noche', 'noche', False))
            admin = momento_para_peticion(RequestFactory().get('/admin/'))
            self.assertEqual((admin['clave'], admin['tema'], admin['fijo']), ('tarde', 'dia', True))

    @override_settings(DEBUG=True)
    def test_en_debug_se_puede_probar_otro_momento(self):
        with _a_las(15):
            self.assertContains(self.client.get('/?momento=noche'), 'data-momento="noche"')
            self.assertContains(self.client.get('/nosotros/'), 'data-momento="noche"')  # se recuerda
            self.assertContains(self.client.get('/?momento=auto'), 'data-momento="tarde"')

    def test_fuera_de_debug_no_se_puede_forzar(self):
        with _a_las(15):
            self.assertContains(self.client.get('/?momento=noche'), 'data-momento="tarde"')


class AparienciaTests(TestCase):
    def test_siempre_de_noche_cambia_la_paleta_pero_no_el_momento(self):
        self.client.cookies['jo_apariencia'] = 'noche'
        with _a_las(9):
            html = self.client.get('/').content.decode()
        self.assertIn('data-momento="manana" data-tema="noche"', html)
        self.assertIn('Buenos días, explorador', html)  # el saludo sigue la hora
        self.assertIn('Apariencia: <strong>Siempre de noche</strong>', html)

    def test_siempre_de_dia_de_noche(self):
        self.client.cookies['jo_apariencia'] = 'dia'
        with _a_las(22):
            html = self.client.get('/').content.decode()
        self.assertIn('data-momento="noche" data-tema="dia"', html)
        self.assertIn('data-tema-auto="noche"', html)

    def test_valor_raro_en_la_cookie_es_automatico(self):
        self.client.cookies['jo_apariencia'] = '<script>'
        with _a_las(22):
            html = self.client.get('/').content.decode()
        self.assertIn('data-tema="noche"', html)
        self.assertNotIn('&lt;script&gt;', html)

    def test_el_panel_respeta_la_apariencia(self):
        from django.test import RequestFactory
        from .momentos import momento_para_peticion
        peticion = RequestFactory().get('/panel/mi-local/qr/')
        peticion.COOKIES['jo_apariencia'] = 'noche'
        with _a_las(10):
            m = momento_para_peticion(peticion)
        self.assertEqual((m['tema'], m['apariencia'], m['fijo']), ('noche', 'noche', False))

    def test_el_boton_y_su_script_estan_en_la_pagina(self):
        html = self.client.get('/').content.decode()
        self.assertIn('id="aparienciaBoton"', html)
        self.assertIn('js/apariencia.js', html)


# ---------- Tu joya de hoy ----------

from fidelidad.models import ProgresoFidelidad, TarjetaFidelidad  # noqa: E402
from locales.recomendacion import joyas_de_hoy  # noqa: E402
from usuarios.models import QuieroIr  # noqa: E402
from .momentos import momento_de  # noqa: E402


def _hora_oaxaca(hora):
    return timezone.make_aware(datetime.datetime(2026, 12, 12, hora, 30))


class JoyaDeHoyTests(BaseLogros):
    def hoy(self, user=None, hora=15, momento='tarde'):
        return joyas_de_hoy(user or self.user, momento_de(momento), ahora=_hora_oaxaca(hora))

    def textos(self, r):
        return ' | '.join(t for _, t in r['razones'])

    def test_los_abiertos_van_antes_que_los_cerrados(self):
        cerrado = self.locales[0]
        cerrado.horario_apertura, cerrado.horario_cierre = datetime.time(18), datetime.time(23)
        cerrado.save()
        lista = self.hoy(hora=15)
        self.assertEqual(lista[-1]['local'], cerrado)
        self.assertIn('Está abierto ahora (cierra 10:00 p. m.)', self.textos(lista[0]))

    def test_prefiere_la_gema_que_le_falta(self):
        for local in self.locales[:4]:  # Rubí, Zafiro, Jade, Amatista
            self.visitar(local)
        primera = self.hoy()[0]
        self.assertEqual(primera['local'].gema_principal.nombre, 'Ámbar')
        self.assertIn('Te falta su gema Ámbar', self.textos(primera))

    def test_avisa_si_esta_cerca_de_un_premio(self):
        local = self.locales[1]
        tarjeta = TarjetaFidelidad.objects.create(local=local, visitas_requeridas=3, recompensa_descripcion='Café gratis')
        ProgresoFidelidad.objects.create(usuario=self.user, tarjeta=tarjeta, visitas_acumuladas=2)
        r = next(r for r in self.hoy() if r['local'] == local)
        self.assertIn('Te falta 1 visita para tu premio: Café gratis', self.textos(r))

    def test_menciona_quiero_ir(self):
        local = self.locales[2]
        QuieroIr.objects.create(usuario=self.user, local=local)
        r = next(r for r in self.hoy() if r['local'] == local)
        self.assertTrue(r['quiero_ir'])
        self.assertIn('Está en tu lista «Quiero ir»', self.textos(r))

    def test_el_mood_del_momento_suma(self):
        for local in self.locales:  # ya tiene todas las gemas: solo cuentan horario y mood
            self.visitar(local)
        elegido = self.locales[2]
        elegido.moods.add(Mood.objects.get_or_create(slug='desayuno-tranquilo', defaults={'nombre': 'Desayuno tranquilo'})[0])
        primera = self.hoy(hora=9, momento='manana')[0]
        self.assertEqual(primera['local'], elegido)
        self.assertIn('Ideal para esta mañana: Desayuno tranquilo', self.textos(primera))

    def test_es_la_misma_todo_el_dia(self):
        primera = [r['local'].pk for r in self.hoy(hora=10, momento='manana')]
        luego = [r['local'].pk for r in self.hoy(hora=10, momento='manana')]
        self.assertEqual(primera, luego)

    def test_cada_opcion_tiene_al_menos_una_razon(self):
        from django.contrib.auth.models import AnonymousUser
        for r in self.hoy(user=AnonymousUser(), hora=3, momento='madrugada'):  # todo cerrado, sin sesión
            self.assertTrue(r['razones'])
            self.assertLessEqual(len(r['razones']), 3)

    def test_visitante_sin_cuenta_no_ve_razones_de_pasaporte(self):
        from django.contrib.auth.models import AnonymousUser
        for r in self.hoy(user=AnonymousUser()):
            self.assertNotIn('Te falta su gema', self.textos(r))

    def test_aparece_en_el_inicio_con_otra_opcion(self):
        html = self.client.get('/').content.decode()
        self.assertIn('Tu joya de hoy', html)
        self.assertIn('data-otra', html)
        self.assertIn('js/joya_hoy.js', html)
        self.assertEqual(html.count('class="jo-hoy"'), len(self.locales))  # menos de 8 locales: todos
        self.client.force_login(self.user)
        self.assertContains(self.client.get('/'), 'Hoy te recomendamos')

    def test_sin_locales_no_se_muestra(self):
        Local.objects.all().delete()
        self.assertNotContains(self.client.get('/'), 'Tu joya de hoy')
