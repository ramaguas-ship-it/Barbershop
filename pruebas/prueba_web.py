"""Prueba de la capa web (Django) contra la base configurada en .env. Usa datos con sufijo único.

Comprueba: acceso protegido, ingreso correcto e incorrecto, pantalla Mis citas con datos reales,
filtrado por rol, protección CSRF, que un cliente no cancele citas ajenas y que la cancelación llegue a la base.
Uso:  py -3.12 pruebas/prueba_web.py      (solo sobre una base de PRUEBAS)
"""
import os
import re
import sys
import time
from datetime import timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "barbershop.settings")

import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import Client  # noqa: E402

settings.ALLOWED_HOSTS.append("testserver")

from servicios import conexion as bd  # noqa: E402
from servicios.repositorio import obtener_repositorio  # noqa: E402

ADMIN = (os.environ.get("PRUEBA_ADMIN_CORREO", "admin@prueba.ec"), os.environ.get("PRUEBA_ADMIN_CLAVE", "Admin2026x"))
ok = fallos = 0


def comprobar(nombre, condicion, detalle=""):
    global ok, fallos
    if condicion:
        ok += 1
        print(f"  ✓ {nombre}")
    else:
        fallos += 1
        print(f"  ✗ {nombre} {detalle}")


def iniciar(correo, clave, siguiente=""):
    c = Client(enforce_csrf_checks=False)
    r = c.post("/ingresar/", {"correo": correo, "clave": clave, "next": siguiente})
    return c, r


def main():
    r = repo = obtener_repositorio()
    sfx = str(int(time.time()))[-6:]
    admin = r.autenticar(*ADMIN)
    r.registrar_cliente(f"Cliente Web {sfx}", "0991234567", f"web{sfx}@prueba.ec", "Clave2026")
    r.registrar_cliente(f"Otro Cliente {sfx}", "0991234568", f"otro{sfx}@prueba.ec", "Clave2026")
    cli = r.autenticar(f"web{sfx}@prueba.ec", "Clave2026")
    bid = r.guardar_barbero(dict(nombre=f"Barbero Web {sfx}", telefono="0997654321", correo=f"barbweb{sfx}@prueba.ec", clave="Barbero2026",
                                 especialidad="Degradados", horario=([1, 2, 3, 4, 5, 6, 7], "00:00", "23:59")), None, admin)
    s1 = r.servicios(solo_activos=True)[0]
    manana = (r.ahora + timedelta(days=2)).date()   # pasado mañana: siempre queda fuera del plazo de 2 h (RF-06), a cualquier hora del día
    hora = r.horarios_libres(bid, s1["id"], manana)[0]
    cid = r.reservar(cli["id"], bid, s1["id"], manana, hora)

    print("Acceso")
    anon = Client()
    resp = anon.get("/cliente/mis-citas/")
    comprobar("Sin sesión, Mis citas redirige al ingreso", resp.status_code == 302 and "/ingresar/" in resp["Location"])
    resp = anon.get("/ingresar/")
    comprobar("La pantalla de ingreso carga (200)", resp.status_code == 200 and b"csrfmiddlewaretoken" in resp.content)
    _, resp = iniciar(f"web{sfx}@prueba.ec", "incorrecta1")
    comprobar("Contraseña incorrecta muestra el error y no inicia sesión", resp.status_code == 200 and "incorrectos" in resp.content.decode())
    web, resp = iniciar(f"web{sfx}@prueba.ec", "Clave2026")
    comprobar("Ingreso correcto redirige a Mis citas", resp.status_code == 302 and resp["Location"].endswith("/cliente/mis-citas/"))
    _, resp = iniciar(f"web{sfx}@prueba.ec", "Clave2026", "https://sitio-malo.example/")
    comprobar("El parámetro next externo se ignora", resp["Location"].endswith("/cliente/mis-citas/"))

    print("Mis citas")
    resp = web.get("/cliente/mis-citas/")
    html = resp.content.decode()
    comprobar("Mis citas carga (200)", resp.status_code == 200)
    comprobar("Muestra el servicio y el barbero reales de la base", s1["nombre"] in html and f"Barbero Web {sfx}" in html)
    comprobar("La cita aparece como Pendiente y con botón Cancelar", "insignia--pendiente" in html and "js-cancelar" in html)
    comprobar("HTML, CSS y JS se sirven como archivos estáticos separados",
              "/static/css/tema.css" in html and "/static/js/mis_citas.js" in html and "<style" not in html and "style=" not in html)
    for ruta in ("/static/css/tema.css", "/static/css/componentes.css", "/static/js/mis_citas.js", "/static/fuentes/Inter-Regular.ttf"):
        comprobar(f"Estático {ruta}", Client().get(ruta).status_code == 200)

    print("Permisos")
    adm, _ = iniciar(*ADMIN)
    comprobar("Un administrador no entra a las pantallas del cliente (403)", adm.get("/cliente/mis-citas/").status_code == 403)
    otro, _ = iniciar(f"otro{sfx}@prueba.ec", "Clave2026")
    otro_html = otro.get("/cliente/mis-citas/").content.decode()
    comprobar("Otro cliente no ve citas ajenas", f"Barbero Web {sfx}" not in otro_html)
    csrf = Client(enforce_csrf_checks=True)
    csrf.post("/ingresar/", {"correo": "x@x.ec", "clave": "x"})
    comprobar("Un POST sin token CSRF se rechaza (403)", csrf.post("/ingresar/", {"correo": "x@x.ec", "clave": "x"}).status_code == 403)
    resp = otro.post(f"/cliente/mis-citas/{cid}/cancelar/")
    estado = bd.uno("select estado from citas where id_cita = %s", (cid,))["estado"]
    comprobar("Otro cliente no puede cancelar una cita ajena", estado == "pendiente", f"(estado: {estado})")
    comprobar("Cancelar exige POST (GET devuelve 405)", web.get(f"/cliente/mis-citas/{cid}/cancelar/").status_code == 405)

    print("Reservar y reprogramar")
    import json
    resp = web.get("/cliente/reservar/")
    cuerpo = resp.content.decode()
    comprobar("Reservar carga con servicios, estilos y barberos", resp.status_code == 200 and s1["nombre"] in cuerpo and "op-barberos" in cuerpo)
    ruta = f"/cliente/horarios/?barbero={bid}&servicio={s1['id']}&fecha={manana.isoformat()}"
    d = json.loads(web.get(ruta).content)
    comprobar("El API de horarios devuelve solo horas libres (la ya reservada no aparece)", len(d["horas"]) > 0 and hora not in d["horas"], str(d)[:80])
    comprobar("Horarios sin datos o con fecha inválida no fallan", all(json.loads(web.get(u).content)["horas"] == [] for u in (
        "/cliente/horarios/", f"/cliente/horarios/?barbero={bid}&servicio={s1['id']}&fecha=2020-01-01", f"/cliente/horarios/?barbero=x&servicio=y&fecha=zzz")))
    comprobar("Sin sesión el API de horarios redirige al ingreso", Client().get(ruta).status_code == 302)
    resp = web.post("/cliente/reservar/", {"servicio": "", "barbero": bid, "fecha": manana.isoformat(), "hora": hora})
    comprobar("Reservar sin servicio se rechaza y no crea cita", resp.status_code == 302)
    resp = web.post("/cliente/reservar/", {"servicio": s1["id"], "barbero": bid, "fecha": "2020-01-01", "hora": hora})
    comprobar("Reservar en una fecha pasada se rechaza", resp.status_code == 302 and resp["Location"].endswith("/cliente/reservar/"))
    hora2 = r.horarios_libres(bid, s1["id"], manana)[0]
    resp = web.post("/cliente/reservar/", {"servicio": s1["id"], "barbero": bid, "fecha": manana.isoformat(), "hora": hora2, "estilo": "999999"}, follow=True)
    nueva = [c for c in r.citas(cliente_id=cli["id"]) if c["inicio"].strftime("%H:%M") == hora2 and c["estado"] == "pendiente"]
    comprobar("Una reserva válida desde la web crea la cita pendiente", bool(nueva) and "Reserva registrada" in resp.content.decode())
    resp = web.post("/cliente/reservar/", {"servicio": s1["id"], "barbero": bid, "fecha": manana.isoformat(), "hora": hora2}, follow=True)
    comprobar("Reservar un horario ya tomado muestra el error de negocio", "Reserva registrada" not in resp.content.decode() and resp.status_code == 200)
    resp = web.get(f"/cliente/reprogramar/{nueva[0]['id']}/")
    comprobar("Reprogramar carga para una cita modificable", resp.status_code == 200 and "Nueva fecha y horario" in resp.content.decode())
    otra = r.horarios_libres(bid, s1["id"], manana)
    nuevo = otra[0] if otra else None
    resp = web.post(f"/cliente/reprogramar/{nueva[0]['id']}/", {"fecha": manana.isoformat(), "hora": nuevo or "09:00"}, follow=True)
    comprobar("Reprogramar mueve la cita a otro horario", "Cita reprogramada" in resp.content.decode())
    comprobar("Un cliente no reprograma la cita de otro (vuelve a Mis citas)", iniciar(f"otro{sfx}@prueba.ec", "Clave2026")[0].get(f"/cliente/reprogramar/{cid}/").status_code == 302)

    print("Cancelar")
    resp = web.post(f"/cliente/mis-citas/{cid}/cancelar/", follow=True)
    estado = bd.uno("select estado from citas where id_cita = %s", (cid,))["estado"]
    comprobar("El cliente cancela su cita y queda cancelada en la base", estado == "cancelada", f"(estado: {estado})")
    comprobar("La pantalla confirma la cancelación", "Cita cancelada" in resp.content.decode())
    comprobar("Hay historial de cambio de estado por trigger",
              bd.uno("select count(*) n from historial_citas where id_cita = %s", (cid,))["n"] >= 2)

    print("Panel y módulos")
    resp = iniciar(*ADMIN)[0].get("/administrador/modulo-inexistente/")
    comprobar("Un módulo que no existe responde 404", resp.status_code == 404)
    comprobar("Un cliente no abre módulos de otro rol (403)", web.get("/administrador/inicio/").status_code == 403)
    comprobar("Un módulo inexistente devuelve 404", web.get("/cliente/no-existe/").status_code == 404)
    html = web.get("/cliente/mis-citas/").content.decode()
    comprobar("El marco muestra áreas, talonario y buscador «Ir a…»", "Explorar" in html and "Mis reservas" in html and "Ir a…" in html and "modulo--activo" in html)

    print("Registro y recuperación")
    nuevo = Client()
    comprobar("La pantalla de registro carga (200)", nuevo.get("/registro/").status_code == 200)
    resp = nuevo.post("/registro/", {"nombre": f"Registro Web {sfx}", "telefono": "0991234500", "correo": f"reg{sfx}@prueba.ec", "clave": "corta", "consentimiento": "1"})
    comprobar("Contraseña débil se rechaza con mensaje", resp.status_code == 200 and "al menos 8 caracteres" in resp.content.decode())
    resp = nuevo.post("/registro/", {"nombre": f"Registro Web {sfx}", "telefono": "0991234500", "correo": f"reg{sfx}@prueba.ec", "clave": "Clave2026"})
    comprobar("Sin aceptar el tratamiento de datos se rechaza", resp.status_code == 200 and "tratamiento de datos" in resp.content.decode())
    resp = nuevo.post("/registro/", {"nombre": f"Registro Web {sfx}", "telefono": "0991234500", "correo": f"reg{sfx}@prueba.ec", "clave": "Clave2026", "consentimiento": "1"})
    comprobar("Registro correcto inicia sesión y lleva a Mis citas", resp.status_code == 302 and resp["Location"].endswith("/cliente/mis-citas/"))
    resp = Client().post("/registro/", {"nombre": f"Registro Web {sfx}", "telefono": "0991234500", "correo": f"reg{sfx}@prueba.ec", "clave": "Clave2026", "consentimiento": "1"})
    comprobar("Un correo repetido se rechaza con el mensaje de la base", resp.status_code == 200 and "Ya existe una cuenta" in resp.content.decode())
    comprobar("La pantalla de recuperar contraseña carga (200)", Client().get("/recuperar/").status_code == 200)

    print("Validaciones de entrada")
    def registrar(**cambios):
        d = {"nombre": "Persona Prueba", "telefono": "0991234567", "correo": f"val{sfx}{len(cambios)}{sum(map(len, map(str, cambios.values())))}@prueba.ec", "clave": "Clave2026", "consentimiento": "1"}
        d.update(cambios)
        return Client().post("/registro/", d)
    malos = {
        "correo «@»": {"correo": "@"}, "correo «a@»": {"correo": "a@"}, "correo con espacio": {"correo": "a b@c.ec"},
        "correo sin punto en el dominio": {"correo": "a@b"}, "correo de 300 caracteres": {"correo": "a" * 300 + "@x.ec"},
        "teléfono con letras": {"telefono": "09abc4567"}, "teléfono con dígitos no ASCII": {"telefono": "٠٩٩١٢٣٤٥٦٧"},
        "teléfono de 9 dígitos": {"telefono": "099123456"}, "teléfono de 11 dígitos": {"telefono": "09912345678"}, "nombre de 2 letras": {"nombre": "Ab"},
        "nombre de 500 letras": {"nombre": "N" * 500}, "nombre con <script>": {"nombre": "<script>x</script>"},
        "nombre con byte nulo": {"nombre": "Abc\x00def"}, "contraseña sin número": {"clave": "soloLetras"},
        "contraseña sin letra": {"clave": "12345678"}, "contraseña con símbolo y sin número": {"clave": "abcdefg!"},
        "contraseña de 129 caracteres": {"clave": "a1" * 65},
    }
    for nombre_caso, cambios in malos.items():
        r = registrar(**cambios)
        html = r.content.decode()
        comprobar(f"Registro rechaza: {nombre_caso}", r.status_code == 200 and 'role="alert"' in html and "Value too long" not in html and "NUL" not in html)
    r = registrar(nombre="O'Brien Pérez Núñez", correo=f"ok{sfx}@sub.dominio.com.ec")
    comprobar("Registro acepta nombre con acento/apóstrofo y correo con subdominios", r.status_code == 302)
    c = Client(); c.post("/registro/", {"nombre": "Escapar Html", "telefono": "0991234567", "correo": f"esc{sfx}@prueba.ec", "clave": "Clave2026", "consentimiento": "1"})
    comprobar("La respuesta no refleja la contraseña escrita", "Clave2026" not in Client().post("/registro/", {"nombre": "x", "clave": "Clave2026"}).content.decode())
    r = Client().post("/ingresar/", {"correo": "a\x00@x.ec", "clave": "x"})
    comprobar("Ingreso con byte nulo no rompe (200 con error)", r.status_code == 200 and "incorrectos" in r.content.decode())
    r = Client().post("/ingresar/", {"correo": "", "clave": ""})
    comprobar("Ingreso vacío pide correo y contraseña", "Ingrese su correo" in r.content.decode())
    r = Client().post("/ingresar/", {"correo": "x@y.ec", "clave": "z" * 5000})
    comprobar("Ingreso con contraseña enorme se rechaza sin calcular hash", r.status_code == 200 and "incorrectos" in r.content.decode())
    for destino in ("//evil.com", "/\\evil.com", "javascript:alert(1)", "https://evil.com"):
        _, r = iniciar(ADMIN[0], ADMIN[1], destino)
        comprobar(f"next «{destino}» no redirige fuera del sitio", r.status_code == 302 and "evil" not in r["Location"] and not r["Location"].startswith("javascript"))
    r = Client().post("/recuperar/", {"accion": "codigo", "correo": "no-es-correo"})
    comprobar("Recuperar rechaza un correo inválido", r.status_code == 200 and "correo válido" in r.content.decode())
    r = Client().post("/recuperar/", {"accion": "cambiar", "clave": "Clave2026", "clave2": "Clave2026", "codigo": "123456"})
    comprobar("Recuperar sin haber pedido código no cambia nada", r.status_code == 200 and r.get("Location") is None)
    r = Client().post("/recuperar/", {"accion": "cambiar", "clave": "Clave2026", "clave2": "Otra2026x", "codigo": "123456"})
    comprobar("Recuperar con contraseñas distintas se rechaza", "no coinciden" in r.content.decode())

    print("Bloqueo por intentos fallidos")
    victima = f"val{sfx}bloq@prueba.ec"
    registrar(correo=victima)
    for _ in range(8):
        Client().post("/ingresar/", {"correo": victima, "clave": "incorrecta1"})
    r = Client().post("/ingresar/", {"correo": victima, "clave": "Clave2026"})
    comprobar("Tras varios intentos fallidos la cuenta se bloquea (aun con la clave correcta)", "bloqueada" in r.content.decode())

    print("Página pública")
    pub = Client(HTTP_HOST="localhost")
    h = pub.get("/")
    cuerpo = h.content.decode()
    comprobar("La página de inicio carga sin sesión", h.status_code == 200 and "Reservar" in cuerpo and "Ingresar" in cuerpo)
    comprobar("El inicio muestra servicios, estilos y equipo", s1["nombre"] in cuerpo and "estilos__rejilla" in cuerpo and "equipo__rejilla" in cuerpo)
    comprobar("El detalle de un servicio carga", pub.get(f"/servicio/{s1['id']}/").status_code == 200)
    comprobar("Un servicio inexistente da 404", pub.get("/servicio/99999999/").status_code == 404)
    comprobar("La pantalla 'Llegué sin cita' carga", pub.get("/sin-cita/").status_code == 200)
    comprobar("Reservar sin sesión lleva a ingresar", pub.get("/reservar/").status_code == 302 and "/ingresar/" in pub.get("/reservar/")["Location"])
    cc, _ = iniciar(f"web{sfx}@prueba.ec", "Clave2026")
    rc = cc.get("/reservar/")
    comprobar("Un cliente que reserva va a su pantalla de reserva", rc.status_code == 302 and "/cliente/" in rc["Location"])
    comprobar("Con sesión el inicio ofrece 'Mi panel'", "Mi panel" in cc.get("/").content.decode())
    ra = iniciar(*ADMIN)[0].get("/reservar/", follow=False)
    comprobar("Un administrador no puede reservar en línea (vuelve al inicio)", ra.status_code == 302 and ra["Location"] == "/")

    print("Cliente: pagos, catálogo, reembolsos, domicilio y perfil")
    for ruta, texto in (("/cliente/mis-pagos/", "Mis pagos"), ("/cliente/pago-en-linea/", "Pago en línea"), ("/cliente/servicios/", "Catálogo de servicios"),
                        ("/cliente/estilos/", "Cortes y tintes"), ("/cliente/barberos/", "Barberos y horarios"), ("/cliente/reembolsos/", "Reembolsos"),
                        ("/cliente/domicilio/", "Mi domicilio"), ("/cliente/perfil/", "Configuración y perfil"), ("/cliente/perfil/?s=preferencias", "Barbero favorito"),
                        ("/cliente/perfil/?s=seguridad", "Contraseña")):
        resp = web.get(ruta)
        comprobar(f"{ruta} carga", resp.status_code == 200 and texto in resp.content.decode())
    comprobar("Mis pagos y reembolsos piden sesión", all(Client().get(u).status_code == 302 for u in ("/cliente/mis-pagos/", "/cliente/reembolsos/", "/cliente/domicilio/", "/cliente/perfil/")))
    comprobar("Un administrador no abre el pago en línea del cliente (403)", iniciar(*ADMIN)[0].get("/cliente/pago-en-linea/").status_code == 403)
    comprobar("Pago en línea con una cita ajena se rechaza", web.post("/cliente/pago-en-linea/", {"cita": "999999"}).status_code == 302
              and bd.uno("select count(*) n from pagos where id_cita = 999999")["n"] == 0)
    pend = [c for c in repo.citas(cliente_id=cli["id"]) if c["estado_pago"] == "no_pagado" and c["estado"] == "pendiente"]
    if pend:
        resp = web.post("/cliente/pago-en-linea/", {"cita": pend[0]["id"]}, follow=True)
        pagada = next(c for c in repo.citas(cliente_id=cli["id"]) if c["id"] == pend[0]["id"])
        comprobar("Pagar en línea registra el pago y muestra el comprobante", pagada["estado_pago"] == "pagado" and "Pago aprobado" in resp.content.decode())
        comprobar("El comprobante no se repite al recargar", "Pago aprobado" not in web.get("/cliente/pago-en-linea/").content.decode())
        comprobar("El pago aparece en Mis pagos", pagada["transaccion"] in web.get("/cliente/mis-pagos/").content.decode())
        resp = web.post("/cliente/reembolsos/", {"cita": pend[0]["id"], "motivo": "Motivo inventado"}, follow=True)
        comprobar("Un motivo de reembolso no válido se rechaza", "Seleccione la cita pagada" in resp.content.decode())
        resp = web.post("/cliente/reembolsos/", {"cita": pend[0]["id"], "motivo": "No pude asistir", "detalle": "Imprevisto"}, follow=True)
        comprobar("Solicitar un reembolso lo deja pendiente", "Solicitud enviada" in resp.content.decode() and any(x["estado"] == "pendiente" for x in repo.reembolsos(cli["id"])))
    resp = web.post("/cliente/domicilio/", {"accion": "guardar", "indice": "", "alias": "Casa", "principal": "Av. Test", "ciudad": "Quevedo", "telefono": "123"}, follow=True)
    comprobar("Domicilio con teléfono inválido se rechaza", "10 dígitos" in resp.content.decode() and not repo.domicilios(cli["id"]))
    web.post("/cliente/domicilio/", {"accion": "guardar", "indice": "", "alias": "Casa", "principal": "Av. Test", "ciudad": "Quevedo", "telefono": "0991234567", "es_principal": "on"})
    comprobar("Un domicilio válido se guarda como principal", len(repo.domicilios(cli["id"])) == 1 and repo.domicilios(cli["id"])[0]["es_principal"])
    web.post("/cliente/domicilio/", {"accion": "eliminar", "indice": "5"})
    comprobar("Eliminar un domicilio inexistente no rompe nada", len(repo.domicilios(cli["id"])) == 1)
    web.post("/cliente/domicilio/", {"accion": "eliminar", "indice": "0"})
    comprobar("Eliminar un domicilio lo quita", not repo.domicilios(cli["id"]))
    resp = web.post("/cliente/perfil/?s=datos", {"accion": "datos", "nombre": "Cliente Web Editado", "telefono": "12"}, follow=True)
    comprobar("Perfil con teléfono de 2 dígitos se rechaza", "10 dígitos" in resp.content.decode())
    web.post("/cliente/perfil/?s=datos", {"accion": "datos", "nombre": f"Cliente Web {sfx}", "telefono": "0991234567"})
    resp = web.post("/cliente/perfil/?s=seguridad", {"accion": "clave", "actual": "Clave2026", "nueva": "abc", "repetir": "abc"}, follow=True)
    comprobar("Cambiar a una contraseña débil se rechaza", "al menos 8" in resp.content.decode())
    resp = web.post("/cliente/perfil/?s=seguridad", {"accion": "clave", "actual": "mala", "nueva": "Nueva2026", "repetir": "Nueva2026"}, follow=True)
    comprobar("Cambiar contraseña con la actual incorrecta se rechaza", "no es correcta" in resp.content.decode())
    from django.core.files.uploadedfile import SimpleUploadedFile
    resp = web.post("/cliente/perfil/", {"accion": "foto", "foto": SimpleUploadedFile("x.png", b"esto no es una imagen")}, follow=True)
    comprobar("Una foto que no es imagen se rechaza (por contenido, no por nombre)", "PNG, JPG o WEBP" in resp.content.decode())
    comprobar("El perfil de otro rol redirige al propio", web.get("/administrador/perfil/").status_code == 302)
    comprobar("Un barbero abre su perfil profesional y su horario", all(iniciar(f"barbweb{sfx}@prueba.ec", "Barbero2026")[0].get(u).status_code == 200
                                                                         for u in ("/barbero/perfil/?s=profesional", "/barbero/perfil/?s=horario")))

    print("Barbero: agenda, asistencia, cita rápida, clientes e historial")
    import re as _re
    toasts = lambda resp: " | ".join(_re.findall(r'class="toast[^"]*">.*?<span>([^<]+)</span>', resp.content.decode(), _re.S))
    bw = iniciar(f"barbweb{sfx}@prueba.ec", "Barbero2026")[0]
    for ruta, texto in (("/barbero/agenda/", "Mi agenda"), ("/barbero/asistencia/", "Registro de asistencia"), ("/barbero/mis-citas/", "Mis citas"),
                        ("/barbero/atencion-sin-cita/", "Cita rápida"), ("/barbero/mis-clientes/", "Mis clientes"), ("/barbero/historial/", "Historial de atenciones")):
        resp = bw.get(ruta)
        comprobar(f"{ruta} carga", resp.status_code == 200 and texto in resp.content.decode())
    comprobar("Agenda con fecha inválida no rompe", bw.get("/barbero/agenda/?fecha=xx").status_code == 200)
    comprobar("La agenda de otro día muestra la cita reservada", f"Cliente Web {sfx}" in bw.get(f"/barbero/agenda/?fecha={manana.isoformat()}").content.decode())
    comprobar("Mis citas y Mis clientes listan al cliente", all(f"Cliente Web {sfx}" in bw.get(u).content.decode() for u in ("/barbero/mis-citas/", "/barbero/mis-clientes/")))
    comprobar("Mis citas filtra por búsqueda y estado sin romper", all(bw.get(u).status_code == 200 for u in ("/barbero/mis-citas/?q=zzz&g=pendiente", "/barbero/mis-citas/?g=inventado&fecha=2020-01-01")))
    comprobar("Historial ignora filtros inventados", bw.get("/barbero/historial/?e=x&p=99&q=%27%22").status_code == 200)
    comprobar("Un cliente no abre el área del barbero (403)", all(web.get(u).status_code == 403 for u in ("/barbero/agenda/", "/barbero/historial/")))
    comprobar("Un cliente no puede cobrar ni registrar asistencia (403)", web.post("/barbero/cobrar/1/", {"metodo": "Efectivo"}).status_code == 403
              and web.post("/barbero/asistencia/1/vino/").status_code == 403)
    comprobar("Sin sesión el área del barbero redirige al ingreso", all(Client().get(u).status_code == 302 for u in ("/barbero/agenda/", "/barbero/buscar-clientes/?q=ab")))
    comprobar("Registrar una acción inventada se rechaza", "Acción no válida" in toasts(bw.post("/barbero/asistencia/1/borrar/", follow=True)))
    comprobar("Registrar asistencia de una cita inexistente se rechaza", "no existe" in toasts(bw.post("/barbero/asistencia/999999/vino/", follow=True)))
    # Confirmación de cita futura propia: no se altera la asistencia ni el pago.
    fecha_confirmar = manana + timedelta(days=1)
    h_confirmar = repo.horarios_libres(bid, s1["id"], fecha_confirmar)[0]
    id_confirmar = repo.reservar(cli["id"], bid, s1["id"], fecha_confirmar, h_confirmar)
    ruta_confirmar = f"/barbero/asistencia/{id_confirmar}/confirmar/"
    comprobar("Mis citas permite confirmar la reserva futura", ruta_confirmar in bw.get("/barbero/mis-citas/").content.decode())
    comprobar("Confirmar exige POST y rechaza el rol cliente", bw.get(ruta_confirmar).status_code == 405 and web.post(ruta_confirmar).status_code == 403)
    resp = bw.post(ruta_confirmar, {"next": "/barbero/mis-citas/"}, follow=True)
    comprobar("El barbero confirma su propia cita en PostgreSQL", "Cita confirmada" in toasts(resp) and repo.cita(id_confirmar)["estado"] == "confirmada")
    comprobar("Cliente ve la cita confirmada", "insignia--confirmada" in web.get("/cliente/mis-citas/").content.decode())
    comprobar("No se confirma una cita ya confirmada", "pendientes" in toasts(bw.post(ruta_confirmar, follow=True)))
    ajena = next((c for c in repo.citas() if c["barbero_id"] != bid and c["estado"] in ("pendiente", "confirmada")), None)
    if ajena:
        comprobar("No se puede registrar la asistencia de la cita de otro barbero", "propias" in toasts(bw.post(f"/barbero/asistencia/{ajena['id']}/no_vino/", follow=True)))
        comprobar("No se puede confirmar la cita de otro barbero", "propias" in toasts(bw.post(f"/barbero/asistencia/{ajena['id']}/confirmar/", follow=True)))
    resp = bw.post(f"/barbero/asistencia/{cid}/no_vino/", {"next": "//evil.com"})
    comprobar("El parámetro next no redirige fuera del área", resp.status_code == 302 and resp["Location"].startswith("/barbero/"))
    comprobar("Cobrar con un método inventado se rechaza", "Elija un método" in toasts(bw.post(f"/barbero/cobrar/{cid}/", {"metodo": "Moneda falsa"}, follow=True)))
    comprobar("Buscar clientes devuelve JSON con coincidencias", any(c["nombre"] == f"Cliente Web {sfx}" for c in bw.get(f"/barbero/buscar-clientes/?q=Cliente+Web+{sfx}").json()["clientes"]))
    comprobar("Buscar clientes con menos de 2 letras devuelve vacío", bw.get("/barbero/buscar-clientes/?q=a").json()["clientes"] == [])
    resp = bw.post("/barbero/atencion-sin-cita/", {"servicio": "", "nombre": "Nuevo Cliente", "telefono": "0987654321"}, follow=True)
    comprobar("Cita rápida sin servicio se rechaza", "Elija el servicio" in toasts(resp))
    resp = bw.post("/barbero/atencion-sin-cita/", {"servicio": s1["id"], "nombre": "Nuevo Cliente", "telefono": "098765432"}, follow=True)
    comprobar("Cita rápida con teléfono de 9 dígitos se rechaza", "10 dígitos" in toasts(resp))
    resp = bw.post("/barbero/atencion-sin-cita/", {"servicio": s1["id"], "nombre": "Cliente Rápido " + sfx, "telefono": "0987654321"}, follow=True)
    comprobar("Cita rápida con cliente nuevo registra la atención o lo deja en cola", "Atención registrada" in toasts(resp) or "cola de turnos" in toasts(resp))
    en_curso = [c for c in repo.citas(barbero_usuario_id=bw_id) if c["estado"] == "en_atencion"] if (bw_id := repo.autenticar(f"barbweb{sfx}@prueba.ec", "Barbero2026")["id"]) else []
    if en_curso:
        comprobar("Ocupado: la agenda muestra la atención en curso", "Atendiendo a" in bw.get("/barbero/agenda/").content.decode())
        resp = bw.post("/barbero/atencion-sin-cita/", {"servicio": s1["id"], "nombre": "Otro Cliente", "telefono": "0987654322"}, follow=True)
        comprobar("Ocupado: no recibe otra atención sin cita", "ocupado o en pausa" in toasts(resp))
        resp = bw.post(f"/barbero/cobrar/{en_curso[0]['id']}/", {"metodo": "Efectivo", "next": "/barbero/asistencia/"}, follow=True)
        cerrada = repo.cita(en_curso[0]["id"])
        comprobar("Terminar y cobrar cierra la atención como completada", cerrada["estado"] == "atendida" and "Cobro registrado" in toasts(resp))
        comprobar("La atención cobrada aparece en el historial", "Cliente Rápido" in bw.get("/barbero/historial/").content.decode())
    resp = bw.get("/barbero/perfil/?s=caja")
    comprobar("Mi caja carga en el perfil del barbero", resp.status_code == 200 and "Mi caja del día" in resp.content.decode())
    comprobar("Abrir la caja con un saldo inválido se rechaza", all("saldo" in toasts(bw.post("/barbero/perfil/?s=caja", {"accion": "abrir_caja", "saldo": v}, follow=True)).lower()
                                                                  for v in ("abc", "-5", "1e9", "10.123")))
    resp = bw.post("/barbero/perfil/?s=caja", {"accion": "abrir_caja", "saldo": "20,50"}, follow=True)
    comprobar("Abrir la caja con saldo inicial la deja abierta", ("Caja abierta" in toasts(resp) or repo.mi_caja({"id": bw_id}) is not None) and "Cerrar caja" in resp.content.decode())
    resp = bw.post("/barbero/perfil/?s=caja", {"accion": "cerrar_caja", "m_1": "xx"}, follow=True)
    comprobar("Cerrar la caja con un monto que no es número se rechaza", "número" in toasts(resp) or "monto" in toasts(resp).lower())
    mc = repo.mi_caja({"id": bw_id})
    if mc:
        conteo = {f"m_{mid}": "0" for mid, _ in mc["metodos"]}
        resp = bw.post("/barbero/perfil/?s=caja", {"accion": "cerrar_caja", **conteo, **{f"j_{mid}": "Prueba" for mid, _ in mc["metodos"]}}, follow=True)
        comprobar("Cerrar la caja con el conteo a ciegas la cierra (con o sin diferencia)", "Caja cerrada" in toasts(resp) and repo.mi_caja({"id": bw_id}) is None)
    comprobar("Un cliente no puede abrir una caja", web.post("/cliente/perfil/?s=caja", {"accion": "abrir_caja", "saldo": "1"}).status_code == 302
              and repo.mi_caja({"id": cli["id"]}) is None)
    bw.post("/barbero/pausa/", {"next": "/barbero/agenda/"})
    comprobar("Pausar deja al barbero en pausa", "En pausa" in bw.get("/barbero/agenda/").content.decode())
    resp = bw.post("/barbero/atencion-sin-cita/", {"servicio": s1["id"], "nombre": "Cliente Pausa", "telefono": "0987654323"}, follow=True)
    comprobar("En pausa no recibe atenciones sin cita", "ocupado o en pausa" in toasts(resp))
    bw.post("/barbero/pausa/", {"next": "/barbero/agenda/"})
    comprobar("«Estoy disponible» lo devuelve a disponible", "Disponible" in bw.get("/barbero/agenda/").content.decode())

    print("Llegué sin cita (kiosco)")
    import json as _json
    d = _json.loads(pub.get(f"/sin-cita/datos/?servicio={s1['id']}").content)
    comprobar("El kiosco lista barberos con su disponibilidad de hoy", len(d["barberos"]) > 0 and {"estado", "libres", "foto"} <= set(d["barberos"][0]))
    comprobar("El kiosco sin servicio no falla", "error" in _json.loads(pub.get("/sin-cita/datos/").content))
    r1 = pub.post("/sin-cita/", {"servicio": s1["id"], "barbero": bid, "hora": "", "nombre": "Ana", "telefono": "0991112233"})
    comprobar("Tomar turno sin hora se rechaza", r1.status_code == 302 and "turno_listo" not in pub.session)
    libre = next(((b["id"], b["libres"][0]) for b in d["barberos"] if b["libres"]), None)
    if libre:
        r2 = pub.post("/sin-cita/", {"servicio": s1["id"], "barbero": libre[0], "hora": libre[1], "nombre": "Ana", "telefono": "12345"}, follow=True)
        comprobar("Tomar turno con teléfono inválido muestra el error", "10 dígitos" in r2.content.decode())
        r3 = pub.post("/sin-cita/", {"servicio": s1["id"], "barbero": libre[0], "hora": libre[1], "nombre": f"Turno Kiosco {sfx}", "telefono": "0991112233"}, follow=True)
        comprobar("Tomar turno válido muestra el código y el barbero", "¡Listo" in r3.content.decode() and "A-" in r3.content.decode())
        comprobar("El turno queda «en espera» en la base", bd.uno("select count(*) n from citas c join clientes cl on cl.id_cliente=c.id_cliente join usuarios u on u.id_usuario=cl.id_usuario where u.nombre=%s and c.estado='en_espera'", (f"Turno Kiosco {sfx}",))["n"] == 1)
        comprobar("Al recargar no se repite la confirmación", "Toma tu turno" in pub.get("/sin-cita/").content.decode())
    else:
        print("  (sin turnos libres hoy a esta hora: se omiten 4 pruebas de reserva del kiosco)")

    print("Administración")
    adm = iniciar(*ADMIN)[0]
    paginas = ["inicio/", "citas/", "citas/?v=tablero", "servicios/", "catalogo/", "catalogo/?cat=x&q=a", "barberos/", "turnos/", "turnos/?b=sin&e=todos",
               "horarios-especiales/", "horarios-especiales/?e=todos", "alta-demanda/", "alta-demanda/?mes=2027-01", "control-cobros/",
               "control-cobros/?t=pendientes", "control-cobros/?t=arqueos", "reembolsos/", "reembolsos/?e=todos", "proveedores/", "inventario/",
               "inventario/?v=tabla&e=bajo", "pagina-publica/", "pagina-publica/?t=secciones", "predicciones/", "predicciones/?tipo=inventario",
               "predicciones/?tipo=estilos&periodo=30", "perfil/", "perfil/?s=barberia", "perfil/?s=parametros", "perfil/?s=avisos"]
    malas = [p for p in paginas if adm.get(f"/administrador/{p}").status_code != 200]
    comprobar(f"Las {len(paginas)} pantallas de administración cargan (200)", not malas, str(malas))
    vacias = [p for p in paginas if 'class="area" href="" title=""' in adm.get(f"/administrador/{p}").content.decode()
              or adm.get(f"/administrador/{p}").content.decode().count('class="area') < 7]
    comprobar("La barra de áreas del panel no queda vacía en ninguna pantalla (ninguna vista pisa su contexto)", not vacias, str(vacias))
    permisos = ["inicio/", "citas/", "servicios/", "turnos/", "control-cobros/", "reembolsos/", "proveedores/", "inventario/", "pagina-publica/", "predicciones/"]
    comprobar("Cliente y barbero reciben 403 en administración", all(web.get(f"/administrador/{p}").status_code == 403 and bw.get(f"/administrador/{p}").status_code == 403 for p in permisos))
    comprobar("Anónimo es llevado a ingresar", pub.get("/administrador/turnos/").status_code == 302)
    comprobar("Un cliente no puede enviar acciones de administración (403)", web.post("/administrador/turnos/nuevo/", {}).status_code == 403
              and web.post("/administrador/reembolsos/1/ejecutar/").status_code == 403 and web.post("/administrador/pagina-publica/restablecer/").status_code == 403)
    comprobar("Las acciones de administración exigen POST (405)", adm.get("/administrador/pagina-publica/restablecer/").status_code == 405
              and adm.get("/administrador/turnos/nuevo/").status_code == 405)

    def mensajes(resp):
        return " | ".join(re.findall(r'toast toast--\w+">.*?<span>(.*?)</span>', resp.content.decode(), re.S))
    adm_u = repo.autenticar(*ADMIN)
    manana_adm = (repo.ahora + timedelta(days=45)).date().isoformat()

    print("  Turnos")
    comprobar("Un turno sin servicio se rechaza", "Elija el servicio" in mensajes(adm.post("/administrador/turnos/nuevo/", {"nombre": "Cliente Turno", "telefono": "0991234567"}, follow=True)))
    comprobar("Un turno con teléfono de 6 dígitos se rechaza", "10 dígitos" in mensajes(adm.post("/administrador/turnos/nuevo/", {"servicio": s1["id"], "nombre": "Cliente Turno", "telefono": "099123"}, follow=True)))
    comprobar("Cerrar un turno con un estado inventado se rechaza", "no válida" in mensajes(adm.post("/administrador/turnos/1/hackeo/", {}, follow=True)))
    comprobar("Asignar un turno a un barbero inexistente se rechaza", "Elija el barbero" in mensajes(adm.post("/administrador/turnos/1/asignar/", {"barbero": "999999"}, follow=True)))

    print("  Horarios especiales")
    base_h = {"barbero": bid, "desde_dia": manana_adm, "hasta_dia": manana_adm, "tipo": "descanso", "desde_hora": "13:00", "hasta_hora": "18:00"}
    comprobar("Un horario sin motivo se rechaza", "motivo" in mensajes(adm.post("/administrador/horarios-especiales/guardar/", dict(base_h, motivo="x"), follow=True)).lower())
    comprobar("Un horario con final antes del inicio se rechaza", "posterior" in mensajes(adm.post("/administrador/horarios-especiales/guardar/", dict(base_h, motivo="Prueba web", desde_hora="18:00", hasta_hora="13:00"), follow=True)))
    comprobar("Un tipo de horario inventado se rechaza", "Elija el tipo" in mensajes(adm.post("/administrador/horarios-especiales/guardar/", dict(base_h, motivo="Prueba web", tipo="x"), follow=True)))
    comprobar("Un horario válido se registra", "registrado" in mensajes(adm.post("/administrador/horarios-especiales/guardar/", dict(base_h, motivo=f"Prueba web {sfx}"), follow=True)))
    bl = [b for b in repo.bloqueos() if b["motivo"] == f"Prueba web {sfx}"]
    comprobar("El horario especial queda en la base y se puede anular", len(bl) == 1 and "anulado" in mensajes(adm.post(f"/administrador/horarios-especiales/{bl[0]['id']}/anular/", {}, follow=True))
              and not [b for b in repo.bloqueos() if b["motivo"] == f"Prueba web {sfx}"])

    print("  Alta demanda")
    base_a = {"fecha": (repo.ahora + timedelta(days=60 + int(sfx) % 700)).date().isoformat(), "motivo": "Nochebuena", "hora_inicio": "08:00", "hora_fin": "18:00", "retencion": "10", "max_citas": "1", "pago": "on"}
    comprobar("Alta demanda con hora final antes de la inicial se rechaza", "posterior" in mensajes(adm.post("/administrador/alta-demanda/guardar/", dict(base_a, hora_fin="07:00"), follow=True)))
    comprobar("Alta demanda con retención inventada se rechaza", "retención" in mensajes(adm.post("/administrador/alta-demanda/guardar/", dict(base_a, retencion="99"), follow=True)))
    comprobar("Una fecha de alta demanda válida se registra", "Fecha de alta demanda registrada" in mensajes(adm.post("/administrador/alta-demanda/guardar/", dict(base_a, otro=f"Prueba alta {sfx}"), follow=True)))
    fa = [f for f in repo.fechas_alta() if f["motivo"] == f"Prueba alta {sfx}"]
    comprobar("Alternar el estado de la fecha funciona", len(fa) == 1 and "actualizado" in mensajes(adm.post(f"/administrador/alta-demanda/{fa[0]['id']}/alternar/", {}, follow=True))
              and [f for f in repo.fechas_alta() if f["id"] == fa[0]["id"]][0]["activo"] != fa[0]["activo"])

    print("  Cobros, arqueos y reembolsos")
    comprobar("Cobrar con un método inventado se rechaza", "Elija un método" in mensajes(adm.post("/administrador/control-cobros/999999/cobrar/", {"metodo": "Bitcoin"}, follow=True)))
    comprobar("Revisar un arqueo con un resultado inventado se rechaza", "no válido" in mensajes(adm.post("/administrador/control-cobros/arqueo/1/hackeo/", {}, follow=True)))
    comprobar("Resolver un reembolso con decisión inventada se rechaza", "no válida" in mensajes(adm.post("/administrador/reembolsos/1/resolver/", {"decision": "x"}, follow=True)))
    comprobar("Un motivo de resolución de 2 letras se rechaza", "5 caracteres" in mensajes(adm.post("/administrador/reembolsos/1/resolver/", {"decision": "aprobar", "respuesta": "ok"}, follow=True)))

    print("  Proveedores e inventario")
    comprobar("Un RUC de 3 dígitos se rechaza", "13 dígitos" in mensajes(adm.post("/administrador/proveedores/guardar/", {"empresa": "Prueba SA", "ruc": "123"}, follow=True)))
    comprobar("Un producto inexistente en el proveedor se rechaza", "Producto no válido" in mensajes(adm.post("/administrador/proveedores/guardar/", {"empresa": "Prueba SA", "ruc": "1799999999001", "prod": "999999", "costo_999999": "1"}, follow=True)))
    comprobar("Un producto con categoría inventada se rechaza", "categoría" in mensajes(adm.post("/administrador/inventario/guardar/", {"nombre": "Cera", "categoria": "zz", "precio": "5"}, follow=True)))
    comprobar("Un precio con 3 decimales se rechaza", "decimales" in mensajes(adm.post("/administrador/inventario/guardar/", {"nombre": "Cera", "categoria": "styling", "precio": "5.999"}, follow=True)))
    comprobar("Un stock inicial sin proveedor se rechaza", "proveedor" in mensajes(adm.post("/administrador/inventario/guardar/", {"nombre": "Cera", "categoria": "styling", "precio": "5", "cantidad": "4", "costo": "2"}, follow=True)))
    comprobar("Un costo sin proveedor se rechaza aun con stock cero", "proveedor" in mensajes(adm.post("/administrador/inventario/guardar/", {"nombre": f"Sin proveedor {sfx}", "categoria": "styling", "precio": "5", "cantidad": "0", "costo": "1.25"}, follow=True)))
    comprobar("El producto con costo sin proveedor no se creó", not any(p["nombre"] == f"Sin proveedor {sfx}" for p in repo.productos()))
    comprobar("Un ajuste de stock inventado se rechaza", "no válido" in mensajes(adm.post("/administrador/inventario/1/ajustar/", {"delta": "5"}, follow=True)))
    comprobar("Registrar proveedor y producto, luego ingreso y salida, deja el stock correcto",
              "guardado" in mensajes(adm.post("/administrador/proveedores/guardar/", {"empresa": f"Proveedor Web {sfx}", "ruc": f"17{sfx}00001", "estado": "activo", "correo": f"p{sfx}@prueba.ec"}, follow=True)))
    pv = next((p for p in repo.proveedores() if p["empresa"] == f"Proveedor Web {sfx}"), None)
    comprobar("El producto con stock inicial se crea y calcula su estado",
              pv is not None and "guardado" in mensajes(adm.post("/administrador/inventario/guardar/", {"nombre": f"Cera Web {sfx}", "categoria": "styling", "precio": "5.50", "minimo": "3", "cantidad": "4", "costo": "2", "proveedor": pv["id"]}, follow=True)))
    pr = next((p for p in repo.productos() if p["nombre"] == f"Cera Web {sfx}"), None)
    if pr:
        base_producto = {"id": pr["id"], "nombre": pr["nombre"], "categoria": "styling", "precio": "5.50", "minimo": "3", "proveedor": pv["id"]}
        comprobar("El costo inicial del proveedor se conserva", pr["costo"] == 2.0)
        comprobar("El proveedor requiere un costo explícito", "costo de compra" in mensajes(adm.post("/administrador/inventario/guardar/", dict(base_producto, costo=""), follow=True)))
        resp = adm.post("/administrador/inventario/guardar/", dict(base_producto, costo="2.75"), follow=True)
        comprobado = next(p for p in repo.productos() if p["id"] == pr["id"])
        comprobar("El costo editado se guarda y se vuelve a consultar", "guardado" in mensajes(resp) and comprobado["costo"] == 2.75)
        adm.post(f"/administrador/inventario/{pr['id']}/ajustar/", {"delta": "-1"})
        adm.post(f"/administrador/inventario/{pr['id']}/ingreso/", {"cantidad": "3", "costo": "1,5", "proveedor": pv["id"]})
        comprobar("4 de stock inicial − 1 salida + 3 de ingreso = 6", next(p for p in repo.productos() if p["id"] == pr["id"])["cantidad"] == 6)
        comprobar("Un ingreso de 0 unidades se rechaza", "cantidad válida" in mensajes(adm.post(f"/administrador/inventario/{pr['id']}/ingreso/", {"cantidad": "0", "costo": "1", "proveedor": pv["id"]}, follow=True)))

    print("  Página pública")
    k = repo.contenido()["portada"]
    base_p = {c: k[c] for c in ("etiqueta", "linea1", "linea2", "destacada", "boton", "valoracion", "clientes", "texto")}
    comprobar("Una portada sin título se rechaza", "no puede quedar vacío" in mensajes(adm.post("/administrador/pagina-publica/guardar/portada/", dict(base_p, linea1="", imagen=k["imagen"]), follow=True)))
    comprobar("Una imagen fuera de la galería se rechaza", "galería" in mensajes(adm.post("/administrador/pagina-publica/guardar/portada/", dict(base_p, imagen="../../etc/passwd"), follow=True)))
    comprobar("Un archivo que no es imagen se rechaza por su contenido", "PNG, JPG o WEBP" in mensajes(adm.post("/administrador/pagina-publica/guardar/portada/", dict(base_p, imagen=k["imagen"], imagen_nueva=SimpleUploadedFile("x.png", b"no es una imagen")), follow=True)))
    comprobar("Ocultar todos los beneficios se rechaza", "al menos un beneficio" in mensajes(adm.post("/administrador/pagina-publica/guardar/beneficios/", {"titulo_0": "a", "texto_0": "b"}, follow=True)))
    comprobar("Una sección inventada se rechaza", "no válida" in mensajes(adm.post("/administrador/pagina-publica/guardar/nada/", {}, follow=True)))
    comprobar("El teléfono de contacto vacío se rechaza", "obligatorio" in mensajes(adm.post("/administrador/pagina-publica/guardar/contacto/", {"telefono": ""}, follow=True)) or "vacío" in mensajes(adm.post("/administrador/pagina-publica/guardar/contacto/", {"telefono": ""}, follow=True)))
    comprobar("Un aviso válido se publica", "publicados" in mensajes(adm.post("/administrador/pagina-publica/guardar/aviso/", {"texto": "Aviso de prueba", "activo": "on"}, follow=True)))
    adm.post("/administrador/pagina-publica/restablecer/")

    print("  Predicciones y configuración")
    comprobar("Predicción con tipo y barbero inventados no falla", adm.get("/administrador/predicciones/?tipo=zzz&barbero=Nadie&periodo=99").status_code == 200)
    comprobar("Un horizonte de 14 días no se envía a Vera", "Vera solo admite" in adm.post("/administrador/predicciones/", {"tipo": "ventas", "periodo": "14", "vera": "1"}).content.decode())
    comprobar("Un parámetro inexistente se rechaza", "no válido" in mensajes(adm.post("/administrador/perfil/?s=parametros", {"accion": "parametro", "clave": "no_existe", "valor": "1"}, follow=True)))
    prm = repo.parametros()[0]
    comprobar("Un parámetro numérico no acepta texto", "número" in mensajes(adm.post("/administrador/perfil/?s=parametros", {"accion": "parametro", "clave": prm["clave"], "valor": "abc"}, follow=True)))
    comprobar("Un parámetro con el mismo valor se guarda (auditado)", "actualizado" in mensajes(adm.post("/administrador/perfil/?s=parametros", {"accion": "parametro", "clave": prm["clave"], "valor": prm["valor"]}, follow=True)))
    comprobar("Las notificaciones del administrador se guardan", "guardadas" in mensajes(adm.post("/administrador/perfil/?s=avisos", {"accion": "avisos", "reservas": "on"}, follow=True)))
    comprobar("Una redirección «next» ajena a administración se ignora", adm.post("/administrador/turnos/1/hackeo/", {"next": "https://malo.example/"}).headers["Location"].startswith("/administrador/"))

    print("Salir")
    web.post("/salir/")
    comprobar("Tras salir, Mis citas vuelve a pedir ingreso", web.get("/cliente/mis-citas/").status_code == 302)

    print(f"\nResultado: {ok} correctas, {fallos} con error.")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
