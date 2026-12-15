from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('para-negocios/', views.para_negocios, name='para_negocios'),
    path('nosotros/', views.nosotros, name='nosotros'),
]