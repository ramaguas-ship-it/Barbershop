"""Punto de acceso a datos de la aplicación.

Las pantallas solo llaman a los métodos del repositorio; nunca escriben SQL. El repositorio real es
RepositorioPostgres (app/servicios/repositorio_pg.py), conectado a la base Barbershop V1.2 y a sus
procedimientos almacenados, funciones, vistas y triggers.
"""


class ErrorNegocio(Exception):
    """Mensaje para el usuario (validación o regla del negocio, también las que lanza la base)."""


def exigir_rol(usuario, *roles):
    """Validación de permisos en la lógica (no solo ocultando botones)."""
    if not usuario or usuario.get("rol") not in roles:
        raise ErrorNegocio("No tiene permisos para realizar esta acción.")


# Transiciones permitidas por sp_cambiar_estado_cita (cancelar, cobrar y reprogramar tienen procedimiento propio).
TRANSICIONES = {
    "pendiente": ["confirmada", "en_espera", "ausente", "cancelada"],
    "confirmada": ["en_espera", "en_atencion", "ausente", "cancelada"],
    "en_espera": ["en_atencion", "ausente", "cancelada"],
    "en_atencion": ["interrumpida"],
    "atendida": [], "ausente": [], "cancelada": [], "reprogramada": [], "interrumpida": [],
}

_REPO = []


def obtener_repositorio():
    """Repositorio único por proceso (comparte la piscina de conexiones)."""
    if not _REPO:
        from .repositorio_pg import RepositorioPostgres
        _REPO.append(RepositorioPostgres())
    return _REPO[0]
