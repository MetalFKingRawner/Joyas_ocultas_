import datetime

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase

from locales.models import Local, TipoGema
from .models import Canje, NivelRecompensa, ProgresoFidelidad, TarjetaFidelidad, canjear_recompensa, sumar_sello


class FidelidadBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        gema = TipoGema.objects.create(nombre='Rubí', color_hex='#C41E3A')
        cls.local = Local.objects.create(
            nombre='Café Test', descripcion_corta='x', historia='x', direccion='x',
            horario_apertura=datetime.time(9), horario_cierre=datetime.time(20),
            dias_operacion='L-D', gema_principal=gema,
        )
        cls.tarjeta = TarjetaFidelidad.objects.create(
            local=cls.local, visitas_requeridas=3, recompensa_descripcion='Café gratis'
        )
        cls.user = User.objects.create_user('ana', password='pw12345678')
        cls.url = f'/fidelidad/canjear/{cls.tarjeta.id}/'

    def progreso(self, visitas):
        return ProgresoFidelidad.objects.create(usuario=self.user, tarjeta=self.tarjeta, visitas_acumuladas=visitas)


class CanjeTests(FidelidadBase):
    def setUp(self):
        self.client.force_login(self.user)

    def test_sin_visitas_suficientes_no_resta_nada(self):
        p = self.progreso(2)
        self.client.post(self.url)
        p.refresh_from_db()
        self.assertEqual((p.visitas_acumuladas, p.recompensas_canjeadas), (2, 0))

    def test_con_visitas_suficientes_canjea_y_empieza_otra_ronda(self):
        p = self.progreso(3)
        self.client.post(self.url)
        p.refresh_from_db()
        self.assertEqual((p.visitas_acumuladas, p.recompensas_canjeadas, p.ronda), (0, 1, 2))

    def test_doble_clic_no_canjea_dos_veces(self):
        p = self.progreso(3)
        self.client.post(self.url)
        self.client.post(self.url)
        p.refresh_from_db()
        self.assertEqual((p.visitas_acumuladas, p.recompensas_canjeadas), (0, 1))

    def test_get_no_canjea(self):
        p = self.progreso(3)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        p.refresh_from_db()
        self.assertEqual(p.recompensas_canjeadas, 0)


class TarjetaMinimoTests(FidelidadBase):
    def test_cero_visitas_requeridas_se_rechaza(self):
        self.tarjeta.visitas_requeridas = 0
        with self.assertRaises(ValidationError):
            self.tarjeta.full_clean()

    def test_una_visita_requerida_es_valida(self):
        self.tarjeta.visitas_requeridas = 1
        self.tarjeta.full_clean()

    def test_tarjeta_en_cero_no_rompe_ni_regala_recompensas(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(visitas_requeridas=0)
        p = ProgresoFidelidad.objects.create(
            usuario=self.user, tarjeta=TarjetaFidelidad.objects.get(pk=self.tarjeta.pk), visitas_acumuladas=2
        )
        self.assertEqual(p.porcentaje, 0)
        self.assertFalse(p.recompensa_disponible)


class NivelesRondasBienvenidaTests(FidelidadBase):
    """Premios intermedios, límite de rondas por explorador y regalo de bienvenida."""

    def setUp(self):
        self.tarjeta = TarjetaFidelidad.objects.get(pk=self.tarjeta.pk)

    def visitar(self, veces=1, primera=False):
        for i in range(veces):
            p = sumar_sello(self.user, self.tarjeta, primera_visita=primera and i == 0)
        return p

    def canjear(self, clave=None):
        return canjear_recompensa(self.user, self.tarjeta, clave=clave)

    def estado(self):
        return ProgresoFidelidad.objects.select_related('tarjeta').get(usuario=self.user, tarjeta=self.tarjeta)

    def test_niveles_intermedios_se_ganan_en_orden(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(visitas_requeridas=6, recompensa_descripcion='Descuento')
        self.tarjeta.refresh_from_db()
        NivelRecompensa.objects.create(tarjeta=self.tarjeta, visitas=2, recompensa='Café')
        NivelRecompensa.objects.create(tarjeta=self.tarjeta, visitas=4, recompensa='Postre')
        self.visitar(2)
        self.assertEqual([p['recompensa'] for p in self.estado().recompensas_pendientes()], ['Café'])
        self.assertEqual(self.canjear().recompensa, 'Café')
        self.assertIsNone(self.canjear())                    # el café no se repite en la ronda
        self.visitar(2)
        e = self.estado().estado()
        self.assertEqual([n['estado'] for n in e['niveles']], ['canjeado', 'disponible', 'pendiente'])
        self.assertEqual(e['siguiente']['recompensa'], 'Descuento')
        self.visitar(2)
        # Llena con dos premios por recoger: se pueden pedir en cualquier orden.
        self.assertEqual(self.canjear(clave=6).recompensa, 'Descuento')
        self.assertEqual(self.estado().ronda, 1)             # falta el postre: no se reinicia aún
        self.assertEqual(self.canjear(clave=4).recompensa, 'Postre')
        p = self.estado()
        self.assertEqual((p.ronda, p.visitas_acumuladas, p.recompensas_canjeadas), (2, 0, 3))

    def test_tarjeta_llena_no_suma_mas_sellos(self):
        p = self.visitar(5)
        self.assertEqual(p.visitas_acumuladas, 3)

    def test_rondas_limitadas(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(rondas_maximas=2)
        self.tarjeta.refresh_from_db()
        self.visitar(3); self.canjear()
        self.visitar(3); self.canjear()
        p = self.estado()
        self.assertTrue(p.completada)
        self.assertEqual(self.visitar(3).visitas_acumuladas, 3)      # ya no suma
        self.assertIsNone(self.canjear())
        self.assertEqual(Canje.objects.count(), 2)

    def test_se_termina_al_completarla(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(al_completar='terminar', rondas_maximas=5)
        self.tarjeta.refresh_from_db()
        self.assertEqual(self.tarjeta.rondas_totales, 1)
        self.visitar(3); self.canjear()
        self.assertTrue(self.estado().completada)

    def test_bienvenida_solo_en_la_primera_visita(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(bienvenida_descripcion='10% de descuento')
        self.tarjeta.refresh_from_db()
        self.visitar(1, primera=True)
        pendientes = self.estado().recompensas_pendientes()
        self.assertEqual([(p['clave'], p['recompensa']) for p in pendientes], [('bienvenida', '10% de descuento')])
        canje = self.canjear('bienvenida')
        self.assertTrue(canje.es_bienvenida)
        self.visitar(1)                                            # visitas siguientes: no hay otra
        self.assertFalse(self.estado().bienvenida_disponible)
        self.assertIsNone(self.canjear('bienvenida'))

    def test_un_cliente_de_siempre_no_gana_bienvenida(self):
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(bienvenida_descripcion='Postre')
        self.tarjeta.refresh_from_db()
        self.visitar(2, primera=False)
        self.assertFalse(self.estado().bienvenida_disponible)

    def test_premios_ganados_valen_con_la_tarjeta_pausada(self):
        self.visitar(3)
        TarjetaFidelidad.objects.filter(pk=self.tarjeta.pk).update(activa=False)
        self.tarjeta.refresh_from_db()
        self.assertIsNotNone(self.canjear())

    def test_canje_del_explorador_por_clave(self):
        NivelRecompensa.objects.create(tarjeta=self.tarjeta, visitas=1, recompensa='Galleta')
        self.visitar(3)
        self.client.force_login(self.user)
        r = self.client.post(self.url, {'clave': '3'}, follow=True)
        self.assertContains(r, 'Café gratis')
        self.assertEqual(list(Canje.objects.values_list('recompensa', flat=True)), ['Café gratis'])
