import datetime
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from .models import Local, Mood, TipoGema


def a_las(*args):
    """Congela 'ahora' en una fecha/hora UTC."""
    return mock.patch(
        'django.utils.timezone.now',
        return_value=datetime.datetime(*args, tzinfo=datetime.timezone.utc),
    )


class HoraLocalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )

    def abierto(self):
        return self.client.get('/explorar/').context['resultados'][0]['abierto_ahora']

    def test_zona_horaria_configurada(self):
        self.assertEqual(timezone.get_current_timezone_name(), 'America/Mexico_City')

    def test_abierto_a_las_730pm_hora_de_mexico(self):
        # 01:30 UTC del 9 = 19:30 en Oaxaca; el local cierra a las 20:00.
        with a_las(2026, 12, 9, 1, 30):
            self.assertTrue(self.abierto())

    def test_cerrado_a_las_9pm_hora_de_mexico(self):
        # 03:00 UTC del 9 = 21:00 en Oaxaca.
        with a_las(2026, 12, 9, 3, 0):
            self.assertFalse(self.abierto())

    def test_cerrado_a_las_8am_hora_de_mexico(self):
        # 14:00 UTC = 08:00 en Oaxaca, aún no abre (en UTC "parecería" abierto).
        with a_las(2026, 12, 9, 14, 0):
            self.assertFalse(self.abierto())


from django.contrib.auth.models import User  # noqa: E402

from fidelidad.models import ProgresoFidelidad, TarjetaFidelidad  # noqa: E402
from visitas.models import Resena, Visita  # noqa: E402
from .models import FotoLocal  # noqa: E402


def crear_local(gema, nombre, apertura=9, cierre=20, **extra):
    return Local.objects.create(
        nombre=nombre, descripcion_corta='x', historia='x', direccion='x',
        horario_apertura=datetime.time(apertura), horario_cierre=datetime.time(cierre),
        dias_operacion='L-D', gema_principal=gema, **extra,
    )


class AbiertoANocturnoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gema = TipoGema.objects.create(nombre='Amatista', color_hex='#9966CC')

    def test_horario_normal(self):
        l = crear_local(self.gema, 'Día', 9, 20)
        self.assertTrue(l.abierto_a(datetime.time(9, 0)))
        self.assertTrue(l.abierto_a(datetime.time(20, 0)))
        self.assertFalse(l.abierto_a(datetime.time(8, 59)))
        self.assertFalse(l.abierto_a(datetime.time(23, 0)))

    def test_horario_que_cruza_la_medianoche(self):
        bar = crear_local(self.gema, 'Bar', 20, 2)
        self.assertTrue(bar.abierto_a(datetime.time(23, 0)))
        self.assertTrue(bar.abierto_a(datetime.time(1, 0)))
        self.assertTrue(bar.abierto_a(datetime.time(20, 0)))
        self.assertFalse(bar.abierto_a(datetime.time(2, 1)))
        self.assertFalse(bar.abierto_a(datetime.time(15, 0)))

    def test_explorar_marca_abierto_un_bar_de_madrugada(self):
        crear_local(self.gema, 'Bar', 20, 2)
        with a_las(2026, 12, 9, 7, 0):  # 01:00 en Oaxaca
            r = self.client.get('/explorar/')
        self.assertTrue(r.context['resultados'][0]['abierto_ahora'])


class ExplorarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.romantico = Mood.objects.create(nombre='Cita romántica', icono='heart')
        cls.estudio = Mood.objects.create(nombre='Para concentrarse', icono='book')
        cls.a = crear_local(cls.gema, 'Alfa', 9, 20)
        cls.b = crear_local(cls.gema, 'Beta', 9, 20)
        cls.c = crear_local(cls.gema, 'Cerrado', 9, 10)
        cls.a.moods.add(cls.romantico)
        cls.b.moods.add(cls.estudio)

    def test_filtra_por_mood_y_muestra_coincide_con(self):
        with a_las(2026, 12, 9, 20, 0):  # 14:00 en Oaxaca
            r = self.client.get(f'/explorar/?mood={self.romantico.slug}')
        self.assertEqual([x['local'].nombre for x in r.context['resultados']], ['Alfa'])
        self.assertContains(r, 'Coincide con Cita romántica')
        self.assertNotContains(r, '% match')

    def test_sin_mood_no_hay_etiqueta_de_coincidencia(self):
        r = self.client.get('/explorar/')
        self.assertNotContains(r, 'Coincide con')

    def test_mood_inexistente_muestra_todas_con_aviso(self):
        r = self.client.get('/explorar/?mood=no-existe')
        self.assertEqual(len(r.context['resultados']), 3)
        self.assertContains(r, 'Ese mood no existe')

    def test_abiertos_primero_y_luego_alfabetico(self):
        with a_las(2026, 12, 9, 20, 0):  # 14:00: Cerrado cierra a las 10
            r = self.client.get('/explorar/')
        self.assertEqual([x['local'].nombre for x in r.context['resultados']], ['Alfa', 'Beta', 'Cerrado'])

    def test_la_pagina_actualiza_titulo_subtitulo_y_pastillas_con_htmx(self):
        r = self.client.get(f'/explorar/?mood={self.romantico.slug}', HTTP_HX_REQUEST='true')
        html = r.content.decode()
        for ident in ('explorarTitulo', 'explorarSubtitulo', 'explorarMoods', 'resultadosWrapper'):
            self.assertIn(f'id="{ident}"', html)
        self.assertIn('hx-select-oob="#explorarHero,#explorarConteo"', html)
        self.assertIn('id="explorarHero"', html.split('id="tituloExplorar"')[0])  # el título va dentro del encabezado
        self.assertIn('Cita romántica', html.split('id="tituloExplorar"')[1][:200])

    def test_usa_la_foto_de_portada(self):
        FotoLocal.objects.create(local=self.a, imagen='locales/otra.jpg', orden=0)
        FotoLocal.objects.create(local=self.a, imagen='locales/portada.jpg', es_portada=True, orden=5)
        r = self.client.get('/explorar/')
        self.assertContains(r, '/media/locales/portada.jpg')
        self.assertNotContains(r, '/media/locales/otra.jpg')

    def test_consultas_constantes_aunque_haya_mas_locales(self):
        self.client.get('/explorar/')  # calienta cachés de contenttypes, etc.
        with CaptureQueriesContext(connection) as pocas:
            self.client.get('/explorar/')
        for i in range(5):
            l = crear_local(self.gema, f'Extra {i}')
            FotoLocal.objects.create(local=l, imagen=f'locales/e{i}.jpg')
            FotoLocal.objects.create(local=l, imagen=f'locales/f{i}.jpg')
        with CaptureQueriesContext(connection) as muchas:
            self.client.get('/explorar/')
        self.assertEqual(len(pocas), len(muchas))


class DetalleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = crear_local(cls.gema, 'Detalle')
        cls.tarjeta = TarjetaFidelidad.objects.create(
            local=cls.local, visitas_requeridas=3, recompensa_descripcion='Café gratis'
        )
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.url = f'/local/{cls.local.slug}/'

    def test_ver_la_pagina_no_crea_progreso_de_fidelidad(self):
        self.client.force_login(self.user)
        r = self.client.get(self.url)
        self.assertEqual(ProgresoFidelidad.objects.count(), 0)
        self.assertContains(r, '0 / 3 visitas')

    def test_muestra_progreso_guardado(self):
        ProgresoFidelidad.objects.create(usuario=self.user, tarjeta=self.tarjeta, visitas_acumuladas=2)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.url), '2 / 3 visitas')

    def test_portada_y_galeria(self):
        # Sin fotos ni una extra: no hay sección de galería vacía (ni placeholders)
        self.assertNotContains(self.client.get(self.url), 'jo-fi-galeria')
        FotoLocal.objects.create(local=self.local, imagen='locales/a.jpg', orden=0)
        self.assertNotContains(self.client.get(self.url), 'jo-fi-galeria')  # la única foto va de portada
        FotoLocal.objects.create(local=self.local, imagen='locales/b.jpg', orden=1)
        FotoLocal.objects.create(local=self.local, imagen='locales/portada.jpg', es_portada=True, orden=9)
        html = self.client.get(self.url).content.decode()
        portada = html.split('jo-fi-portada-foto')[1][:300]
        self.assertIn('locales/portada.jpg', portada)
        galeria = html.split('<div class="jo-fi-galeria">')[1].split('</section>')[0]
        self.assertIn('locales/a.jpg', galeria)
        self.assertIn('locales/b.jpg', galeria)
        self.assertNotIn('locales/portada.jpg', galeria)

    def test_como_llegar_y_llamar(self):
        self.local.latitud, self.local.longitud, self.local.telefono = 17.061445, -96.72001, '951 123 4567'
        self.local.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'https://www.google.com/maps/dir/?api=1&amp;destination=17.061445,-96.720010"')
        self.assertContains(r, 'https://waze.com/ul?ll=17.061445,-96.720010&amp;navigate=yes')
        self.assertContains(r, 'href="tel:9511234567"')
        self.assertContains(r, 'id="fichaMapa"')

    def test_medalla_solo_para_pioneros(self):
        self.local.es_socio_fundador = False
        self.local.save()
        self.assertNotContains(self.client.get(self.url), 'jo-fi-medalla')
        self.local.es_socio_fundador = True
        self.local.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'class="jo-fi-medalla"')
        self.assertContains(r, 'jo-fi-historia-pionero')

    def test_cuenta_de_visitas_en_singular_y_plural(self):
        u = User.objects.create_user('viajero', password='pw12345678')
        self.client.force_login(u)
        Visita.objects.create(usuario=u, local=self.local)
        self.assertContains(self.client.get(self.url), 'Has venido 1 vez.')
        Visita.objects.create(usuario=u, local=self.local)
        self.assertContains(self.client.get(self.url), 'Has venido 2 veces.')

    def test_enlace_de_google_maps_tiene_prioridad(self):
        self.local.latitud, self.local.longitud = 17.061445, -96.72001
        self.local.google_maps_url = 'https://maps.app.goo.gl/AbC123xyz'
        self.local.save()
        r = self.client.get(self.url)
        self.assertEqual(r.context['como_llegar']['google'], 'https://maps.app.goo.gl/AbC123xyz')
        self.assertNotContains(r, 'maps/dir/')
        self.assertContains(r, 'waze.com/ul?ll=17.061445')  # Waze sigue con coordenadas

    def test_valida_que_sea_un_enlace_de_google_maps(self):
        from django.core.exceptions import ValidationError
        from .models import validar_enlace_google_maps
        for bueno in ['https://maps.app.goo.gl/AbC123', 'https://goo.gl/maps/xyz',
                      'https://www.google.com/maps/place/Caf%C3%A9/@17.06,-96.72,17z',
                      'https://www.google.com.mx/maps/place/x', 'https://maps.google.com/?cid=123']:
            validar_enlace_google_maps(bueno)
        for malo in ['http://maps.app.goo.gl/AbC123', 'https://evil.com/maps',
                     'https://www.google.com/search?q=cafe', 'https://maps.app.goo.gl.evil.com/x',
                     'https://goo.gl/abc']:
            with self.assertRaises(ValidationError, msg=malo):
                validar_enlace_google_maps(malo)

    def test_sin_coordenadas_busca_la_direccion_y_no_hay_mapa(self):
        self.local.latitud = self.local.longitud = None
        self.local.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'https://www.google.com/maps/search/?api=1&amp;query=')
        self.assertNotContains(r, 'waze.com')
        self.assertNotContains(r, 'id="fichaMapa"')

    def test_resumen_de_reseñas_por_estrellas(self):
        for i, c in enumerate([5, 5, 4]):
            u = User.objects.create_user(f'r{i}', password='pw12345678')
            Resena.objects.create(usuario=u, local=self.local, calificacion=c)
        r = self.client.get(self.url)
        self.assertAlmostEqual(r.context['promedio'], 14 / 3)
        self.assertEqual([d['cuantas'] for d in r.context['distribucion']], [2, 1, 0, 0, 0])
        self.assertEqual(r.context['distribucion'][0]['porcentaje'], 67)
        self.assertContains(r, 'Visita verificada con QR', count=3)

    def test_te_podria_gustar_prioriza_moods_en_comun(self):
        mood = Mood.objects.create(nombre='Antojo de prueba')
        self.local.moods.add(mood)
        gema = self.local.gema_principal
        sin_mood = crear_local(gema, 'Aaa sin mood')
        con_mood = crear_local(gema, 'Zzz con mood')
        con_mood.moods.add(mood)
        inactivo = crear_local(gema, 'Inactivo', activo=False)
        parecidos = [p['local'] for p in self.client.get(self.url).context['parecidos']]
        self.assertEqual(parecidos[:2], [con_mood, sin_mood])
        self.assertNotIn(self.local, parecidos)
        self.assertNotIn(inactivo, parecidos)

    def test_consultas_no_crecen_con_las_reseñas(self):
        for i in range(2):
            u = User.objects.create_user(f'u{i}', password='pw12345678')
            Resena.objects.create(usuario=u, local=self.local, calificacion=4)
        self.client.get(self.url)
        with CaptureQueriesContext(connection) as pocas:
            self.client.get(self.url)
        for i in range(2, 8):
            u = User.objects.create_user(f'u{i}', password='pw12345678')
            Resena.objects.create(usuario=u, local=self.local, calificacion=5)
        with CaptureQueriesContext(connection) as muchas:
            self.client.get(self.url)
        self.assertEqual(len(pocas), len(muchas))


class ExplorarFiltrosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rubi = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.jade = TipoGema.objects.create(nombre='Jade', color_hex='#00A86B')
        cls.alfa = crear_local(cls.rubi, 'Alfa Café', 9, 20, rango_precio='$')
        cls.beta = crear_local(cls.jade, 'Beta Bistró', 9, 20, rango_precio='$$')
        cls.noche = crear_local(cls.rubi, 'Cerrado', 9, 10, rango_precio='$$$')
        cls.user = User.objects.create_user('ana', password='pw12345678')

    def nombres(self, url):
        with a_las(2026, 12, 9, 20, 0):  # 14:00 en Oaxaca
            r = self.client.get(url)
        return [x['local'].nombre for x in r.context['resultados']]

    def test_busca_por_nombre(self):
        self.assertEqual(self.nombres('/explorar/?q=bistr'), ['Beta Bistró'])

    def test_solo_abiertos(self):
        self.assertNotIn('Cerrado', self.nombres('/explorar/?abierto=1'))

    def test_precio_y_gema(self):
        self.assertEqual(self.nombres('/explorar/?precio=$&precio=$$$'), ['Alfa Café', 'Cerrado'])
        self.assertEqual(self.nombres(f'/explorar/?gema={self.jade.pk}'), ['Beta Bistró'])

    def test_mejor_calificados_primero(self):
        Resena.objects.create(usuario=self.user, local=self.noche, calificacion=5)
        Resena.objects.create(usuario=User.objects.create_user('b'), local=self.beta, calificacion=3)
        self.assertEqual(self.nombres('/explorar/?orden=calificados'), ['Cerrado', 'Beta Bistró', 'Alfa Café'])

    def test_orden_desconocido_usa_recomendados(self):
        self.assertEqual(self.nombres('/explorar/?orden=hackeo'), ['Alfa Café', 'Beta Bistró', 'Cerrado'])

    def test_por_descubrir_y_sello_de_visitada(self):
        Visita.objects.create(usuario=self.user, local=self.alfa)
        self.client.force_login(self.user)
        self.assertNotIn('Alfa Café', self.nombres('/explorar/?descubrir=1'))
        self.assertContains(self.client.get('/explorar/'), 'Ya la visitaste')

    def test_filtros_de_cuenta_se_ignoran_sin_sesion(self):
        self.assertEqual(len(self.nombres('/explorar/?descubrir=1&gema_nueva=1')), 3)

    def test_sorprendeme_respeta_los_filtros(self):
        r = self.client.get(f'/explorar/sorprendeme/?gema={self.jade.pk}')
        self.assertRedirects(r, f'/local/{self.beta.slug}/')

    def test_sorprendeme_prefiere_lo_no_visitado(self):
        Visita.objects.create(usuario=self.user, local=self.alfa)
        Visita.objects.create(usuario=self.user, local=self.noche)
        self.client.force_login(self.user)
        for _ in range(5):
            self.assertRedirects(self.client.get('/explorar/sorprendeme/'), f'/local/{self.beta.slug}/')

    def test_sorprendeme_sin_resultados_regresa_a_explorar(self):
        r = self.client.get('/explorar/sorprendeme/?q=nada-por-aqui')
        self.assertRedirects(r, '/explorar/?q=nada-por-aqui')

    def test_sin_resultados_por_filtros_ofrece_quitarlos(self):
        r = self.client.get('/explorar/?q=nada-por-aqui')
        self.assertContains(r, 'Ninguna joya cumple todo eso')


class ExplorarMapaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Jade', color_hex='#00A86B')
        cls.con = crear_local(gema, 'Con Mapa', latitud='17.061445', longitud='-96.720010')
        cls.sin = crear_local(gema, 'Sin Mapa')

    def test_tarjetas_traen_coordenadas_con_punto_decimal(self):
        html = self.client.get('/explorar/').content.decode()
        self.assertIn('data-lat="17.061445" data-lng="-96.720010"', html)  # sin coma aunque el idioma sea es-mx
        tarjeta_sin = html.split('data-nombre="Sin Mapa"')[1].split('>')[0]
        self.assertNotIn('data-lat', tarjeta_sin)

    def test_vista_mapa_se_recuerda_en_la_url(self):
        self.assertContains(self.client.get('/explorar/?vista=mapa'), 'data-vista="mapa"')
        self.assertContains(self.client.get('/explorar/?vista=otra'), 'data-vista="lista"')

    def test_mas_cercanos_responde_como_recomendados(self):
        r = self.client.get('/explorar/?orden=cercanos')
        self.assertEqual(r.context['filtros']['orden'], 'cercanos')
        self.assertContains(r, '<option value="cercanos" data-icono="map-pin" selected>')
        self.assertEqual(len(r.context['resultados']), 2)


from django.core.exceptions import ValidationError  # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402

from .models import MenuPagina  # noqa: E402


class MenuDelLocalTests(TestCase):
    """El menú se muestra tal cual lo tiene el negocio: fotos con visor, PDF en otra pestaña o un enlace."""

    @classmethod
    def setUpTestData(cls):
        cls.gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = crear_local(cls.gema, 'Con menú')
        cls.url = f'/local/{cls.local.slug}/'

    def hoja(self, nombre, **extra):
        # Se guarda solo el nombre: la ficha no lee el archivo, solo arma su URL.
        return MenuPagina.objects.create(local=self.local, archivo=f'menus/{nombre}', **extra)

    def test_sin_menu_no_aparece_la_seccion(self):
        r = self.client.get(self.url)
        self.assertNotContains(r, 'id="fichaMenu"')
        self.assertNotContains(r, 'id="menuVisor"')

    def test_fotos_abren_el_visor_y_pdf_en_otra_pestana(self):
        self.hoja('comida.jpg', titulo='Comida', orden=1)
        self.hoja('bebidas.webp', orden=2)
        self.hoja('completo.pdf', titulo='Menú completo', orden=3)
        r = self.client.get(self.url)
        self.assertContains(r, 'id="fichaMenu"')
        self.assertContains(r, 'id="menuVisor"')
        self.assertContains(r, 'data-menu-visor="0"')
        self.assertContains(r, 'data-menu-visor="1"')
        self.assertNotContains(r, 'data-menu-visor="2"')  # el PDF no va al visor de imágenes
        self.assertContains(r, 'href="/media/menus/completo.pdf" target="_blank"')
        self.assertContains(r, 'Hoja 2')
        self.assertContains(r, 'Actualizado el')

    def test_solo_pdf_no_pone_visor(self):
        self.hoja('menu.PDF')
        r = self.client.get(self.url)
        self.assertContains(r, 'Ver menú en PDF')
        self.assertNotContains(r, 'id="menuVisor"')

    def test_solo_enlace(self):
        self.local.menu_url = 'https://ejemplo.com/menu'
        self.local.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'Ver su menú en línea')
        self.assertContains(r, 'href="https://ejemplo.com/menu"')
        self.assertNotContains(r, 'Actualizado el')

    def test_solo_acepta_imagen_o_pdf_y_hasta_10_mb(self):
        malo = MenuPagina(local=self.local, archivo=SimpleUploadedFile('menu.docx', b'x'))
        with self.assertRaises(ValidationError):
            malo.full_clean()
        pesado = MenuPagina(local=self.local, archivo=SimpleUploadedFile('menu.pdf', b'x' * (10 * 1024 * 1024 + 1)))
        with self.assertRaises(ValidationError):
            pesado.full_clean()
        bueno = MenuPagina(local=self.local, archivo=SimpleUploadedFile('menu.pdf', b'%PDF-1.4'))
        bueno.full_clean()

    def test_enlace_debe_ser_https(self):
        self.local.menu_url = 'http://ejemplo.com/menu'
        with self.assertRaises(ValidationError):
            self.local.full_clean()


from locales.models import Servicio  # noqa: E402


class ServiciosFichaYExplorarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.con_wifi = crear_local(cls.gema, 'Con wifi')
        cls.con_todo = crear_local(cls.gema, 'Con todo')
        cls.sin_nada = crear_local(cls.gema, 'Sin nada')
        cls.wifi = Servicio.objects.get(slug='wifi')
        cls.perros = Servicio.objects.get(slug='pet-friendly')
        cls.con_wifi.servicios.add(cls.wifi)
        cls.con_todo.servicios.add(cls.wifi, cls.perros)

    def test_catalogo_inicial_y_moods_reacomodados(self):
        self.assertTrue(Servicio.objects.filter(slug='terraza').exists())
        slugs = set(Mood.objects.values_list('slug', flat=True))
        self.assertNotIn('pet-friendly', slugs)
        self.assertNotIn('al-aire-libre', slugs)
        self.assertTrue({'en-familia', 'para-celebrar', 'de-noche'} <= slugs)

    def test_ficha_muestra_iconos_con_su_significado(self):
        r = self.client.get(f'/local/{self.con_todo.slug}/')
        self.assertContains(r, 'ti ti-paw')
        self.assertContains(r, 'data-servicio')
        self.assertContains(r, 'Tu mascota es bienvenida')
        self.assertContains(r, '?servicio=pet-friendly')
        self.assertNotContains(self.client.get(f'/local/{self.sin_nada.slug}/'), 'data-servicio')

    def test_servicio_inactivo_no_se_muestra(self):
        Servicio.objects.filter(pk=self.perros.pk).update(activo=False)
        self.assertNotContains(self.client.get(f'/local/{self.con_todo.slug}/'), 'ti ti-paw')

    def test_filtrar_por_uno_o_varios_servicios(self):
        r = self.client.get('/explorar/?servicio=wifi')
        nombres = {x['local'].nombre for x in r.context['resultados']}
        self.assertEqual(nombres, {'Con wifi', 'Con todo'})
        r = self.client.get('/explorar/?servicio=wifi&servicio=pet-friendly')
        self.assertEqual({x['local'].nombre for x in r.context['resultados']}, {'Con todo'})
        self.assertTrue(r.context['hay_filtros'])

    def test_enlace_viejo_de_mood_lleva_al_servicio(self):
        r = self.client.get('/explorar/?mood=pet-friendly&abierto=1')
        self.assertEqual(r.status_code, 302)
        self.assertIn('servicio=pet-friendly', r['Location'])
        self.assertIn('abierto=1', r['Location'])
        self.assertNotIn('mood=', r['Location'])
        r = self.client.get('/explorar/?mood=al-aire-libre')
        self.assertIn('servicio=terraza', r['Location'])
