from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.panel_inicio, name='inicio'),
    path('<slug:slug>/', views.dashboard_local, name='local'),
    path('<slug:slug>/resenas/', views.resenas, name='resenas'),
    path('<slug:slug>/fidelidad/', views.fidelidad, name='fidelidad'),
    path('<slug:slug>/qr/', views.qr, name='qr'),
    path('<slug:slug>/editar/', views.editar, name='editar'),
    path('<slug:slug>/menu/', views.menu, name='menu'),
    path('<slug:slug>/equipo/', views.equipo, name='equipo'),
]

