from django.urls import path

from . import perfil, views

app_name = "acceso"
urlpatterns = [
    path("ingresar/", views.ingresar, name="ingresar"),
    path("registro/", views.registro, name="registro"),
    path("recuperar/", views.recuperar, name="recuperar"),
    path("salir/", views.salir, name="salir"),
    path("<str:rol>/perfil/", perfil.perfil, name="perfil"),
    path("<str:rol>/<slug:modulo>/", views.modulo, name="modulo"),
]
