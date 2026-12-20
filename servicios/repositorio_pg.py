"""Repositorio real sobre PostgreSQL (modelo Barbershop V1.2).

Las operaciones de negocio usan los procedimientos almacenados existentes (sp_*) y las funciones (fn_*);
los triggers de la base registran historial, auditoría, stock y movimientos de caja. Python solo valida
lo que la interfaz necesita antes de llamar y traduce los resultados al formato de las pantallas.
Datos de presentación que el modelo no contempla viven en el esquema «app» (db/02_extensiones_app.sql).
"""
import re
import secrets
import time
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

from datos import demo
from . import conexion as bd
from . import correo as notificar
from .conexion import Jsonb
from .repositorio import ErrorNegocio, exigir_rol
from .seguridad import clave_valida, hash_clave, verificar

ECUADOR = timezone(timedelta(hours=-5))      # Ecuador no usa horario de verano
IMAGEN_SERVICIO = "catalogo/clasicos/mid_fade.png"
ANTES_DESPUES = {"perfilado": ("servicios/perfilado_antes.png", "servicios/perfilado_despues.png"),
                 "afeitado": ("servicios/perfilado.png", "servicios/afeitado.png")}
NOMBRE_METODO = {"Pago en línea": "En línea"}            # nombre corto para la interfaz
ESTADO_DEV = {"solicitada": "pendiente", "aprobada": "aprobado", "rechazada": "rechazado", "ejecutada": "ejecutado"}
DIAS_ISO = {1: "Lun", 2: "Mar", 3: "Mié", 4: "Jue", 5: "Vie", 6: "Sáb", 7: "Dom"}


def _local(v):
    """timestamptz (sesión en America/Guayaquil) → datetime local sin zona, como lo usa la interfaz."""
    return v.replace(tzinfo=None) if isinstance(v, datetime) else v


def _f(v):
    return float(v) if v is not None else None


class RepositorioPostgres:
    """Implementa el mismo contrato que usaban las pantallas, ahora contra la base real."""

    def __init__(self):
        bd.verificar()                  # falla pronto si no hay conexión
        self._pausa = {}               # barbero_id -> True: «en pausa» (estado operativo del día, no persistente)
        self._cache, self._gen = {}, 0

    # ------------------------------------------------------------------ predicciones SQL entregadas por Vera
    def generar_prediccion_vera(self, tipo, horizonte, usuario, barbero_id=None):
        """Ejecuta el procedimiento REAL de Vera y devuelve únicamente esa generación.

        No se calculan predicciones nuevas en Python. Se preserva el historial de la tabla
        y se comprueba permiso de administrador también en el repositorio.
        """
        exigir_rol(usuario, "administrador")
        if tipo not in ("ventas", "clientes", "servicios", "demanda"):
            raise ErrorNegocio("Tipo de pronóstico no compatible con el SQL de Vera.")
        if horizonte not in ("dia", "semana", "mes", "trimestre"):
            raise ErrorNegocio("Horizonte no compatible con el SQL de Vera.")
        if barbero_id is not None and (type(barbero_id) is not int or barbero_id <= 0):
            raise ErrorNegocio("Identificador de barbero inválido.")
        with self._tx(usuario) as c:
            generado = c.execute(
                "call sp_generar_prediccion(%s::text,%s::text,%s::integer,%s::integer,"
                "%s::date,%s::date,%s::date,%s::timestamptz)",
                (tipo, horizonte, usuario["id"], barbero_id, None, None, None, None)
            ).fetchone()
            instante = generado["p_generada_en"] if generado else None
            if instante is None:
                raise ErrorNegocio("El procedimiento de Vera no devolvió la fecha de generación.")
            return c.execute(
                """select fecha_objetivo, franja_hora, id_servicio, valor_estimado,
                          margen_error, metodo, datos_desde, datos_hasta, es_dato_prueba
                   from predicciones
                   where generada_en = %s and tipo = %s
                     and id_barbero is not distinct from %s
                   order by fecha_objetivo, franja_hora nulls last, id_servicio nulls last""",
                (instante, tipo, barbero_id)
            ).fetchall()

    def predicciones_bd(self):
        """Consultas de apoyo a la decisión (historial real + promedios móviles); solo lectura."""
        from .predicciones_bd import PrediccionesBD
        return PrediccionesBD(self)

    # ------------------------------------------------------------------ utilidades
    @property
    def ahora(self):
        return datetime.now(ECUADOR).replace(tzinfo=None, microsecond=0)

    def _memo(self, clave, fn, ttl=3.0):
        """Caché corto de lecturas frecuentes; cualquier escritura lo invalida."""
        k = (self._gen, clave)
        v = self._cache.get(k)
        if v and time.monotonic() - v[0] < ttl:
            return deepcopy(v[1])
        r = fn()
        if len(self._cache) > 300:
            self._cache.clear()
        self._cache[k] = (time.monotonic(), r)
        return deepcopy(r)

    def _cambio(self):
        self._gen += 1

    def _tx(self, usuario=None):
        self._cambio()
        return bd.transaccion(usuario["id"] if isinstance(usuario, dict) else usuario)

    @staticmethod
    def _validar_persona(nombre, telefono):
        nombre = (nombre or "").strip()
        if len(nombre) < 3:
            raise ErrorNegocio("El nombre debe tener al menos 3 caracteres.")
        if len(nombre) > 100:
            raise ErrorNegocio("El nombre no puede superar los 100 caracteres.")
        if any(ord(c) < 32 for c in nombre) or "<" in nombre or ">" in nombre:
            raise ErrorNegocio("El nombre contiene caracteres no permitidos.")
        if not re.fullmatch(r"[0-9]{10}", telefono or ""):
            raise ErrorNegocio("El teléfono debe tener exactamente 10 dígitos (solo números), por ejemplo 0991234567.")

    @staticmethod
    def _validar_correo(correo):
        correo = (correo or "").strip()
        if len(correo) > 120 or not re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}", correo):
            raise ErrorNegocio("Ingrese un correo válido, por ejemplo nombre@dominio.com.")
        return correo.lower()

    def _id_cliente(self, c, usuario_id):
        r = c.execute("select id_cliente from clientes where id_usuario = %s", (usuario_id,)).fetchone()
        if not r:
            raise ErrorNegocio("El usuario no tiene perfil de cliente.")
        return r["id_cliente"]

    def _id_metodo(self, c, nombre):
        nombre = {"En línea": "Pago en línea"}.get(nombre, nombre)
        r = c.execute("select id_metodo_pago from metodos_pago where lower(nombre) = lower(%s) and activo", (nombre,)).fetchone()
        if not r:
            raise ErrorNegocio(f"El método de pago «{nombre}» no existe.")
        return r["id_metodo_pago"]

    # ------------------------------------------------------------------ usuarios y autenticación
    _SQL_USUARIO = """select u.id_usuario as id, u.nombre, u.telefono, u.correo, u.rol, u.activo, u.creado_en,
                             cl.id_cliente, b.id_barbero
                      from usuarios u left join clientes cl on cl.id_usuario = u.id_usuario
                      left join barberos b on b.id_usuario = u.id_usuario where u.id_usuario = %s"""

    def usuario(self, uid):
        r = bd.uno(self._SQL_USUARIO, (uid,))
        return dict(r, creado_en=_local(r["creado_en"])) if r else None

    def autenticar(self, correo, clave):
        correo = (correo or "").strip().lower()
        if not correo or not clave:
            raise ErrorNegocio("Ingrese su correo y su contraseña.")
        if len(correo) > 120 or len(clave) > 128 or "\x00" in correo + clave:
            raise ErrorNegocio("Correo o contraseña incorrectos.")
        u = bd.uno("select id_usuario, password_hash, activo, bloqueado_hasta from usuarios where lower(correo) = %s", (correo,))
        if u and u["bloqueado_hasta"] and _local(u["bloqueado_hasta"]) > self.ahora:
            raise ErrorNegocio(f"Cuenta bloqueada por intentos fallidos hasta las {_local(u['bloqueado_hasta']):%H:%M}.")
        if not u or not u["activo"] or not verificar(clave, u["password_hash"]):
            with bd.transaccion() as c:
                c.execute("call sp_registrar_intento_fallido(%s)", (correo,))
            raise ErrorNegocio("Correo o contraseña incorrectos.")
        with bd.transaccion() as c:
            c.execute("call sp_registrar_acceso(%s)", (u["id_usuario"],))
        return self.usuario(u["id_usuario"])

    # ------------------------------------------------------------------ recuperar contraseña
    MINUTOS_CODIGO = 15
    INTENTOS_CODIGO = 5

    def solicitar_recuperacion(self, correo):
        """Envía un código de 6 dígitos al correo. Responde igual exista o no la cuenta (no revela qué correos están registrados)."""
        correo = self._validar_correo(correo)
        if not notificar.configurado():
            raise ErrorNegocio("El envío de correos aún no está configurado. Pida al administrador que restablezca su contraseña.")
        u = bd.uno("select id_usuario, nombre from usuarios where lower(correo) = %s and activo and password_hash is not null", (correo,))
        if u:
            with bd.transaccion() as c:
                reciente = c.execute("""select 1 from app.recuperacion_clave where id_usuario = %s
                                        and creado_en > now() - interval '60 seconds'""", (u["id_usuario"],)).fetchone()
                if reciente:
                    return                          # límite de 1 código por minuto, sin revelar si la cuenta existe
                c.execute("update app.recuperacion_clave set usado = true where id_usuario = %s and not usado", (u["id_usuario"],))
                codigo = f"{secrets.randbelow(1_000_000):06d}"
                c.execute("""insert into app.recuperacion_clave (id_usuario, codigo_hash, expira_en)
                             values (%s, %s, now() + make_interval(mins => %s))""", (u["id_usuario"], hash_clave(codigo), self.MINUTOS_CODIGO))
                notificar.encolar_codigo(c, u["id_usuario"], correo, u["nombre"], codigo, self.MINUTOS_CODIGO)
            notificar.enviar_en_segundo_plano()

    def restablecer_con_codigo(self, correo, codigo, nueva):
        """Cambia la contraseña si el código es el vigente. Máximo 5 intentos por código; vence a los 15 minutos."""
        correo = (correo or "").strip().lower()
        codigo = (codigo or "").strip()
        invalido = ErrorNegocio("Código incorrecto o vencido. Pida uno nuevo.")
        if not clave_valida(nueva):
            raise ErrorNegocio("La nueva contraseña debe tener al menos 8 caracteres, con letras y números.")
        r = bd.uno("""select rc.id_recuperacion, rc.id_usuario, rc.codigo_hash, rc.intentos from app.recuperacion_clave rc
                      join usuarios u on u.id_usuario = rc.id_usuario
                      where lower(u.correo) = %s and u.activo and not rc.usado and rc.expira_en > now()
                      order by rc.creado_en desc limit 1""", (correo,))
        if not r or r["intentos"] >= self.INTENTOS_CODIGO:
            raise invalido
        if not verificar(codigo, r["codigo_hash"]):
            bd.consulta("""update app.recuperacion_clave set intentos = intentos + 1,
                           usado = (intentos + 1 >= %s) where id_recuperacion = %s returning id_recuperacion""",
                        (self.INTENTOS_CODIGO, r["id_recuperacion"]))
            raise invalido
        with self._tx(r["id_usuario"]) as c:
            c.execute("""update usuarios set password_hash = %s, intentos_fallidos = 0, bloqueado_hasta = null
                         where id_usuario = %s""", (hash_clave(nueva), r["id_usuario"]))
            c.execute("update app.recuperacion_clave set usado = true where id_usuario = %s and not usado", (r["id_usuario"],))

    def registrar_cliente(self, nombre, telefono, correo, clave, consentimiento=True):
        self._validar_persona(nombre, telefono)
        correo = self._validar_correo(correo)
        if not clave_valida(clave):
            raise ErrorNegocio("La contraseña debe tener al menos 8 caracteres, con letras y números.")
        with self._tx() as c:
            r = bd.llamar(c, "sp_registrar_cliente", nombre.strip(), telefono, correo.strip().lower(), hash_clave(clave),
                          bool(consentimiento), None)
            uid = c.execute("select id_usuario from clientes where id_cliente = %s", (r["p_id_cliente"],)).fetchone()["id_usuario"]
        return self.usuario(uid)

    def actualizar_perfil(self, usuario_id, nombre, telefono):
        self._validar_persona(nombre, telefono)
        with self._tx(usuario_id) as c:
            c.execute("update usuarios set nombre = %s, telefono = %s where id_usuario = %s", (nombre.strip(), telefono, usuario_id))
        return self.usuario(usuario_id)

    def cambiar_clave(self, usuario_id, actual, nueva):
        r = bd.uno("select password_hash from usuarios where id_usuario = %s", (usuario_id,))
        if not r or not verificar(actual, r["password_hash"]):
            raise ErrorNegocio("La contraseña actual no es correcta.")
        if not clave_valida(nueva):
            raise ErrorNegocio("La nueva contraseña debe tener al menos 8 caracteres, con letras y números.")
        with self._tx(usuario_id) as c:
            c.execute("update usuarios set password_hash = %s where id_usuario = %s", (hash_clave(nueva), usuario_id))

    # ------------------------------------------------------------------ servicios
    def _servicio_vista(self, s):
        s = dict(s, precio=_f(s["precio"]), imagen=s["imagen"] or IMAGEN_SERVICIO, descripcion=s["descripcion"] or "")
        s["incluye_estilo"] = bool(s["categoria"])
        s["antes_despues"] = ANTES_DESPUES.get(s["nombre"].strip().lower())
        return s

    def servicios(self, solo_activos=False):
        def leer():
            filas = bd.consulta("""select s.id_servicio as id, s.nombre, s.duracion_min, s.precio, s.activo,
                                          d.descripcion, d.imagen, d.categoria
                                   from servicios s left join app.servicio_detalle d on d.id_servicio = s.id_servicio
                                   order by s.id_servicio""")
            return [self._servicio_vista(f) for f in filas]
        return [s for s in self._memo("servicios", leer) if s["activo"] or not solo_activos]

    def servicio(self, servicio_id):
        return next((s for s in self.servicios() if s["id"] == servicio_id), None)

    def guardar_servicio(self, datos, servicio_id, usuario):
        exigir_rol(usuario, "administrador")
        datos = dict(datos)
        with self._tx(usuario) as c:
            if datos.pop("nuevo_catalogo", False):
                datos["categoria"] = self._crear_categoria(c, datos.get("nombre", ""))
            if servicio_id is None:
                r = bd.llamar(c, "sp_registrar_servicio", datos["nombre"].strip(), int(datos["duracion_min"]), datos["precio"], None)
                servicio_id = r["p_id_servicio"]
            else:
                c.execute("update servicios set nombre = %s, duracion_min = %s where id_servicio = %s",
                          (datos["nombre"].strip(), int(datos["duracion_min"]), servicio_id))
                actual = c.execute("select precio from servicios where id_servicio = %s", (servicio_id,)).fetchone()["precio"]
                if _f(actual) != datos["precio"]:
                    c.execute("call sp_actualizar_precio_servicio(%s, %s, %s)", (servicio_id, datos["precio"], usuario["id"]))
            c.execute("""insert into app.servicio_detalle (id_servicio, descripcion, imagen, categoria) values (%s, %s, %s, %s)
                         on conflict (id_servicio) do update set descripcion = excluded.descripcion, imagen = excluded.imagen,
                         categoria = excluded.categoria""",
                      (servicio_id, datos.get("descripcion", "")[:300], datos.get("imagen"), datos.get("categoria")))
        return servicio_id

    def cambiar_estado_servicio(self, servicio_id, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("update servicios set activo = not activo where id_servicio = %s", (servicio_id,))

    def eliminar_servicio(self, servicio_id, usuario):
        """La base no borra registros (ON DELETE RESTRICT, «sin borrado físico»): se desactiva."""
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("update servicios set activo = false where id_servicio = %s", (servicio_id,))

    # ------------------------------------------------------------------ barberos y horarios laborales
    def barberos(self, solo_activos=False):
        def leer():
            filas = bd.consulta("""select b.id_barbero as id, b.id_usuario as usuario_id, u.nombre, u.telefono, coalesce(u.correo, '') as correo,
                                          b.activo, p.foto, coalesce(p.especialidad, '') as especialidad
                                   from barberos b join usuarios u on u.id_usuario = b.id_usuario
                                   left join app.perfil_usuario p on p.id_usuario = b.id_usuario order by b.id_barbero""")
            return [dict(f, foto=f["foto"] or "barberos/sin_foto.png") for f in filas]
        return [b for b in self._memo("barberos", leer) if b["activo"] or not solo_activos]

    def guardar_barbero(self, datos, barbero_id, usuario):
        exigir_rol(usuario, "administrador")
        self._validar_persona(datos["nombre"], datos["telefono"])
        with self._tx(usuario) as c:
            if barbero_id is None:
                if not clave_valida(datos.get("clave", "")):
                    raise ErrorNegocio("La contraseña inicial debe tener al menos 8 caracteres, con letras y números.")
                r = bd.llamar(c, "sp_registrar_barbero", datos["nombre"].strip(), datos["telefono"], (datos.get("correo") or "").strip().lower(),
                              hash_clave(datos["clave"]), None)
                barbero_id = r["p_id_barbero"]
            uid = c.execute("select id_usuario from barberos where id_barbero = %s", (barbero_id,)).fetchone()["id_usuario"]
            c.execute("update usuarios set nombre = %s, telefono = %s where id_usuario = %s", (datos["nombre"].strip(), datos["telefono"], uid))
            c.execute("""insert into app.perfil_usuario (id_usuario, foto, especialidad) values (%s, %s, %s)
                         on conflict (id_usuario) do update set foto = excluded.foto, especialidad = excluded.especialidad""",
                      (uid, datos.get("foto") or None, (datos.get("especialidad") or "").strip()[:60]))
            if datos.get("horario"):
                self._guardar_horario(c, barbero_id, *datos["horario"])
        return barbero_id

    @staticmethod
    def _guardar_horario(c, barbero_id, dias, inicio, fin):
        if inicio >= fin:
            raise ErrorNegocio("La hora de salida debe ser posterior a la de entrada.")
        c.execute("update horarios_laborales set activo = false where id_barbero = %s", (barbero_id,))
        for d in dias:
            c.execute("""insert into horarios_laborales (id_barbero, dia_semana, hora_inicio, hora_fin, activo) values (%s, %s, %s, %s, true)
                         on conflict (id_barbero, dia_semana, hora_inicio) do update set hora_fin = excluded.hora_fin, activo = true""",
                      (barbero_id, d, inicio, fin))

    def horario_barbero(self, barbero_id):
        """[(«Lun», «08:00 – 16:00»)…]; sin tramos registrados se usa el horario por defecto de parametros."""
        filas = self._tramos().get(barbero_id, [])
        if not filas:
            p = self._memo("horario_defecto", lambda: {r["clave"]: r["valor"] for r in bd.consulta(
                "select clave, valor from parametros where clave in ('horario_defecto_inicio', 'horario_defecto_fin')")})
            return [("Todos los días", f"{p.get('horario_defecto_inicio', '08:00')} – {p.get('horario_defecto_fin', '18:00')} (general)")]
        return [(DIAS_ISO[f["dia_semana"]], f"{f['hora_inicio']:%H:%M} – {f['hora_fin']:%H:%M}") for f in filas]

    def _tramos(self):
        """Todos los tramos laborales activos en una sola consulta: {id_barbero: [filas]} (evita una consulta por barbero)."""
        def leer():
            por = {}
            for f in bd.consulta("""select id_barbero, dia_semana, hora_inicio, hora_fin from horarios_laborales
                                    where activo order by dia_semana, hora_inicio"""):
                por.setdefault(f["id_barbero"], []).append(f)
            return por
        return self._memo("tramos", leer)

    def horario_crudo(self, barbero_id):
        filas = self._tramos().get(barbero_id, [])
        if not filas:
            return [1, 2, 3, 4, 5, 6], "08:00", "18:00"
        return sorted({f["dia_semana"] for f in filas}), f"{filas[0]['hora_inicio']:%H:%M}", f"{filas[0]['hora_fin']:%H:%M}"

    def cambiar_estado_barbero(self, barbero_id, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("update barberos set activo = not activo where id_barbero = %s", (barbero_id,))

    def eliminar_barbero(self, barbero_id, usuario):
        self.cambiar_estado_barbero(barbero_id, usuario) if any(b["id"] == barbero_id and b["activo"] for b in self.barberos()) else None

    # ------------------------------------------------------------------ catálogo de estilos (esquema app)
    def categorias(self):
        return self._memo("categorias", lambda: [(r["clave"], r["nombre"]) for r in
                                                 bd.consulta("select clave, nombre from app.categorias_catalogo order by orden, nombre")])

    def _crear_categoria(self, c, nombre):
        import re
        import unicodedata
        nombre = nombre.strip()
        if len(nombre) < 3:
            raise ErrorNegocio("El nombre del servicio debe tener al menos 3 caracteres.")
        base = unicodedata.normalize("NFKD", nombre.lower()).encode("ascii", "ignore").decode()
        clave = (re.sub(r"[^a-z0-9]+", "_", base).strip("_") or "catalogo")[:40]
        orden = c.execute("select coalesce(max(orden), 0) + 1 as o from app.categorias_catalogo").fetchone()["o"]
        c.execute("insert into app.categorias_catalogo (clave, nombre, orden) values (%s, %s, %s) on conflict (clave) do nothing",
                  (clave, nombre, orden))
        return clave

    def crear_categoria(self, nombre, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            return self._crear_categoria(c, nombre)

    def estilos(self, categoria=None):
        def leer():
            return [dict(r, precio=None) for r in bd.consulta(
                """select id_estilo as id, categoria, nombre, descripcion, imagen from app.estilos where activo order by id_estilo""")]
        return [e for e in self._memo("estilos", leer) if categoria in (None, e["categoria"])]

    def estilo(self, estilo_id):
        return next((e for e in self.estilos() if e["id"] == estilo_id), None)

    def guardar_estilo(self, datos, estilo_id, usuario):
        exigir_rol(usuario, "administrador")
        if len(datos.get("nombre", "").strip()) < 3:
            raise ErrorNegocio("El nombre del estilo debe tener al menos 3 caracteres.")
        if not datos.get("imagen"):
            raise ErrorNegocio("Suba o elija una imagen para el estilo.")
        v = (datos["categoria"], datos["nombre"].strip(), datos.get("descripcion", "").strip()[:150], datos["imagen"])
        with self._tx(usuario) as c:
            if estilo_id:
                c.execute("update app.estilos set categoria = %s, nombre = %s, descripcion = %s, imagen = %s where id_estilo = %s", v + (estilo_id,))
            else:
                c.execute("insert into app.estilos (categoria, nombre, descripcion, imagen) values (%s, %s, %s, %s)", v)

    def eliminar_estilo(self, estilo_id, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            if c.execute("""select 1 from app.cita_estilo ce join citas ci on ci.id_cita = ce.id_cita
                            where ce.id_estilo = %s and ci.estado in ('pendiente', 'confirmada') limit 1""", (estilo_id,)).fetchone():
                raise ErrorNegocio("Hay citas próximas con este estilo; quítelo después de atenderlas.")
            c.execute("update app.estilos set activo = false where id_estilo = %s", (estilo_id,))

    def precio_reserva(self, servicio_id, estilo_id=None):
        s = self.servicio(servicio_id)
        return s["precio"] if s else 0.0

    # ------------------------------------------------------------------ citas
    _SQL_CITAS = """
        select c.id_cita as id, c.inicio, c.fin, c.estado, c.origen, c.hora_llegada,
               cl.id_cliente, cl.id_usuario as cliente_usuario, uc.nombre as cliente, uc.telefono,
               c.id_barbero as barbero_id, ub.nombre as barbero, c.id_servicio as servicio_id, s.nombre as servicio, s.precio,
               ce.id_estilo as estilo, coalesce(e.nombre, '') as estilo_nombre,
               p.id_pago, p.estado as pago_estado, p.monto, p.referencia, mp.nombre as metodo,
               exists (select 1 from retenciones_horario rh where rh.id_cita = c.id_cita and rh.estado = 'activa') as retenida
        from citas c
        join clientes cl on cl.id_cliente = c.id_cliente join usuarios uc on uc.id_usuario = cl.id_usuario
        join barberos b on b.id_barbero = c.id_barbero join usuarios ub on ub.id_usuario = b.id_usuario
        join servicios s on s.id_servicio = c.id_servicio
        left join app.cita_estilo ce on ce.id_cita = c.id_cita left join app.estilos e on e.id_estilo = ce.id_estilo
        left join lateral (select pg.id_pago, pg.estado, pg.monto, pg.referencia, pg.id_metodo_pago from pagos pg
                           where pg.id_cita = c.id_cita and pg.estado in ('pendiente', 'aprobado', 'devolucion_solicitada', 'devuelto')
                           order by pg.id_pago desc limit 1) p on true
        left join metodos_pago mp on mp.id_metodo_pago = p.id_metodo_pago
        where c.estado <> 'reprogramada' {filtro}"""

    def _cita_vista(self, r, ahora):
        pagado = r["pago_estado"] in ("aprobado", "devolucion_solicitada")
        estado_pago = "pagado" if pagado else "devuelto" if r["pago_estado"] == "devuelto" else "no_pagado"
        inicio = _local(r["inicio"])
        return dict(id=r["id"], inicio=inicio, fin=_local(r["fin"]), estado=r["estado"],
                    origen="sin_cita" if r["origen"] in ("mostrador", "cola") else "reserva", origen_bd=r["origen"],
                    cliente_id=r["id_cliente"], cliente_usuario=r["cliente_usuario"], cliente=r["cliente"], telefono=r["telefono"],
                    barbero_id=r["barbero_id"], barbero=r["barbero"], servicio_id=r["servicio_id"], servicio=r["servicio"],
                    precio=_f(r["precio"]), estilo=r["estilo"], estilo_nombre=r["estilo_nombre"],
                    estado_pago=estado_pago, retenida=r["retenida"], pago_estado=r["pago_estado"], precio_cobrado=_f(r["monto"]) if r["pago_estado"] else None, id_pago=r["id_pago"],
                    metodo=NOMBRE_METODO.get(r["metodo"], r["metodo"]) if r["pago_estado"] else None,
                    transaccion=(r["referencia"] or f"PAG-{r['id_pago']:05d}") if r["id_pago"] else None,
                    modificable=r["estado"] in ("pendiente", "confirmada") and inicio - ahora >= timedelta(hours=demo.PLAZO_HORAS))

    def citas(self, cliente_id=None, barbero_usuario_id=None, fecha=None):
        """cliente_id = id de USUARIO del cliente (el de la sesión); barbero_usuario_id = id de usuario del barbero."""
        filtro, params = [], []
        if cliente_id:
            filtro.append("cl.id_usuario = %s"); params.append(cliente_id)
        if barbero_usuario_id:
            filtro.append("b.id_usuario = %s"); params.append(barbero_usuario_id)
        if fecha:
            filtro.append("(c.inicio at time zone 'America/Guayaquil')::date = %s"); params.append(fecha)
        sql = self._SQL_CITAS.format(filtro="".join(" and " + f for f in filtro))

        def leer():
            ahora = self.ahora
            return [self._cita_vista(r, ahora) for r in bd.consulta(sql, params)]
        res = self._memo(("citas", cliente_id, barbero_usuario_id, fecha), leer, 2.0)
        return sorted(res, key=lambda c: c["inicio"], reverse=not fecha)

    def cita(self, cita_id):
        r = bd.consulta(self._SQL_CITAS.format(filtro=" and c.id_cita = %s"), (cita_id,))
        return self._cita_vista(r[0], self.ahora) if r else None

    def horarios_libres(self, barbero_id, servicio_id, fecha, excluir_cita=None):
        def leer():
            filas = bd.consulta("select hora_inicio from fn_horarios_libres(%s, %s, %s)", (barbero_id, fecha, servicio_id))
            return [f"{_local(f['hora_inicio']):%H:%M}" for f in filas]
        return self._memo(("libres", barbero_id, servicio_id, fecha), leer, 3.0)

    def _inicio(self, fecha, hora):
        return datetime.combine(fecha, datetime.strptime(hora, "%H:%M").time())

    def reservar(self, cliente_id, barbero_id, servicio_id, fecha, hora, estilo=None):
        """Usa sp_reservar_cita; en fechas de alta demanda con pago obligatorio, sp_retener_horario (queda pendiente de pago)."""
        inicio = self._inicio(fecha, hora)
        with self._tx(cliente_id) as c:
            id_cliente = self._id_cliente(c, cliente_id)
            alta = c.execute("""select pago_obligatorio from fechas_alta_demanda where fecha = %s and activo
                                and %s::time >= hora_inicio and %s::time < hora_fin""", (fecha, inicio.time(), inicio.time())).fetchone()
            retenida = bool(alta and alta["pago_obligatorio"])
            if retenida:
                r = bd.llamar(c, "sp_retener_horario", id_cliente, barbero_id, servicio_id, inicio, cliente_id, None, None)
            else:
                r = bd.llamar(c, "sp_reservar_cita", id_cliente, barbero_id, servicio_id, inicio, "en_linea", cliente_id, False, None)
            cid = r["p_id_cita"]
            if estilo:
                c.execute("insert into app.cita_estilo (id_cita, id_estilo) values (%s, %s)", (cid, estilo))
            notificar.encolar(c, cid, "retenida" if retenida else "confirmacion")
        notificar.enviar_en_segundo_plano()
        return cid

    def retencion_pendiente(self, cita_id):
        """Minutos que quedan para pagar una cita con horario retenido (alta demanda); None si no aplica."""
        r = bd.uno("""select extract(epoch from (fecha_expiracion - now())) / 60 as min from retenciones_horario
                      where id_cita = %s and estado = 'activa'""", (cita_id,))
        return max(0, int(r["min"])) if r else None

    def reprogramar(self, cita_id, fecha, hora, usuario=None):
        with self._tx(usuario) as c:
            r = bd.llamar(c, "sp_reprogramar_cita", cita_id, self._inicio(fecha, hora), usuario["id"], None, None)
            c.execute("""insert into app.cita_estilo (id_cita, id_estilo) select %s, id_estilo from app.cita_estilo where id_cita = %s
                         on conflict do nothing""", (r["p_id_cita_nueva"], cita_id))
            notificar.encolar(c, r["p_id_cita_nueva"], "reprogramacion")
        notificar.enviar_en_segundo_plano()
        return r["p_id_cita_nueva"]

    def cancelar(self, cita_id, usuario=None, motivo="Cancelada por el usuario"):
        with self._tx(usuario) as c:
            c.execute("call sp_cancelar_cita(%s, %s, %s)", (cita_id, usuario["id"], motivo))
            notificar.encolar(c, cita_id, "cancelacion")
        notificar.enviar_en_segundo_plano()

    def cambiar_estado(self, cita_id, nuevo, usuario=None):
        if nuevo == "cancelada":
            return self.cancelar(cita_id, usuario)
        with self._tx(usuario) as c:
            c.execute("call sp_cambiar_estado_cita(%s, %s, %s)", (cita_id, nuevo, usuario["id"]))

    def _asegurar_caja(self, c, usuario):
        """sp_cobrar_cita exige la caja abierta de quien cobra: se abre con saldo 0 si aún no lo está."""
        if not c.execute("select 1 from cajas where id_usuario = %s and estado = 'abierta'", (usuario["id"],)).fetchone():
            tipo = "general" if usuario["rol"] == "administrador" else "individual"
            bd.llamar(c, "sp_abrir_caja", usuario["id"], tipo, 0, None)

    def registrar_cobro(self, cita_id, metodo="Efectivo", usuario=None):
        exigir_rol(usuario, "administrador", "barbero")
        with self._tx(usuario) as c:
            self._asegurar_caja(c, usuario)
            r = bd.llamar(c, "sp_cobrar_cita", cita_id, self._id_metodo(c, metodo), usuario["id"], None, None, None)
        return r

    def registrar_asistencia(self, cita_id, accion, usuario, metodo="Efectivo"):
        """Confirmar reservas propias; vino: llegada → atender → terminar; no_vino: ausente; cancelar."""
        exigir_rol(usuario, "barbero", "administrador")
        with self._tx(usuario) as c:
            cita = c.execute("""select ci.estado, b.id_usuario, ci.inicio >= now() as futura
                                from citas ci join barberos b on b.id_barbero = ci.id_barbero
                                where ci.id_cita = %s for update of ci""", (cita_id,)).fetchone()
            if not cita:
                raise ErrorNegocio("La cita no existe.")
            if usuario["rol"] == "barbero" and cita["id_usuario"] != usuario["id"]:
                raise ErrorNegocio("Solo puede registrar la asistencia de sus propias citas.")
            e = cita["estado"]
            if accion == "confirmar":
                if e != "pendiente" or not cita["futura"]:
                    raise ErrorNegocio("Solo puede confirmar citas pendientes que aún no han comenzado.")
                if c.execute("select 1 from retenciones_horario where id_cita = %s and estado = 'activa'", (cita_id,)).fetchone():
                    raise ErrorNegocio("La cita requiere completar el pago obligatorio antes de confirmarla.")
                c.execute("call sp_cambiar_estado_cita(%s, 'confirmada', %s)", (cita_id, usuario["id"]))
            elif accion == "no_vino":
                c.execute("call sp_cambiar_estado_cita(%s, 'ausente', %s)", (cita_id, usuario["id"]))
            elif accion == "cancelar":
                c.execute("call sp_cancelar_cita(%s, %s, %s)", (cita_id, usuario["id"], "Cancelada en el local"))
            elif accion == "vino" and e in ("pendiente", "confirmada", "ausente"):
                c.execute("call sp_registrar_llegada(%s, %s)", (cita_id, usuario["id"]))
            elif accion in ("vino", "atender") and e == "en_espera":
                c.execute("call sp_cambiar_estado_cita(%s, 'en_atencion', %s)", (cita_id, usuario["id"]))
            elif accion in ("vino", "terminar") and e in ("en_atencion", "en_espera"):
                self._asegurar_caja(c, usuario)
                bd.llamar(c, "sp_cobrar_cita", cita_id, self._id_metodo(c, metodo), usuario["id"], None, None, None)
            else:
                raise ErrorNegocio(f"La cita en estado «{e}» no admite esa acción.")

    # ------------------------------------------------------------------ atención sin cita
    def buscar_clientes(self, texto):
        t = (texto or "").strip().lower()
        if len(t) < 2:
            return []
        return bd.consulta("""select u.id_usuario as id, cl.id_cliente, u.nombre, u.telefono from clientes cl
                              join usuarios u on u.id_usuario = cl.id_usuario
                              where u.activo and (lower(u.nombre) like %s or u.telefono like %s) order by u.nombre limit 8""",
                           (f"%{t}%", f"%{t}%"))

    def _cliente_rapido(self, c, datos, usuario_id):
        if datos.get("cliente_id"):
            return self._id_cliente(c, datos["cliente_id"])
        self._validar_persona(datos.get("nombre", ""), datos.get("telefono", ""))
        return bd.llamar(c, "sp_registrar_cliente_rapido", datos["nombre"].strip(), datos["telefono"], usuario_id, None)["p_id_cliente"]

    def registrar_sin_cita(self, datos, usuario):
        """sp_registrar_cliente_rapido + sp_atender_sin_cita: hueco inmediato (cita en espera) o turno en la cola."""
        exigir_rol(usuario, "barbero", "administrador")
        with self._tx(usuario) as c:
            id_cliente = self._cliente_rapido(c, datos, usuario["id"])
            r = bd.llamar(c, "sp_atender_sin_cita", id_cliente, datos["servicio_id"], usuario["id"], datos.get("barbero_id"), None, None)
            if r.get("p_id_cita"):
                ini = c.execute("select inicio <= now() + interval '5 minutes' as ya from citas where id_cita = %s",
                                (r["p_id_cita"],)).fetchone()
                if ini["ya"]:
                    c.execute("call sp_cambiar_estado_cita(%s, 'en_atencion', %s)", (r["p_id_cita"], usuario["id"]))
        return dict(cita=r.get("p_id_cita"), turno=r.get("p_id_turno_cola"))

    def tomar_turno(self, datos):
        """Kiosco (opción A): el cliente elige hora libre de hoy; queda «en espera» (llegó al local)."""
        if len((datos.get("nombre") or "").strip()) < 3:
            raise ErrorNegocio("Escriba su nombre para llamarlo.")
        self._validar_persona(datos["nombre"], datos.get("telefono", ""))
        with self._tx() as c:
            id_cliente = bd.llamar(c, "sp_registrar_cliente_rapido", datos["nombre"].strip(), datos["telefono"], None, None)["p_id_cliente"]
            inicio = self._inicio(self.ahora.date(), datos["hora"])
            cid = bd.llamar(c, "sp_reservar_cita", id_cliente, datos["barbero_id"], datos["servicio_id"], inicio, "mostrador", None, False, None)["p_id_cita"]
            c.execute("call sp_registrar_llegada(%s, %s)", (cid, None))
        return cid

    def disponibilidad(self, barbero_id):
        return self._memo(("disp", barbero_id), lambda: self._disponibilidad(barbero_id), 3.0)

    def _disponibilidad(self, barbero_id):
        actual = bd.consulta(self._SQL_CITAS.format(filtro=" and c.id_barbero = %s and c.estado = 'en_atencion'"), (barbero_id,))
        if actual:
            return "ocupado", self._cita_vista(actual[0], self.ahora)
        if self._pausa.get(barbero_id):
            return "pausa", None
        r = bd.uno("""select min(inicio) as prox from citas where id_barbero = %s and estado in ('pendiente', 'confirmada', 'en_espera')
                      and inicio >= now() and (inicio at time zone 'America/Guayaquil')::date = (now() at time zone 'America/Guayaquil')::date""",
                   (barbero_id,))
        prox = _local(r["prox"]) if r and r["prox"] else None
        return "disponible", dict(proxima=prox, minutos=int((prox - self.ahora).total_seconds() // 60) if prox else None)

    def cambiar_pausa(self, barbero_id):
        self._pausa[barbero_id] = not self._pausa.get(barbero_id, False)
        self._cambio()

    # ------------------------------------------------------------------ turnos (turnos_cola)
    def turnos(self):
        return [dict(r, hora_llegada=_local(r["hora_llegada"])) for r in bd.consulta(
            """select t.id_turno_cola as id, t.estado, t.hora_llegada, t.espera_estimada_min as espera, t.id_cita,
                      uc.nombre as cliente, s.nombre as servicio, t.id_barbero as barbero_id, ub.nombre as barbero
               from turnos_cola t join clientes cl on cl.id_cliente = t.id_cliente join usuarios uc on uc.id_usuario = cl.id_usuario
               join servicios s on s.id_servicio = t.id_servicio left join barberos b on b.id_barbero = t.id_barbero
               left join usuarios ub on ub.id_usuario = b.id_usuario order by t.hora_llegada desc limit 200""")]

    def crear_turno(self, datos, usuario):
        exigir_rol(usuario, "administrador")
        return self.registrar_sin_cita(datos, usuario)

    def asignar_turno(self, turno_id, barbero_id, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            return bd.llamar(c, "sp_asignar_turno_cola", turno_id, barbero_id, usuario["id"], None)["p_id_cita"]

    def cerrar_turno(self, turno_id, estado, usuario):
        exigir_rol(usuario, "administrador")
        if estado not in ("atendido", "abandonado"):
            raise ErrorNegocio("Estado de turno no válido.")
        with self._tx(usuario) as c:
            c.execute("update turnos_cola set estado = %s where id_turno_cola = %s and estado in ('en_espera', 'en_atencion')", (estado, turno_id))

    # ------------------------------------------------------------------ horarios especiales (bloqueos_agenda)
    def bloqueos(self):
        return [dict(r, inicio=_local(r["inicio"]), fin=_local(r["fin"])) for r in bd.consulta(
            """select a.id_bloqueo_agenda as id, a.id_barbero as barbero_id, coalesce(u.nombre, 'Todo el local') as barbero, p.foto,
                      a.fecha_inicio as inicio, a.fecha_fin as fin, a.tipo, a.motivo, a.fecha_fin >= now() as vigente
               from bloqueos_agenda a left join barberos b on b.id_barbero = a.id_barbero left join usuarios u on u.id_usuario = b.id_usuario
               left join app.perfil_usuario p on p.id_usuario = b.id_usuario order by a.fecha_inicio""")]

    def crear_bloqueo(self, datos, usuario):
        exigir_rol(usuario, "administrador")
        if len((datos.get("motivo") or "").strip()) < 3:
            raise ErrorNegocio("Indique el motivo del horario especial.")
        with self._tx(usuario) as c:
            c.execute("""insert into bloqueos_agenda (id_barbero, fecha_inicio, fecha_fin, tipo, motivo) values (%s, %s, %s, %s, %s)""",
                      (datos.get("barbero_id"), datos["inicio"], datos["fin"], datos["tipo"], datos["motivo"].strip()[:200]))

    def anular_bloqueo(self, bloqueo_id, usuario):
        """bloqueos_agenda no tiene columna «activo» ni la referencia otra tabla: anular es retirar el bloqueo."""
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("delete from bloqueos_agenda where id_bloqueo_agenda = %s", (bloqueo_id,))

    # ------------------------------------------------------------------ alta demanda (fechas_alta_demanda)
    def fechas_alta(self):
        return bd.consulta("""select id_fecha_alta_demanda as id, fecha, motivo, hora_inicio, hora_fin, pago_obligatorio,
                                     tiempo_retencion_min as retencion, max_citas_por_cliente as max_citas, activo
                              from fechas_alta_demanda order by fecha""")

    def guardar_fecha_alta(self, datos, usuario):
        exigir_rol(usuario, "administrador")
        if len((datos.get("motivo") or "").strip()) < 3:
            raise ErrorNegocio("Indique el motivo.")
        with self._tx(usuario) as c:
            c.execute("""insert into fechas_alta_demanda (fecha, motivo, hora_inicio, hora_fin, pago_obligatorio, tiempo_retencion_min,
                         max_citas_por_cliente) values (%s, %s, %s, %s, %s, %s, %s)""",
                      (datos["fecha"], datos["motivo"].strip()[:100], datos["hora_inicio"], datos["hora_fin"], datos["pago_obligatorio"],
                       datos["retencion"], datos["max_citas"]))

    def alternar_fecha_alta(self, fecha_id, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("update fechas_alta_demanda set activo = not activo where id_fecha_alta_demanda = %s", (fecha_id,))

    # ------------------------------------------------------------------ pagos, caja y arqueos
    def metodos_pago(self, en_linea=False):
        return [NOMBRE_METODO.get(r["nombre"], r["nombre"]) for r in
                bd.consulta("select nombre from metodos_pago where activo and es_en_linea = %s order by id_metodo_pago", (en_linea,))]

    def monto_a_cobrar(self, cita_id):
        r = bd.uno("select fn_precio_a_cobrar(id_cliente, id_servicio) as m from citas where id_cita = %s", (cita_id,))
        return _f(r["m"]) if r else 0.0

    def pagar_en_linea(self, cita_id, metodo, usuario):
        """Pasarela simulada (aprobación inmediata) + sp_registrar_pago_en_linea: confirma la cita y entra a la caja general."""
        with self._tx(usuario) as c:
            r = c.execute("""select ci.id_cliente, ci.id_servicio from citas ci join clientes cl on cl.id_cliente = ci.id_cliente
                             where ci.id_cita = %s and cl.id_usuario = %s""", (cita_id, usuario["id"])).fetchone()
            if not r:
                raise ErrorNegocio("Seleccione una de sus citas.")
            monto = c.execute("select fn_precio_a_cobrar(%s, %s) as m", (r["id_cliente"], r["id_servicio"])).fetchone()["m"]
            ref = f"WEB-{secrets.token_hex(4).upper()}"
            bd.llamar(c, "sp_registrar_pago_en_linea", cita_id, ref, monto, None)
        return ref

    def caja(self):
        r = bd.uno("select id_caja, responsable, fecha_apertura, saldo_inicial, saldo_esperado from vw_caja_estado where tipo_caja = 'general'")
        if not r:
            return dict(estado="cerrada", apertura=0.0, abierta_a="—", esperado=0.0, responsable="—")
        return dict(estado="abierta", apertura=_f(r["saldo_inicial"]), abierta_a=f"{_local(r['fecha_apertura']):%d/%m %H:%M}",
                    esperado=_f(r["saldo_esperado"]), responsable=r["responsable"], id=r["id_caja"])

    def cerrar_caja(self, usuario):
        """Caja general: se abre con sp_abrir_caja. Su cierre no existe en la base («no disponible en esta versión»)."""
        exigir_rol(usuario, "administrador")
        if self.caja()["estado"] == "abierta":
            raise ErrorNegocio("El cierre de la caja general no está disponible en esta versión de la base (sp_cerrar_caja es para cajas individuales).")
        with self._tx(usuario) as c:
            bd.llamar(c, "sp_abrir_caja", usuario["id"], "general", 0, None)

    def mi_caja(self, usuario):
        r = bd.uno("select id_caja, fecha_apertura, saldo_inicial from cajas where id_usuario = %s and estado = 'abierta'", (usuario["id"],))
        if not r:
            return None
        metodos = bd.consulta("""select id_metodo_pago, nombre, fn_caja_esperado(%s, id_metodo_pago) as esperado
                                 from metodos_pago where activo and not es_en_linea order by id_metodo_pago""", (r["id_caja"],))
        return dict(id=r["id_caja"], apertura=_local(r["fecha_apertura"]), saldo_inicial=_f(r["saldo_inicial"]),
                    metodos=[(m["id_metodo_pago"], m["nombre"]) for m in metodos])

    def abrir_mi_caja(self, usuario, saldo):
        exigir_rol(usuario, "barbero")
        with self._tx(usuario) as c:
            bd.llamar(c, "sp_abrir_caja", usuario["id"], "individual", saldo, None)

    def cerrar_mi_caja(self, usuario, conteo):
        """Conteo a ciegas por método: [{"id_metodo_pago", "monto_contado", "justificacion"}] → sp_cerrar_caja."""
        exigir_rol(usuario, "barbero")
        caja = self.mi_caja(usuario)
        if not caja:
            raise ErrorNegocio("No tiene una caja abierta.")
        with self._tx(usuario) as c:
            r = bd.llamar(c, "sp_cerrar_caja", caja["id"], usuario["id"], Jsonb(conteo), None)
            a = c.execute("select estado, diferencia from arqueos where id_arqueo = %s", (r["p_id_arqueo"],)).fetchone()
        return dict(a, diferencia=_f(a["diferencia"]))

    def arqueos_pendientes(self):
        return [dict(r, fecha=_local(r["fecha"]), total_esperado=_f(r["total_esperado"]), total_contado=_f(r["total_contado"]),
                     diferencia=_f(r["diferencia"])) for r in bd.consulta(
            "select id_arqueo as id, fecha, cajero, total_esperado, total_contado, diferencia from vw_arqueos_pendientes")]

    def revisar_arqueo(self, arqueo_id, resultado, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("call sp_revisar_arqueo(%s, %s, %s)", (arqueo_id, usuario["id"], resultado))

    def ingresos_semana(self):
        filas = bd.consulta("""select d::date as dia, coalesce(sum(p.monto), 0) as total
                               from generate_series((now() at time zone 'America/Guayaquil')::date - 6,
                                                    (now() at time zone 'America/Guayaquil')::date, interval '1 day') d
                               left join pagos p on p.estado in ('aprobado', 'devolucion_solicitada')
                                    and (p.fecha at time zone 'America/Guayaquil')::date = d::date
                               group by d order by d""")
        hoy = self.ahora.date()
        return [("Hoy" if f["dia"] == hoy else f"{DIAS_ISO[f['dia'].isoweekday()]} {f['dia'].day}", _f(f["total"])) for f in filas]

    # ------------------------------------------------------------------ reembolsos (devoluciones)
    def reembolsos(self, cliente_id=None):
        filas = bd.consulta(
            """select d.id_devolucion as id, d.estado, d.monto, d.motivo, coalesce(d.motivo_resolucion, '') as respuesta, d.fecha_solicitud,
                      cl.id_usuario as cliente_id, uc.nombre as cliente, coalesce(s.nombre, 'Productos') as servicio, mp.nombre as metodo
               from devoluciones d join pagos p on p.id_pago = d.id_pago join metodos_pago mp on mp.id_metodo_pago = p.id_metodo_pago
               left join ventas v on v.id_venta = p.id_venta
               left join citas c on c.id_cita = coalesce(p.id_cita, v.id_cita)
               left join servicios s on s.id_servicio = c.id_servicio
               left join clientes cl on cl.id_cliente = coalesce(c.id_cliente, v.id_cliente)
               left join usuarios uc on uc.id_usuario = cl.id_usuario
               where (%s::int is null or cl.id_usuario = %s) order by d.fecha_solicitud desc""", (cliente_id, cliente_id))
        return [dict(f, valor=_f(f["monto"]), fecha=_local(f["fecha_solicitud"]).strftime("%d/%m/%Y"), estado=ESTADO_DEV[f["estado"]],
                     metodo=NOMBRE_METODO.get(f["metodo"], f["metodo"]), cliente=f["cliente"] or "—") for f in filas]

    def solicitar_reembolso(self, usuario_id, cita_id, motivo):
        if len((motivo or "").strip()) < 5:
            raise ErrorNegocio("Indique el motivo (al menos 5 caracteres).")
        with self._tx(usuario_id) as c:
            r = c.execute("""select p.id_pago from pagos p join citas ci on ci.id_cita = p.id_cita join clientes cl on cl.id_cliente = ci.id_cliente
                             where p.id_cita = %s and cl.id_usuario = %s and p.estado = 'aprobado'""", (cita_id, usuario_id)).fetchone()
            if not r:
                raise ErrorNegocio("Esa cita no tiene un pago aprobado para devolver.")
            return bd.llamar(c, "sp_solicitar_devolucion", r["id_pago"], usuario_id, motivo.strip(), None)["p_id_devolucion"]

    def resolver_reembolso(self, rid, estado, respuesta, usuario):
        exigir_rol(usuario, "administrador")
        motivo = (respuesta or "").strip() or ("Solicitud aprobada por la administración." if estado == "aprobado"
                                                 else "Solicitud no procedente según la política de devoluciones.")
        with self._tx(usuario) as c:
            c.execute("call sp_resolver_devolucion(%s, %s, %s, %s)", (rid, usuario["id"], estado == "aprobado", motivo))

    def ejecutar_reembolso(self, rid, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("call sp_ejecutar_devolucion(%s, %s)", (rid, usuario["id"]))

    # ------------------------------------------------------------------ proveedores
    def proveedores(self):
        filas = bd.consulta(
            """select p.id_proveedor as id, p.nombre as empresa, p.ruc, coalesce(p.telefono, '') as telefono, coalesce(p.correo, '') as correo,
                      coalesce(p.direccion, '') as direccion, p.activo,
                      coalesce(json_agg(json_build_object('id', pr.id_producto, 'nombre', pr.nombre, 'costo', pp.costo_compra)
                               order by pr.nombre) filter (where pr.id_producto is not null), '[]') as items,
                      (select max(m.fecha) from movimientos_inventario m where m.id_proveedor = p.id_proveedor) as ultimo
               from proveedores p left join producto_proveedor pp on pp.id_proveedor = p.id_proveedor
               left join productos pr on pr.id_producto = pp.id_producto
               group by p.id_proveedor order by p.nombre""")
        return [dict(f, estado="activo" if f["activo"] else "inactivo", productos=[i["nombre"] for i in f["items"]],
                     items=[(i["id"], i["nombre"], float(i["costo"])) for i in f["items"]],
                     ultimo=_local(f["ultimo"]).strftime("%d/%m/%Y") if f["ultimo"] else "—") for f in filas]

    def guardar_proveedor(self, datos, pid=None, usuario=None):
        exigir_rol(usuario, "administrador")
        if len((datos.get("empresa") or "").strip()) < 3:
            raise ErrorNegocio("Ingrese el nombre de la empresa.")
        v = (datos["empresa"].strip(), (datos.get("ruc") or "").strip(), (datos.get("telefono") or "").strip() or None,
             (datos.get("correo") or "").strip().lower() or None, (datos.get("direccion") or "").strip() or None, datos.get("estado") != "inactivo")
        with self._tx(usuario) as c:
            if pid is None:
                pid = c.execute("""insert into proveedores (nombre, ruc, telefono, correo, direccion, activo) values (%s, %s, %s, %s, %s, %s)
                                   returning id_proveedor""", v).fetchone()["id_proveedor"]
            else:
                c.execute("""update proveedores set nombre = %s, ruc = %s, telefono = %s, correo = %s, direccion = %s, activo = %s
                             where id_proveedor = %s""", v + (pid,))
            ids = [i for i, _ in datos.get("items", [])]
            c.execute("delete from producto_proveedor where id_proveedor = %s and not (id_producto = any(%s::int[]))", (pid, ids))
            for prod, costo in datos.get("items", []):
                c.execute("""insert into producto_proveedor (id_producto, id_proveedor, costo_compra) values (%s, %s, %s)
                             on conflict (id_producto, id_proveedor) do update set costo_compra = excluded.costo_compra""", (prod, pid, costo))
        return pid

    # ------------------------------------------------------------------ inventario
    @staticmethod
    def estado_stock(p):
        return "agotado" if p["cantidad"] <= 0 else "bajo" if p["cantidad"] <= p["minimo"] else "disponible"

    def productos(self):
        filas = bd.consulta(
            """select p.id_producto as id, p.nombre, coalesce(p.descripcion, '') as descripcion, p.precio_venta as precio, p.stock as cantidad,
                      p.stock_minimo as minimo, coalesce(d.categoria, 'cabello') as categoria,
                      pp.id_proveedor as proveedor_id, pv.nombre as proveedor, pp.costo_compra as costo,
                      (select coalesce(json_agg(x order by x.fecha desc), '[]') from (
                          select m.tipo_movimiento as tipo, m.cantidad, m.fecha, coalesce(m.motivo, '') as motivo from movimientos_inventario m
                          where m.id_producto = p.id_producto order by m.fecha desc limit 6) x) as movs
               from productos p left join app.producto_detalle d on d.id_producto = p.id_producto
               left join lateral (select id_proveedor, costo_compra from producto_proveedor where id_producto = p.id_producto
                                  order by id_proveedor limit 1) pp on true
               left join proveedores pv on pv.id_proveedor = pp.id_proveedor
               where p.activo order by p.nombre""")
        res = []
        for f in filas:
            movs = [((m["motivo"] or m["tipo"].capitalize()), (-1 if m["tipo"] == "salida" else 1) * m["cantidad"],
                     datetime.fromisoformat(m["fecha"]).astimezone(ECUADOR).strftime("%d/%m/%Y")) for m in f.pop("movs")]
            p = dict(f, precio=_f(f["precio"]), costo=_f(f["costo"]), proveedor=f["proveedor"] or "—", movimientos=movs)
            p["estado"] = self.estado_stock(p)
            res.append(p)
        return res

    def guardar_producto(self, datos, pid=None, usuario=None):
        exigir_rol(usuario, "administrador")
        if len((datos.get("nombre") or "").strip()) < 2:
            raise ErrorNegocio("Ingrese el nombre del producto.")
        with self._tx(usuario) as c:
            v = (datos["nombre"].strip(), (datos.get("descripcion") or "").strip()[:300] or None, datos["precio"], datos["minimo"])
            if pid is None:
                pid = c.execute("""insert into productos (nombre, descripcion, precio_venta, stock_minimo) values (%s, %s, %s, %s)
                                   returning id_producto""", v).fetchone()["id_producto"]
            else:
                c.execute("update productos set nombre = %s, descripcion = %s, precio_venta = %s, stock_minimo = %s where id_producto = %s", v + (pid,))
            c.execute("""insert into app.producto_detalle (id_producto, categoria) values (%s, %s)
                         on conflict (id_producto) do update set categoria = excluded.categoria""", (pid, datos.get("categoria", "cabello")))
            if datos.get("proveedor_id"):
                c.execute("""insert into producto_proveedor (id_producto, id_proveedor, costo_compra) values (%s, %s, %s)
                             on conflict (id_producto, id_proveedor) do update set costo_compra = excluded.costo_compra""",
                          (pid, datos["proveedor_id"], datos.get("costo") or 0))
            if datos.get("cantidad", 0) > 0:
                c.execute("call sp_registrar_entrada_inventario(%s, %s, %s, %s, %s, %s)",
                          (pid, datos["cantidad"], datos.get("costo") or 0, datos.get("proveedor_id"), usuario["id"], "Inventario inicial"))
        return pid

    def ajustar_stock(self, pid, delta, usuario=None, costo=None, proveedor_id=None, motivo=None):
        """Ingreso: sp_registrar_entrada_inventario (exige costo). Salida: movimiento «salida» (el trigger descuenta y valida stock)."""
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            if delta > 0:
                if costo is None or proveedor_id is None:
                    pp = c.execute("select id_proveedor, costo_compra from producto_proveedor where id_producto = %s order by id_proveedor limit 1",
                                   (pid,)).fetchone()
                    costo = costo if costo is not None else (pp["costo_compra"] if pp else 0)
                    proveedor_id = proveedor_id or (pp["id_proveedor"] if pp else None)
                c.execute("call sp_registrar_entrada_inventario(%s, %s, %s, %s, %s, %s)",
                          (pid, delta, costo, proveedor_id, usuario["id"], motivo or "Compra"))
            else:
                c.execute("""insert into movimientos_inventario (id_producto, id_usuario, tipo_movimiento, cantidad, motivo)
                             values (%s, %s, 'salida', %s, %s)""", (pid, usuario["id"], -delta, motivo or "Consumo interno"))

    # ------------------------------------------------------------------ página pública (app.contenido_sitio)
    def contenido(self):
        def leer():
            k = deepcopy(demo.CONTENIDO_SITIO)
            for r in bd.consulta("select seccion, datos from app.contenido_sitio"):
                k[r["seccion"]] = r["datos"]
            return k
        return self._memo("contenido", leer, 10.0)

    def guardar_contenido(self, seccion, datos, usuario=None):
        exigir_rol(usuario, "administrador")
        if seccion == "portada" and not datos.get("linea1", "").strip():
            raise ErrorNegocio("El título de la portada no puede quedar vacío.")
        if seccion == "beneficios" and not any(b["visible"] for b in datos):
            raise ErrorNegocio("Deje visible al menos un beneficio o oculte la sección completa.")
        with self._tx(usuario) as c:
            c.execute("""insert into app.contenido_sitio (seccion, datos, id_usuario) values (%s, %s, %s)
                         on conflict (seccion) do update set datos = excluded.datos, id_usuario = excluded.id_usuario, actualizado_en = now()""",
                      (seccion, Jsonb(datos), usuario["id"]))

    def restablecer_contenido(self, usuario=None):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("delete from app.contenido_sitio")

    def proximo_turno(self):
        servs = self.servicios(solo_activos=True)
        if not servs:
            return None
        libres = []
        for b in self.barberos(solo_activos=True):
            h = self.horarios_libres(b["id"], servs[0]["id"], self.ahora.date())
            if h:
                libres.append((h[0], b["nombre"]))
        return min(libres) if libres else None

    # ------------------------------------------------------------------ perfil: foto, preferencias, domicilios, parámetros
    def actualizar_foto(self, usuario_id, ruta, usuario):
        if not usuario or (usuario["id"] != usuario_id and usuario["rol"] != "administrador"):
            raise ErrorNegocio("No tiene permisos para cambiar esta fotografía.")
        with self._tx(usuario) as c:
            c.execute("""insert into app.perfil_usuario (id_usuario, foto) values (%s, %s)
                         on conflict (id_usuario) do update set foto = excluded.foto""", (usuario_id, ruta))

    def actualizar_especialidad(self, usuario, especialidad):
        exigir_rol(usuario, "barbero")
        with self._tx(usuario) as c:
            c.execute("""insert into app.perfil_usuario (id_usuario, especialidad) values (%s, %s)
                         on conflict (id_usuario) do update set especialidad = excluded.especialidad""", (usuario["id"], especialidad.strip()[:60]))

    def foto_usuario(self, usuario_id):
        r = bd.uno("select foto from app.perfil_usuario where id_usuario = %s", (usuario_id,))
        return r["foto"] if r and r["foto"] else None

    def preferencias(self, usuario_id):
        r = bd.uno("select datos from app.preferencias where id_usuario = %s", (usuario_id,))
        base = dict(recordatorio=True, correo=True, promociones=False, barbero=None)
        return dict(base, **(r["datos"] if r else {}))

    def guardar_preferencias(self, usuario_id, datos):
        with self._tx(usuario_id) as c:
            c.execute("""insert into app.preferencias (id_usuario, datos) values (%s, %s)
                         on conflict (id_usuario) do update set datos = excluded.datos""", (usuario_id, Jsonb(datos)))

    _DOM = """select id_domicilio as id, alias, calle_principal as principal, coalesce(calle_secundaria, '') as secundaria,
                     coalesce(numero, '') as numero, coalesce(barrio, '') as barrio, ciudad, coalesce(referencia, '') as referencia,
                     coalesce(telefono, '') as telefono, es_principal
              from app.domicilios where id_usuario = %s and activo order by id_domicilio"""

    def domicilios(self, usuario_id):
        return bd.consulta(self._DOM, (usuario_id,))

    def guardar_domicilio(self, usuario_id, datos, indice=None):
        if len((datos.get("principal") or "").strip()) < 3 or len((datos.get("ciudad") or "").strip()) < 3:
            raise ErrorNegocio("Ingrese al menos la calle principal y la ciudad.")
        actuales = self.domicilios(usuario_id)
        principal = bool(datos.get("es_principal")) or not actuales or (indice is not None and actuales[indice]["es_principal"])
        v = (datos.get("alias", "Casa"), datos["principal"].strip(), datos.get("secundaria") or None, datos.get("numero") or None,
             datos.get("barrio") or None, datos["ciudad"].strip(), datos.get("referencia") or None, datos.get("telefono") or None)
        with self._tx(usuario_id) as c:
            if principal:
                c.execute("update app.domicilios set es_principal = false where id_usuario = %s", (usuario_id,))
            if indice is None:
                c.execute("""insert into app.domicilios (id_usuario, alias, calle_principal, calle_secundaria, numero, barrio, ciudad, referencia,
                             telefono, es_principal) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""", (usuario_id,) + v + (principal,))
            else:
                c.execute("""update app.domicilios set alias = %s, calle_principal = %s, calle_secundaria = %s, numero = %s, barrio = %s,
                             ciudad = %s, referencia = %s, telefono = %s, es_principal = %s where id_domicilio = %s""",
                          v + (principal, actuales[indice]["id"]))

    def eliminar_domicilio(self, usuario_id, indice):
        d = self.domicilios(usuario_id)[indice]
        with self._tx(usuario_id) as c:
            c.execute("update app.domicilios set activo = false, es_principal = false where id_domicilio = %s", (d["id"],))
            if d["es_principal"]:
                c.execute("""update app.domicilios set es_principal = true where id_domicilio =
                             (select min(id_domicilio) from app.domicilios where id_usuario = %s and activo)""", (usuario_id,))

    def parametros(self):
        return bd.consulta("select clave, valor, descripcion from parametros order by id_parametro")

    def actualizar_parametro(self, clave, valor, usuario):
        exigir_rol(usuario, "administrador")
        with self._tx(usuario) as c:
            c.execute("call sp_actualizar_parametro(%s, %s, %s)", (clave, str(valor).strip(), usuario["id"]))

    # ------------------------------------------------------------------ indicadores de apoyo
    def resumen_clientes(self):
        r = bd.uno("select fn_cur_clasificar_clientes() as t")
        return r["t"] if r else ""
