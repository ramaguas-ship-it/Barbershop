from django.urls import path

from . import views

app_name = "publico"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("servicio/<int:servicio_id>/", views.servicio, name="servicio"),
    path("reservar/", views.reservar, name="reservar"),
    path("sin-cita/", views.sin_cita, name="sin_cita"),
    path("sin-cita/datos/", views.sin_cita_datos, name="sin_cita_datos"),
]
