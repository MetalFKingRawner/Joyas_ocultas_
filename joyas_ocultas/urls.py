from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.templatetags.static import static as archivo_estatico
from django.views.generic import RedirectView

urlpatterns = [
    # Algunos navegadores y buscadores piden /favicon.ico directo, sin leer el <head>.
    path('favicon.ico', RedirectView.as_view(url=archivo_estatico('favicon/favicon.ico'), permanent=True)),
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
    path('', include('locales.urls')),
    path('cuenta/', include('usuarios.urls')),
    path('visitas/', include('visitas.urls')),
    path('fidelidad/', include('fidelidad.urls')),
    path('logros/', include('logros.urls')),
    path('panel/', include('dashboard.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)