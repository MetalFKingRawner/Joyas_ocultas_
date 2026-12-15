from django.urls import path

from . import views

app_name = 'logros'

urlpatterns = [
    path('vistos/', views.marcar_vistos, name='vistos'),
]
