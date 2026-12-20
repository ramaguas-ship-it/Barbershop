"""Control de acceso por rol (la validación real está aquí, no solo en ocultar botones)."""
from functools import wraps

from django.shortcuts import redirect, render
from django.utils.http import urlencode


def rol_requerido(*roles):
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.usuario:
                return redirect(f"/ingresar/?{urlencode({'next': request.get_full_path()})}")
            if request.usuario["rol"] not in roles:
                return render(request, "acceso/sin_permiso.html", status=403)
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador
