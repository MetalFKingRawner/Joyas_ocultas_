"""¿El explorador está en el local cuando registra su visita?

El navegador manda su ubicación una sola vez, dentro del formulario (nunca en la URL).
Aquí solo se compara con las coordenadas del local: no se guarda ni se registra en logs.
"""
import math
from dataclasses import dataclass

# Radio permitido alrededor del pin del local. Dentro de un edificio el GPS puede fallar
# 50 m o más, así que se da un margen extra según la precisión que reporta el teléfono.
RADIO_METROS = 150
MARGEN_PRECISION_MAX = 200      # el margen por imprecisión nunca pasa de esto
PRECISION_INSERVIBLE = 2000     # con más error que esto, la lectura no sirve para decidir


@dataclass
class Resultado:
    ok: bool
    motivo: str = ''            # 'sin_ubicacion' | 'imprecisa' | 'lejos' | 'sin_coordenadas_local'
    distancia: float | None = None


def distancia_metros(lat1, lng1, lat2, lng2):
    """Distancia en metros entre dos puntos (fórmula del haversine)."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _numero(valor, minimo, maximo):
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and minimo <= n <= maximo else None


def verificar(local, datos):
    """Revisa lat/lng/precision enviados en el POST contra el pin del local."""
    if local.latitud is None or local.longitud is None:
        return Resultado(True, 'sin_coordenadas_local')

    lat = _numero(datos.get('lat'), -90, 90)
    lng = _numero(datos.get('lng'), -180, 180)
    if lat is None or lng is None:
        return Resultado(False, 'sin_ubicacion')

    precision = _numero(datos.get('precision'), 0, 1_000_000)
    if precision is None or precision > PRECISION_INSERVIBLE:
        return Resultado(False, 'imprecisa')

    distancia = distancia_metros(lat, lng, float(local.latitud), float(local.longitud))
    if distancia - min(precision, MARGEN_PRECISION_MAX) <= RADIO_METROS:
        return Resultado(True, distancia=distancia)
    return Resultado(False, 'lejos', distancia)


def distancia_legible(metros):
    if metros is None:
        return ''
    if metros < 1000:
        return f'{round(metros / 10) * 10:.0f} m'
    if metros < 10_000:
        return f'{metros / 1000:.1f} km'.replace('.0 km', ' km')
    return f'{metros / 1000:,.0f} km'
