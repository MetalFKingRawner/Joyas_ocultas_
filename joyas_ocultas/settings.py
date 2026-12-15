import os
from pathlib import Path
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# override=True: lo que diga el .env manda sobre variables que ya traiga la terminal
# (p. ej. una MODO_DEMO=True que quedó en la sesión de VS Code). En el servidor de
# producción no hay .env, así que ahí siguen mandando las variables del hosting.
load_dotenv(BASE_DIR / '.env', override=True)
DEBUG = os.getenv('DEBUG', 'False') == 'True'

# Modo demo: muestra el QR y el botón "Simular escaneo" en la página pública de
# cada local, para probar sin estar físicamente allí. En producción debe quedar apagado.
MODO_DEMO = os.getenv('MODO_DEMO', 'False') == 'True'

# Al registrar una visita, el navegador manda su ubicación y se compara con el pin del local
# (no se guarda). En modo demo, si no coincide, se avisa pero se deja registrar para poder probar.
VERIFICAR_UBICACION = os.getenv('VERIFICAR_UBICACION', 'True') == 'True'

# WhatsApp que recibe las postulaciones de negocios: solo dígitos, con lada de país
# (ej. 5219511234567). Si está vacío se oculta el botón "Enviar vía WhatsApp" y las
# postulaciones solo llegan al admin.
WHATSAPP_NEGOCIOS = ''.join(c for c in os.getenv('WHATSAPP_NEGOCIOS', '') if c.isdigit())


# SECURITY WARNING: keep the secret key used in production secret!
# En producción sale de la variable SECRET_KEY de Render. La clave de respaldo
# solo se usa en desarrollo (DEBUG=True).
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'dev-only-insecure-key-no-usar-en-produccion'
    else:
        raise RuntimeError('Falta la variable de entorno SECRET_KEY')


ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME')
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    CSRF_TRUSTED_ORIGINS = [f'https://{RENDER_EXTERNAL_HOSTNAME}']


# Cloudinary guarda las imágenes subidas en producción. Si no están las tres
# credenciales (p. ej. en tu máquina), se usa el disco local en /media/.
USE_CLOUDINARY = all([
    os.getenv('CLOUDINARY_CLOUD_NAME'),
    os.getenv('CLOUDINARY_API_KEY'),
    os.getenv('CLOUDINARY_API_SECRET'),
])


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    *(['cloudinary_storage'] if USE_CLOUDINARY else []),
    'django.contrib.staticfiles',
    *(['cloudinary'] if USE_CLOUDINARY else []),
    'django_htmx',
    'core',
    'locales',
    'usuarios',
    'visitas',
    'fidelidad',
    'logros',
    'dashboard',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django_htmx.middleware.HtmxMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.MomentoMiddleware',  # plataforma camaleónica (core/momentos.py)
]

ROOT_URLCONF = 'joyas_ocultas.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'usuarios.context_processors.perfil_usuario',
                'logros.context_processors.logros_pendientes',
                'dashboard.context_processors.cuenta_de_negocio',
                'core.context_processors.momento',
            ],
        },
    },
]

WSGI_APPLICATION = 'joyas_ocultas.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.0/ref/settings/#databases

DATABASES = {
    'default': dj_database_url.config(default=os.getenv('DATABASE_URL'))
}


# Password validation
# https://docs.djangoproject.com/en/5.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.0/topics/i18n/

LANGUAGE_CODE = 'es-mx'

TIME_ZONE = 'America/Mexico_City'

USE_I18N = True

USE_TZ = True


# Default primary key field type
# https://docs.djangoproject.com/en/5.0/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.0/howto/static-files/

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
WHITENOISE_USE_FINDERS = True


# Archivos subidos (media)
MEDIA_URL = '/media/'

if USE_CLOUDINARY:
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': os.getenv('CLOUDINARY_CLOUD_NAME'),
        'API_KEY': os.getenv('CLOUDINARY_API_KEY'),
        'API_SECRET': os.getenv('CLOUDINARY_API_SECRET'),
    }
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
else:
    MEDIA_ROOT = BASE_DIR / 'media'


LOGIN_URL = 'usuarios:login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'
