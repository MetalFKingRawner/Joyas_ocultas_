"""Tarjetas de fidelidad.

Una tarjeta tiene N sellos (`visitas_requeridas`) y una recompensa final. El negocio puede
agregar hasta 2 niveles intermedios (ej. 5 → café, 10 → postre, 20 → 15% de descuento).

Cada explorador avanza por "rondas": al llenar la tarjeta y recibir todas sus recompensas,
la tarjeta se reinicia o se termina, según lo que decida el negocio, y puede limitarse
el número de rondas por explorador (así un cliente de siempre no recibe premios sin fin).

Opcionalmente, una recompensa de bienvenida en la primera visita, para atraer clientes nuevos.
"""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from locales.models import Local

MAX_NIVELES_INTERMEDIOS = 2


class TarjetaFidelidad(models.Model):
    AL_COMPLETAR = [
        ('reiniciar', 'Se reinicia y empieza otra ronda'),
        ('terminar', 'Se termina'),
    ]

    local = models.OneToOneField(Local, related_name='tarjeta_fidelidad', on_delete=models.CASCADE)
    visitas_requeridas = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1)])
    recompensa_descripcion = models.CharField(max_length=200, help_text="Recompensa final. Ej: Bebida gratis, 15% de descuento")
    activa = models.BooleanField(default=True)
    al_completar = models.CharField(max_length=10, choices=AL_COMPLETAR, default='reiniciar')
    rondas_maximas = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)],
        help_text='Cuántas veces puede completar la tarjeta cada explorador. Vacío = sin límite.',
    )
    bienvenida_descripcion = models.CharField(
        max_length=200, blank=True, help_text='Recompensa en la primera visita (opcional). Ej: 10% de descuento',
    )

    def __str__(self):
        return f"Fidelidad {self.local.nombre} ({self.visitas_requeridas} visitas)"

    def niveles(self):
        """Todos los premios de la tarjeta en orden: los intermedios y al final el de la tarjeta llena."""
        if self.visitas_requeridas < 1:
            return []       # tarjeta mal configurada: no regala nada
        if not hasattr(self, '_niveles'):
            intermedios = [
                (n.visitas, n.recompensa) for n in self.niveles_intermedios.all()
                if 0 < n.visitas < self.visitas_requeridas
            ]
            self._niveles = [
                {'visitas': v, 'recompensa': r, 'final': False} for v, r in sorted(intermedios)
            ] + [{'visitas': self.visitas_requeridas, 'recompensa': self.recompensa_descripcion, 'final': True}]
        return self._niveles

    @property
    def tiene_limite(self):
        return self.al_completar == 'terminar' or self.rondas_maximas is not None

    @property
    def rondas_totales(self):
        """Rondas que puede completar cada explorador (None = sin límite)."""
        return 1 if self.al_completar == 'terminar' else self.rondas_maximas


class NivelRecompensa(models.Model):
    """Premio intermedio: al juntar `visitas` sellos (menos que la tarjeta completa)."""
    tarjeta = models.ForeignKey(TarjetaFidelidad, on_delete=models.CASCADE, related_name='niveles_intermedios')
    visitas = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    recompensa = models.CharField(max_length=200)

    class Meta:
        ordering = ['visitas']
        verbose_name = 'nivel intermedio'
        verbose_name_plural = 'niveles intermedios'
        constraints = [
            models.UniqueConstraint(fields=['tarjeta', 'visitas'], name='nivel_unico_por_sello'),
        ]

    def __str__(self):
        return f'{self.visitas} visitas → {self.recompensa}'


class ProgresoFidelidad(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='progresos_fidelidad')
    tarjeta = models.ForeignKey(TarjetaFidelidad, on_delete=models.CASCADE, related_name='progresos')
    # Sellos de la ronda actual (nunca pasa de visitas_requeridas).
    visitas_acumuladas = models.PositiveSmallIntegerField(default=0)
    recompensas_canjeadas = models.PositiveSmallIntegerField(default=0)
    ronda = models.PositiveSmallIntegerField(default=1)
    completada = models.BooleanField(default=False, help_text='Ya usó todas las rondas que permite la tarjeta.')
    bienvenida_disponible = models.BooleanField(default=False)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('usuario', 'tarjeta')

    # --- Estado (se calcula a partir de los canjes de la ronda) ---

    def _sellos_canjeados(self):
        """Niveles (por número de sello) ya canjeados en esta ronda."""
        if not hasattr(self, '_canjeados'):
            self._canjeados = set(
                Canje.objects.filter(tarjeta_id=self.tarjeta_id, usuario_id=self.usuario_id,
                                     ronda=self.ronda, es_bienvenida=False)
                .values_list('sello', flat=True)
            ) if self.pk else set()
        return self._canjeados

    def recompensas_pendientes(self):
        """Lo que puede pedir ahora mismo: [{'clave', 'recompensa', 'sello', 'es_bienvenida'}].

        Lo ya ganado se respeta aunque el negocio pause la tarjeta.
        """
        pendientes = []
        if self.bienvenida_disponible and self.tarjeta.bienvenida_descripcion:
            pendientes.append({'clave': 'bienvenida', 'recompensa': self.tarjeta.bienvenida_descripcion,
                               'sello': 0, 'es_bienvenida': True})
        if self.completada:
            return pendientes
        canjeados = self._sellos_canjeados()
        for nivel in self.tarjeta.niveles():
            if nivel['visitas'] <= self.visitas_acumuladas and nivel['visitas'] not in canjeados:
                pendientes.append({'clave': str(nivel['visitas']), 'recompensa': nivel['recompensa'],
                                   'sello': nivel['visitas'], 'es_bienvenida': False})
        return pendientes

    @property
    def recompensa_disponible(self):
        return bool(self.recompensas_pendientes())

    @property
    def llena(self):
        return self.visitas_acumuladas >= self.tarjeta.visitas_requeridas

    @property
    def porcentaje(self):
        requeridas = self.tarjeta.visitas_requeridas
        if not requeridas:
            return 0
        return min(100, int((self.visitas_acumuladas / requeridas) * 100))

    def estado(self):
        """Todo lo que necesita una plantilla para dibujar la tarjeta del explorador."""
        tarjeta = self.tarjeta
        canjeados = self._sellos_canjeados()
        premios = {n['visitas']: n for n in tarjeta.niveles()}
        niveles = []
        for n in tarjeta.niveles():
            if n['visitas'] in canjeados:
                estado = 'canjeado'
            elif n['visitas'] <= self.visitas_acumuladas:
                estado = 'disponible'
            else:
                estado = 'pendiente'
            niveles.append({**n, 'estado': estado, 'faltan': max(0, n['visitas'] - self.visitas_acumuladas)})
        siguiente = next((n for n in niveles if n['estado'] == 'pendiente'), None)
        rondas = tarjeta.rondas_totales
        return {
            'sellos': [
                {'n': i, 'lleno': i <= self.visitas_acumuladas, 'premio': premios.get(i),
                 'final': i == tarjeta.visitas_requeridas}
                for i in range(1, tarjeta.visitas_requeridas + 1)
            ],
            'niveles': niveles,
            'siguiente': siguiente,
            'pendientes': self.recompensas_pendientes(),
            'llena': self.llena,
            'completada': self.completada,
            'ronda': self.ronda,
            'rondas': rondas,
            'ultima_ronda': rondas is not None and self.ronda >= rondas,
        }

    def __str__(self):
        return f"{self.usuario} · {self.tarjeta.local.nombre} ({self.visitas_acumuladas}/{self.tarjeta.visitas_requeridas})"


class Canje(models.Model):
    """Cada recompensa entregada, con su fecha y quién la confirmó (para el panel del negocio)."""
    tarjeta = models.ForeignKey(TarjetaFidelidad, on_delete=models.CASCADE, related_name='canjes')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='canjes')
    recompensa = models.CharField(max_length=200)
    # Qué premio fue: el nivel (por su número de sello) dentro de la ronda, o la bienvenida.
    sello = models.PositiveSmallIntegerField(default=0)
    ronda = models.PositiveSmallIntegerField(default=1)
    es_bienvenida = models.BooleanField(default=False)
    # Vacío si lo canjeó el propio explorador desde la ficha; si no, la persona del negocio que lo entregó.
    confirmado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.usuario} canjeó {self.recompensa} ({self.fecha:%d/%m/%Y})"


# --- Operaciones (llamarlas dentro de transaction.atomic) ---

def _cerrar_ronda_si_toca(progreso):
    """Tarjeta llena y sin premios por recoger: empieza otra ronda o se termina."""
    tarjeta = progreso.tarjeta
    if progreso.completada or not progreso.llena:
        return
    if any(not p['es_bienvenida'] for p in progreso.recompensas_pendientes()):
        return
    rondas = tarjeta.rondas_totales
    if rondas is not None and progreso.ronda >= rondas:
        progreso.completada = True
    else:
        progreso.ronda += 1
        progreso.visitas_acumuladas = 0
    progreso.__dict__.pop('_canjeados', None)


def sumar_sello(usuario, tarjeta, primera_visita=False):
    """Suma el sello de una visita. Devuelve el progreso (bloqueado para esta transacción)."""
    progreso, _ = ProgresoFidelidad.objects.get_or_create(usuario=usuario, tarjeta=tarjeta)
    progreso = ProgresoFidelidad.objects.select_for_update().select_related('tarjeta').get(pk=progreso.pk)
    if primera_visita and tarjeta.bienvenida_descripcion:
        progreso.bienvenida_disponible = True
    # Tarjeta llena (esperando que recoja sus premios) o terminada: la visita cuenta, el sello no.
    if not progreso.completada and not progreso.llena:
        progreso.visitas_acumuladas += 1
    progreso.save()
    return progreso


def canjear_recompensa(usuario, tarjeta, confirmado_por=None, clave=None):
    """Canjea un premio pendiente. Devuelve el Canje o None.

    `clave` es 'bienvenida' o el número de sello del nivel; si no se indica, el primero pendiente.
    Bloquea el progreso para que un doble clic (o el explorador y el negocio a la vez) no canjeen dos veces.
    """
    progreso = (ProgresoFidelidad.objects.select_for_update().select_related('tarjeta')
                .filter(usuario=usuario, tarjeta=tarjeta).first())
    if not progreso:
        return None
    pendientes = progreso.recompensas_pendientes()
    premio = next((p for p in pendientes if clave is None or p['clave'] == str(clave)), None)
    if not premio:
        return None

    canje = Canje.objects.create(
        tarjeta=tarjeta, usuario=usuario, recompensa=premio['recompensa'], confirmado_por=confirmado_por,
        sello=premio['sello'], ronda=progreso.ronda, es_bienvenida=premio['es_bienvenida'],
    )
    progreso.recompensas_canjeadas += 1
    if premio['es_bienvenida']:
        progreso.bienvenida_disponible = False
    else:
        progreso._sellos_canjeados().add(premio['sello'])
        _cerrar_ronda_si_toca(progreso)
    progreso.save()
    return canje
