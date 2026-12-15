from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

app_name = 'usuarios'

urlpatterns = [
    path('registro/', views.registro, name='registro'),
    path('login/', auth_views.LoginView.as_view(template_name='usuarios/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='home'), name='logout'),
    path('pasaporte/', views.mi_pasaporte, name='pasaporte'),
    path('perfil/', views.mi_perfil, name='perfil'),
    path('perfil/editar/', views.editar_perfil, name='editar_perfil'),
    path('quiero-ir/<slug:slug>/', views.alternar_quiero_ir, name='quiero_ir'),
    path('perfil/contrasena/', views.CambiarContrasenaView.as_view(), name='cambiar_contrasena'),
]