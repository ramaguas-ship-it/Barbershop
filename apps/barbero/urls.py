from django.urls import path

from . import views

app_name = "barbero"
urlpatterns = [
    path("agenda/", views.agenda, name="agenda"),
    path("pausa/", views.pausa, name="pausa"),
    path("asistencia/", views.asistencia, name="asistencia"),
    path("asistencia/<int:cita_id>/<str:accion>/", views.registrar, name="registrar"),
    path("cobrar/<int:cita_id>/", views.cobrar, name="cobrar"),
    path("atencion-sin-cita/", views.cita_rapida, name="cita_rapida"),
    path("buscar-clientes/", views.buscar_clientes, name="buscar_clientes"),
    path("mis-citas/", views.mis_citas, name="mis_citas"),
    path("mis-clientes/", views.mis_clientes, name="mis_clientes"),
    path("historial/", views.historial, name="historial"),
]
