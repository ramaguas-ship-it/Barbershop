"""Carga en request.usuario al usuario de la sesión (o None)."""
from servicios.repositorio import obtener_repositorio


class UsuarioSesion:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.usuario = None
        uid = request.session.get("uid")
        if uid:
            try:
                usuario = obtener_repositorio().usuario(uid)
            except Exception:           # base caída: no se cierra la sesión por un fallo pasajero
                usuario = None
            else:
                if not usuario or not usuario["activo"]:
                    request.session.flush()
                    usuario = None
            request.usuario = usuario
        return self.get_response(request)
