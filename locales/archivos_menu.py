"""Revisa y prepara los archivos del menú antes de guardarlos.

- Solo fotos (JPG, PNG, WEBP) o PDF, revisando el contenido real y no solo la extensión.
- Las fotos se reducen y se guardan como WEBP: ocupan mucho menos en el almacenamiento y,
  al volver a guardarlas, se pierden los datos ocultos (EXIF), que pueden traer el GPS.
- Los PDF se guardan tal cual, con un límite de peso más bajo.
"""
import io
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_HOJAS = 6
MAX_MB_FOTO = 10
MAX_MB_PDF = 5
LADO_MAXIMO = 2000          # px del lado más largo tras reducir
MAX_PIXELES = 40_000_000    # evita "bombas" de imagen enormes que agoten la memoria
CALIDAD_WEBP = 82

EXTENSIONES_FOTO = {'jpg', 'jpeg', 'png', 'webp'}
FORMATOS_FOTO = {'JPEG', 'PNG', 'WEBP'}
ACEPTA = 'image/jpeg,image/png,image/webp,application/pdf'


def _mb(n):
    return n * 1024 * 1024


def preparar_archivo_menu(archivo):
    """Valida un archivo subido y devuelve un ContentFile listo para MenuPagina.archivo.

    Lanza ValidationError con un mensaje para el dueño si algo no cuadra.
    """
    nombre = (archivo.name or '').lower()
    extension = nombre.rsplit('.', 1)[-1] if '.' in nombre else ''

    if extension == 'pdf':
        if archivo.size > _mb(MAX_MB_PDF):
            raise ValidationError(f'«{archivo.name}» pesa más de {MAX_MB_PDF} MB. Comprime el PDF y vuelve a subirlo.')
        archivo.seek(0)
        if archivo.read(5) != b'%PDF-':
            raise ValidationError(f'«{archivo.name}» no parece un PDF válido.')
        archivo.seek(0)
        return ContentFile(archivo.read(), name=f'{uuid.uuid4().hex}.pdf')

    if extension not in EXTENSIONES_FOTO:
        raise ValidationError(f'«{archivo.name}» no es una foto (JPG, PNG o WEBP) ni un PDF.')
    if archivo.size > _mb(MAX_MB_FOTO):
        raise ValidationError(f'«{archivo.name}» pesa más de {MAX_MB_FOTO} MB.')

    try:
        archivo.seek(0)
        with Image.open(archivo) as prueba:
            formato = prueba.format
            ancho, alto = prueba.size
            prueba.verify()  # detecta archivos dañados o que no son imagen
        if formato not in FORMATOS_FOTO:
            raise ValidationError(f'«{archivo.name}» no es una foto JPG, PNG o WEBP.')
        if ancho * alto > MAX_PIXELES:
            raise ValidationError(f'«{archivo.name}» es demasiado grande en pixeles.')
        archivo.seek(0)
        with Image.open(archivo) as imagen:
            imagen = ImageOps.exif_transpose(imagen)  # respeta la orientación del celular
            con_transparencia = imagen.mode in ('RGBA', 'LA') or 'transparency' in imagen.info
            imagen = imagen.convert('RGBA' if con_transparencia else 'RGB')
            imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.LANCZOS)
            salida = io.BytesIO()
            imagen.save(salida, 'WEBP', quality=CALIDAD_WEBP, method=4)
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationError(f'«{archivo.name}» no se pudo leer como imagen.')
    return ContentFile(salida.getvalue(), name=f'{uuid.uuid4().hex}.webp')
