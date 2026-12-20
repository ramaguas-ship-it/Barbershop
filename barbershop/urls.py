from django.urls import include, path

urlpatterns = [
    path("cliente/", include("apps.cliente.urls")),     # pantallas ya migradas (van antes del comodín de apps.acceso)
    path("barbero/", include("apps.barbero.urls")),
    path("administrador/", include("apps.administrador.urls")),
    path("", include("apps.publico.urls")),             # página pública (inicio, servicio, reservar)
    path("", include("apps.acceso.urls")),
]
