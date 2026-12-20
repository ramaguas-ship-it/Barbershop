from django.urls import path

from . import views

app_name = "cliente"
urlpatterns = [
    path("mis-citas/", views.mis_citas, name="mis_citas"),
    path("mis-citas/<int:cita_id>/cancelar/", views.cancelar_cita, name="cancelar_cita"),
    path("reservar/", views.reservar, name="reservar"),
    path("horarios/", views.horarios, name="horarios"),
    path("servicios/", views.servicios, name="servicios"),
    path("estilos/", views.estilos, name="estilos"),
    path("barberos/", views.barberos, name="barberos"),
    path("reembolsos/", views.reembolsos, name="reembolsos"),
    path("domicilio/", views.domicilio, name="domicilio"),
    path("mis-pagos/", views.mis_pagos, name="mis_pagos"),
    path("pago-en-linea/", views.pago_en_linea, name="pago_en_linea"),
    path("reprogramar/<int:cita_id>/", views.reprogramar, name="reprogramar"),
]
