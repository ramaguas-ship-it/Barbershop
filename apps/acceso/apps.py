import os
import sys

from django.apps import AppConfig


class AccesoConfig(AppConfig):
    name = "apps.acceso"

    def ready(self):
        """Arranca el servicio de recordatorios solo cuando se atiende la web con `runserver`.

        Con gunicorn lo arranca barbershop/wsgi.py. Comandos como check, test o las pruebas no lo arrancan.
        En runserver con recarga automática solo se inicia en el proceso hijo (RUN_MAIN) para no duplicarlo.
        """
        if "runserver" in sys.argv and (os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv):
            from servicios import correo
            correo.iniciar_servicio()
