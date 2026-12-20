"""Notificaciones por correo (RNF-15): cola en la tabla notificaciones + envío por SMTP con hasta 3 intentos.

Flujo:
  1. El repositorio llama a encolar() dentro de la misma transacción de la cita (reservar, reprogramar, cancelar).
     Si falla algo al encolar, la cita NO se afecta (se usa un savepoint).
  2. Un hilo en segundo plano llama a enviar_pendientes(): envía, marca «enviada» con fecha_envio, o suma un intento
     y tras 3 fallos marca «fallida». El cliente nunca espera al servidor de correo.
  3. iniciar_servicio() (lo arranca apps/acceso/apps.py con runserver y barbershop/wsgi.py con gunicorn) repasa cada 10 minutos: crea recordatorios de las citas de las próximas
     24 h (una sola vez por cita, mínimo 1 h después de reservar) y envía lo pendiente.

Credenciales en .env: SMTP_HOST, SMTP_PORT (587 STARTTLS o 465 SSL), SMTP_USUARIO, SMTP_CLAVE, SMTP_REMITENTE (opcional).
Sin SMTP configurado la app funciona igual: las notificaciones quedan «pendiente» y se envían al configurarlo
(solo las de los últimos 2 días, para no enviar datos viejos o de prueba).
Prueba de envío:  py -3.12 -m app.servicios.correo destino@correo.com
"""
import smtplib
import ssl
import sys
import threading
import time
from email.message import EmailMessage

from . import config
from . import conexion as bd

MAX_INTENTOS = 3
NEGOCIO = "Barbershop"
_candado = threading.Lock()
_servicio = []

_ASUNTOS = {
    "confirmacion": "Cita confirmada",
    "retenida": "Horario reservado: falta el pago",
    "reprogramacion": "Cita reprogramada",
    "cancelacion": "Cita cancelada",
    "recordatorio": "Recordatorio de su cita",
}
_INTRO = {
    "confirmacion": "Su cita quedó registrada.",
    "retenida": "Su horario quedó retenido. Debe completar el pago en línea para confirmarlo; si no, se libera.",
    "reprogramacion": "Su cita fue reprogramada para la siguiente fecha.",
    "cancelacion": "Su cita fue cancelada.",
    "recordatorio": "Le recordamos su cita de las próximas 24 horas.",
}


def configurado():
    return bool(config.valor("SMTP_HOST") and config.valor("SMTP_USUARIO") and config.valor("SMTP_CLAVE"))


def _redactar(tipo, r):
    cuando = r["inicio"].strftime("%d/%m/%Y a las %H:%M")
    asunto = f"{NEGOCIO}: {_ASUNTOS[tipo]}"[:150]
    cuerpo = (f"Hola {r['cliente']},\n\n{_INTRO[tipo]}\n\n"
              f"  Servicio: {r['servicio']}\n  Barbero:  {r['barbero']}\n  Fecha:    {cuando}\n\n"
              f"Si necesita reprogramar o cancelar, ingrese a su cuenta en {NEGOCIO}.\n\nGracias por elegirnos.")
    return asunto, cuerpo


_SQL_CITA = """select u.id_usuario, u.nombre as cliente, u.correo, ub.nombre as barbero, s.nombre as servicio, ci.inicio
               from citas ci
               join clientes cl on cl.id_cliente = ci.id_cliente join usuarios u on u.id_usuario = cl.id_usuario
               join barberos b on b.id_barbero = ci.id_barbero join usuarios ub on ub.id_usuario = b.id_usuario
               join servicios s on s.id_servicio = ci.id_servicio
               where ci.id_cita = %s"""

_SQL_INSERTAR = """insert into notificaciones (id_usuario, id_cita, destinatario, asunto, mensaje)
                   values (%s, %s, %s, %s, %s)"""


def encolar(c, id_cita, tipo):
    """Crea la notificación «pendiente» con la conexión/transacción c. Nunca rompe la operación que la llama."""
    try:
        with c.transaction():                       # savepoint: si falla, la cita sigue intacta
            r = c.execute(_SQL_CITA, (id_cita,)).fetchone()
            if not r or not r["correo"]:
                return
            asunto, cuerpo = _redactar(tipo, r)
            c.execute(_SQL_INSERTAR, (r["id_usuario"], id_cita, r["correo"][:120], asunto, cuerpo))
    except Exception:
        pass


def encolar_codigo(c, id_usuario, destinatario, nombre, codigo, minutos):
    """Notificación con el código de recuperación de contraseña (sin cita asociada)."""
    asunto = f"{NEGOCIO}: código para recuperar su contraseña"[:150]
    cuerpo = (f"Hola {nombre},\n\nSu código para recuperar la contraseña es:\n\n    {codigo}\n\n"
              f"Vence en {minutos} minutos. Si usted no lo solicitó, ignore este mensaje: su contraseña no cambia.\n\n{NEGOCIO}")
    c.execute(_SQL_INSERTAR, (id_usuario, None, destinatario[:120], asunto, cuerpo))


def _mensaje(f):
    m = EmailMessage()
    m["Subject"] = f["asunto"]
    m["From"] = config.valor("SMTP_REMITENTE") or config.valor("SMTP_USUARIO")
    m["To"] = f["destinatario"]
    m.set_content(f["mensaje"])
    return m


def _conectar_smtp():
    host, puerto = config.valor("SMTP_HOST"), int(config.valor("SMTP_PORT", "587"))
    if puerto == 465:
        s = smtplib.SMTP_SSL(host, puerto, timeout=20, context=ssl.create_default_context())
    else:
        s = smtplib.SMTP(host, puerto, timeout=20)
        s.starttls(context=ssl.create_default_context())
    s.login(config.valor("SMTP_USUARIO"), config.valor("SMTP_CLAVE"))
    return s


def _fallo(id_notificacion):
    bd.consulta("""update notificaciones set intentos = intentos + 1,
                   estado = case when intentos + 1 >= %s then 'fallida' else 'pendiente' end
                   where id_notificacion = %s returning id_notificacion""", (MAX_INTENTOS, id_notificacion))


def enviar_pendientes(limite=20):
    """Envía las notificaciones pendientes. Devuelve cuántas salieron. Seguro de llamar desde varios hilos."""
    if not configurado():
        return 0
    with _candado:
        filas = bd.consulta("""select id_notificacion, destinatario, asunto, mensaje from notificaciones
                               where estado = 'pendiente' and intentos < %s and fecha_creacion > now() - interval '2 days'
                               order by fecha_creacion limit %s""", (MAX_INTENTOS, limite))
        if not filas:
            return 0
        try:
            smtp = _conectar_smtp()
        except Exception:
            for f in filas:
                _fallo(f["id_notificacion"])
            return 0
        enviadas = 0
        try:
            for f in filas:
                try:
                    smtp.send_message(_mensaje(f))
                    bd.consulta("""update notificaciones set estado = 'enviada', fecha_envio = now()
                                   where id_notificacion = %s returning id_notificacion""", (f["id_notificacion"],))
                    enviadas += 1
                except Exception:
                    _fallo(f["id_notificacion"])
        finally:
            try:
                smtp.quit()
            except Exception:
                pass
        return enviadas


def _en_hilo(funcion):
    """Ejecuta funcion y devuelve a Django la conexión que abrió este hilo."""
    try:
        funcion()
    finally:
        bd.cerrar_conexiones()


def enviar_en_segundo_plano():
    if configurado():
        threading.Thread(target=_en_hilo, args=(enviar_pendientes,), daemon=True, name="correo-envio").start()


def encolar_recordatorios():
    """Recordatorio único para citas de las próximas 24 h (pendiente/confirmada), reservadas hace más de 1 h."""
    with bd.transaccion() as c:
        ids = c.execute("""select ci.id_cita from citas ci
                           where ci.estado in ('pendiente', 'confirmada')
                             and ci.inicio between now() + interval '1 hour' and now() + interval '24 hours'
                             and ci.creado_en < now() - interval '1 hour'
                             and not exists (select 1 from notificaciones n where n.id_cita = ci.id_cita
                                             and n.asunto like %s)""", (f"%{_ASUNTOS['recordatorio']}",)).fetchall()
        for r in ids:
            encolar(c, r["id_cita"], "recordatorio")
    return len(ids)


def _ciclo():
    while True:
        try:
            encolar_recordatorios()
            enviar_pendientes()
        except Exception:
            pass
        finally:
            bd.cerrar_conexiones()
        time.sleep(600)


def iniciar_servicio():
    """Arranca (una sola vez) el hilo de recordatorios y reenvíos. Sin SMTP no hace nada."""
    if _servicio or not configurado():
        return False
    t = threading.Thread(target=_ciclo, daemon=True, name="correo-servicio")
    t.start()
    _servicio.append(t)
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Uso: py -3.12 -m app.servicios.correo destino@correo.com")
    if not configurado():
        sys.exit("Faltan SMTP_HOST, SMTP_USUARIO o SMTP_CLAVE en el archivo .env.")
    try:
        s = _conectar_smtp()
        s.send_message(_mensaje({"asunto": f"{NEGOCIO}: prueba de correo", "destinatario": sys.argv[1],
                                 "mensaje": "Si recibe este mensaje, el envío de notificaciones funciona."}))
        s.quit()
        print(f"✓ Correo de prueba enviado a {sys.argv[1]}.")
    except Exception as e:
        sys.exit(f"✗ No se pudo enviar: {e}")
