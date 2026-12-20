"""Menú de cada rol: áreas (pestañas) y módulos (talonario). Mismos nombres y orden que la interfaz original.
Formato: (clave_área, nombre, ícono, [(clave_módulo, nombre, ícono), ...])."""

MENUS = {
    "cliente": [
        ("explorar", "Explorar", "tienda", [("servicios", "Servicios", "tijeras"), ("estilos", "Cortes y tintes", "cara"),
                                            ("barberos", "Barberos y horarios", "usuarios")]),
        ("reservas", "Mis reservas", "agenda", [("reservar", "Reservar", "mas"), ("mis-citas", "Mis citas", "agenda")]),
        ("pagos", "Pagos", "recibo", [("mis-pagos", "Mis pagos", "recibo"), ("pago-en-linea", "Pago en línea", "tarjeta"),
                                      ("reembolsos", "Reembolsos", "deshacer")]),
        ("cuenta", "Mi cuenta", "usuario", [("perfil", "Configuración y perfil", "ajustes"), ("domicilio", "Mi domicilio", "casa")]),
    ],
    "barbero": [
        ("jornada", "Mi jornada", "linea-tiempo", [("agenda", "Mi agenda", "linea-tiempo"), ("asistencia", "Registro de asistencia", "usuario-ok"),
                                                   ("atencion-sin-cita", "Cita rápida", "rayo")]),
        ("citas", "Citas", "agenda", [("mis-citas", "Mis citas", "agenda"), ("historial", "Historial de atenciones", "historial")]),
        ("clientes", "Clientes", "usuarios", [("mis-clientes", "Clientes asignados", "usuarios")]),
        ("cuenta", "Mi cuenta", "usuario", [("perfil", "Configuración y perfil", "ajustes")]),
    ],
    "administrador": [
        ("inicio", "Inicio", "tablero", [("inicio", "Resumen del negocio", "tablero")]),
        ("agenda", "Agenda", "agenda", [("citas", "Citas generales", "agenda"), ("turnos", "Turnos", "lista-num"),
                                        ("horarios-especiales", "Horarios especiales", "reloj"), ("alta-demanda", "Alta demanda", "tendencia")]),
        ("catalogo", "Catálogo", "tijeras", [("servicios", "Servicios", "tijeras"), ("catalogo", "Cortes y tintes", "cara"),
                                             ("barberos", "Barberos", "usuarios")]),
        ("caja", "Caja", "caja", [("control-cobros", "Cobros y caja", "caja"), ("reembolsos", "Reembolsos", "deshacer")]),
        ("almacen", "Almacén", "inventario", [("inventario", "Inventario", "inventario"), ("proveedores", "Proveedores", "camion")]),
        ("sitio", "Sitio", "sitio", [("pagina-publica", "Página pública", "sitio")]),
        ("predicciones", "Predicciones", "grafico", [("predicciones", "Predicciones", "grafico")]),
        ("cuenta", "Mi cuenta", "usuario", [("perfil", "Configuración y perfil", "ajustes")]),
    ],
}
INICIO_ROL = {"cliente": "mis-citas", "barbero": "agenda", "administrador": "inicio"}
ACCION_ROL = {"cliente": ("Reservar", "reservar", "mas"), "barbero": ("Cita rápida", "atencion-sin-cita", "rayo"), "administrador": None}
SUBTITULO_ROL = {"administrador": "MOSTRADOR · ADMINISTRACIÓN", "barbero": "MOSTRADOR · BARBERO", "cliente": "MI BARBERÍA"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def url_modulo(rol, modulo):
    return f"/{rol}/{modulo}/"
