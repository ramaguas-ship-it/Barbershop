"""Acceso a PostgreSQL con la conexión de Django (django.db). No se usa ningún controlador directamente.

- La conexión, su pool y la zona horaria los configura Django en settings.DATABASES (a partir de .env).
- Los procedimientos almacenados, funciones y vistas del modelo se invocan con SQL parametrizado (%s) por el cursor de
  Django: es la vía que Django indica para CALL, que el ORM no expresa.
- Cada operación corre en su propia transacción (transaction.atomic): o queda todo, o nada.
- La transacción fija app.usuario_id para que los triggers de auditoría sepan quién actúa.
- Los errores de la base (RAISE EXCEPTION, CHECK, UNIQUE, EXCLUDE…) se traducen a ErrorNegocio con un mensaje legible.
- Las filas se devuelven como diccionarios; los jsonb, como objetos de Python.
"""
import contextlib
import json
import re
from decimal import Decimal

from django.db import Error as ErrorBD
from django.db import OperationalError, connection, connections, transaction

from . import config

_TIPOS_JSON = (114, 3802)          # json, jsonb


class ErrorConexion(Exception):
    pass


class Jsonb:
    """Marca un valor de Python para enviarlo como jsonb."""
    def __init__(self, datos):
        self.datos = datos


def _preparar(params):
    if params is None:
        return None
    salida = []
    for p in params:
        if isinstance(p, Jsonb):
            p = json.dumps(p.datos, ensure_ascii=False, default=str)
        elif isinstance(p, float):
            p = Decimal(str(p))            # los importes viajan como NUMERIC (así los CALL encuentran su firma)
        salida.append(p)
    return tuple(salida)


class _Resultado:
    """Resultado de una consulta: filas como diccionarios (fetchone, fetchall, iteración)."""
    def __init__(self, cursor):
        self._cur = cursor
        desc = cursor.description
        self._cols = [d[0] for d in desc] if desc else None
        self._json = {i for i, d in enumerate(desc or []) if d[1] in _TIPOS_JSON}

    def _fila(self, fila):
        if fila is None or self._cols is None:
            return None
        if self._json:
            fila = [json.loads(v) if i in self._json and isinstance(v, str) else v for i, v in enumerate(fila)]
        return dict(zip(self._cols, fila))

    def fetchone(self):
        return self._fila(self._cur.fetchone()) if self._cols is not None else None

    def fetchall(self):
        return [self._fila(f) for f in self._cur.fetchall()] if self._cols is not None else []

    def __iter__(self):
        return iter(self.fetchall())


class _Conexion:
    """Conexión de la transacción en curso (misma forma que usa el repositorio: execute, transaction)."""
    def execute(self, sql, params=None):
        cur = connection.cursor()
        try:
            cur.execute(sql, _preparar(params))
        except Exception:
            cur.close()
            raise
        return _Resultado(cur)

    @staticmethod
    def transaction():
        """Subtransacción (punto de guardado): si falla, solo se deshace lo de dentro."""
        return transaction.atomic()


def verificar():
    """Falla pronto y con mensaje claro si no hay conexión."""
    if not config.datos_bd():
        raise ErrorConexion("No hay conexión configurada: cree el archivo .env con BARBERSHOP_DB_URL (vea .env.ejemplo).")
    try:
        connection.ensure_connection()
    except OperationalError as e:
        raise ErrorConexion(f"No se pudo conectar con la base de datos: {e}") from e


def mensaje(e: Exception) -> str:
    """Mensaje para el usuario a partir del error de PostgreSQL."""
    causa = getattr(e, "__cause__", None) or e
    diag = getattr(causa, "diag", None)
    texto = (diag.message_primary if diag and diag.message_primary else str(causa)).strip()
    restr = diag.constraint_name if diag else None
    conocidos = {
        "ex_citas_sin_cruce": "Ese horario ya está ocupado para el barbero.",
        "ux_usuarios_correo": "Ya existe una cuenta con ese correo.",
        "ck_usuarios_telefono": "El teléfono debe tener exactamente 10 dígitos.",
        "ck_usuarios_nombre": "El nombre debe tener al menos 3 caracteres.",
        "uq_proveedores_ruc": "Ya existe un proveedor con ese RUC.",
        "ck_proveedores_ruc": "El RUC debe tener 13 dígitos.",
        "ck_proveedores_telefono": "El teléfono del proveedor no es válido.",
        "ux_productos_nombre": "Ya existe un producto con ese nombre.",
        "ux_servicios_nombre": "Ya existe un servicio con ese nombre.",
        "ck_productos_stock": "No hay stock suficiente.",
        "uq_fechas_alta_demanda_fecha": "Esa fecha ya está registrada como alta demanda.",
        "ex_horarios_laborales_sin_cruce": "Los tramos del horario laboral se cruzan.",
        "ux_estilos_nombre": "Ya existe un estilo con ese nombre en el catálogo.",
    }
    if restr in conocidos:
        return conocidos[restr]
    texto = re.sub(r"^ERROR:\s*", "", texto)
    return (texto[:1].upper() + texto[1:]).rstrip(".") + "." if texto else "Error en la base de datos."


@contextlib.contextmanager
def transaccion(usuario_id=None):
    """Conexión con transacción; traduce errores de la base a ErrorNegocio."""
    from .repositorio import ErrorNegocio
    try:
        with transaction.atomic():
            c = _Conexion()
            if usuario_id:
                c.execute("select set_config('app.usuario_id', %s, true)", (str(usuario_id),))
            yield c
    except ErrorBD as e:
        raise ErrorNegocio(mensaje(e)) from e


def sin_transaccion():
    """Conexión en modo autocommit, para scripts de instalación (cada sentencia se confirma sola)."""
    return _Conexion()


def _sentencia(sql, params, todas):
    """Una sola sentencia: PostgreSQL ya la ejecuta de forma atómica, así que no se abre BEGIN/COMMIT aparte
    (con la base remota de Supabase cada viaje de red cuenta: antes eran 3 por lectura, ahora 1)."""
    from .repositorio import ErrorNegocio
    try:
        r = _Conexion().execute(sql, params)
        return r.fetchall() if todas else r.fetchone()
    except ErrorBD as e:
        raise ErrorNegocio(mensaje(e)) from e


def consulta(sql, params=None):
    return _sentencia(sql, params, True)


def uno(sql, params=None):
    return _sentencia(sql, params, False)


def llamar(conn, procedimiento, *params):
    """CALL a un procedimiento; los INOUT se pasan como None y se devuelven en un dict."""
    marcas = ", ".join(["%s"] * len(params))
    return conn.execute(f"call {procedimiento}({marcas})", params).fetchone() or {}


def cerrar_conexiones():
    """Devuelve las conexiones del hilo actual (llamar al terminar un hilo propio)."""
    connections.close_all()
