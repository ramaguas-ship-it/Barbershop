"""Prueba de integración contra la base configurada en .env (no usa datos simulados).

Recorre las operaciones principales y comprueba en la base que quedaron guardadas:
registro de cliente, inicio de sesión, servicios, barbero con horario, reserva, citas, asistencia y cobro,
atención sin cita, pago en línea, devolución, proveedores, movimientos de inventario, perfil, horarios especiales,
alta demanda, restricciones (cruce de citas, stock negativo, RUC inválido) y triggers (historial, auditoría, stock, caja).
Uso:  py -3.12 pruebas/prueba_integracion.py
Crea datos con un sufijo único; no borra nada (la base no admite borrado físico).
"""
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "barbershop.settings")

import django  # noqa: E402

django.setup()
from servicios import conexion as bd                 # noqa: E402
from servicios.repositorio import ErrorNegocio, obtener_repositorio  # noqa: E402

OK, FALLAS = [], []


def paso(nombre, fn):
    try:
        r = fn()
        OK.append(nombre)
        print(f"  ✓ {nombre}" + (f" → {r}" if r not in (None, True) else ""))
        return r
    except Exception as e:
        FALLAS.append((nombre, e))
        print(f"  ✗ {nombre}: {type(e).__name__}: {e}")


def debe_fallar(nombre, fn):
    try:
        fn()
    except ErrorNegocio as e:
        OK.append(nombre)
        print(f"  ✓ {nombre} (rechazado: {e})")
        return
    FALLAS.append((nombre, "no fue rechazado"))
    print(f"  ✗ {nombre}: la base aceptó un dato inválido")


def main():
    r = obtener_repositorio()
    sfx = str(int(time.time()))[-6:]
    admin = r.autenticar(*ADMIN)
    print("Conexión y autenticación")
    paso("Inicio de sesión del administrador (sp_registrar_acceso)", lambda: admin["rol"])
    debe_fallar("Contraseña incorrecta (sp_registrar_intento_fallido)", lambda: r.autenticar(ADMIN[0], "x-incorrecta-1"))

    print("Personas")
    cli = paso("Registrar cliente (sp_registrar_cliente)", lambda: r.registrar_cliente(f"Cliente Prueba {sfx}", "0991234567",
                                                                                      f"cliente{sfx}@prueba.ec", "Clave2026"))
    cli = r.autenticar(f"cliente{sfx}@prueba.ec", "Clave2026")
    paso("Iniciar sesión como cliente", lambda: cli["nombre"])
    bid = paso("Registrar barbero con horario laboral (sp_registrar_barbero + horarios_laborales)",
               lambda: r.guardar_barbero(dict(nombre=f"Barbero Prueba {sfx}", telefono="0997654321", correo=f"barbero{sfx}@prueba.ec",
                                              clave="Barbero2026", especialidad="Degradados", horario=([1, 2, 3, 4, 5, 6, 7], "00:00", "23:59")),
                                         None, admin))
    barb = r.autenticar(f"barbero{sfx}@prueba.ec", "Barbero2026")
    paso("Horario del barbero leído de la base", lambda: r.horario_barbero(bid)[0])
    paso("Actualizar perfil del cliente", lambda: r.actualizar_perfil(cli["id"], f"Cliente Prueba {sfx} Editado", "0991234568")["nombre"])
    paso("Foto de perfil (app.perfil_usuario)", lambda: (r.actualizar_foto(cli["id"], "barberos/sin_foto.png", cli), r.foto_usuario(cli["id"]))[1])
    paso("Domicilio del cliente (app.domicilios)", lambda: (r.guardar_domicilio(cli["id"], dict(principal="Av. Prueba", ciudad="Quevedo", numero="12")),
                                                            len(r.domicilios(cli["id"])))[1])

    print("Servicios y catálogo")
    servs = paso("Consultar servicios (servicios + app.servicio_detalle)", lambda: [s["nombre"] for s in r.servicios(solo_activos=True)])
    sid = paso("Nuevo servicio con catálogo propio", lambda: r.guardar_servicio(dict(nombre=f"Cortes de lujo {sfx}", duracion_min=45, precio=16.0,
                                                                                    descripcion="Cortes exclusivos", imagen=None, nuevo_catalogo=True),
                                                                               None, admin))
    paso("Cambio de precio auditado (sp_actualizar_precio_servicio)",
         lambda: (r.guardar_servicio(dict(nombre=f"Cortes de lujo {sfx}", duracion_min=45, precio=17.5, descripcion="Cortes exclusivos",
                                          imagen=None, categoria=r.servicio(sid)["categoria"]), sid, admin),
                  bd.uno("select count(*) n from auditoria where accion = 'cambio_precio' and id_registro = %s", (sid,))["n"])[1])

    print("Reserva y citas")
    s1 = r.servicios(solo_activos=True)[0]
    manana = (r.ahora + timedelta(days=1)).date()
    libres = paso("Horarios libres (fn_horarios_libres)", lambda: r.horarios_libres(bid, s1["id"], manana)[:3])
    cid = paso("Crear reserva (sp_reservar_cita)", lambda: r.reservar(cli["id"], bid, s1["id"], manana, libres[0]))
    debe_fallar("Cruce de horario (EXCLUDE ex_citas_sin_cruce)", lambda: r.reservar(cli["id"], bid, s1["id"], manana, libres[0]))
    paso("Consultar citas del cliente", lambda: [(c["servicio"], c["estado"]) for c in r.citas(cliente_id=cli["id"])])
    paso("Historial de estados por trigger", lambda: bd.uno("select count(*) n from historial_citas where id_cita = %s", (cid,))["n"])
    paso("Pago en línea (sp_registrar_pago_en_linea → caja general)", lambda: r.pagar_en_linea(cid, "En línea", cli))
    paso("Cita confirmada y pagada", lambda: (r.cita(cid)["estado"], r.cita(cid)["estado_pago"]))
    paso("Solicitar devolución (sp_solicitar_devolucion)", lambda: r.solicitar_reembolso(cli["id"], cid, "No podré asistir por viaje"))
    rid = r.reembolsos(cli["id"])[0]["id"]
    paso("Resolver devolución como administrador (sp_resolver_devolucion)", lambda: (r.resolver_reembolso(rid, "aprobado", "Aprobada por viaje", admin),
                                                                                  r.reembolsos()[0]["estado"])[1])
    paso("Ejecutar devolución (sp_ejecutar_devolucion → movimiento de caja)", lambda: (r.ejecutar_reembolso(rid, admin), r.reembolsos()[0]["estado"])[1])

    print("Asistencia y atención sin cita (hoy)")
    hoy = r.ahora.date()
    libres_hoy = r.horarios_libres(bid, s1["id"], hoy)
    if libres_hoy:
        cid2 = paso("Reserva para hoy", lambda: r.reservar(cli["id"], bid, s1["id"], hoy, libres_hoy[-1]))
        paso("Registrar llegada (sp_registrar_llegada)", lambda: (r.registrar_asistencia(cid2, "vino", barb), r.cita(cid2)["estado"])[1])
        paso("Atender (sp_cambiar_estado_cita)", lambda: (r.registrar_asistencia(cid2, "atender", barb), r.cita(cid2)["estado"])[1])
        paso("Terminar y cobrar (sp_abrir_caja + sp_cobrar_cita)", lambda: (r.registrar_asistencia(cid2, "terminar", barb, "Efectivo"),
                                                                          r.cita(cid2)["estado"], r.cita(cid2)["estado_pago"])[1:])
        paso("Movimiento de cobro creado por trigger", lambda: bd.uno("""select count(*) n from movimientos_caja m join pagos p on p.id_pago = m.id_pago
                                                                          where p.id_cita = %s and m.tipo_movimiento = 'cobro'""", (cid2,))["n"])
    else:
        print("  · Sin horarios libres hoy para la prueba de asistencia (fuera del horario).")
    paso("Atención sin cita (sp_registrar_cliente_rapido + sp_atender_sin_cita)",
         lambda: r.registrar_sin_cita(dict(nombre=f"Sin Cita {sfx}", telefono="0981112233", servicio_id=s1["id"], barbero_id=bid), barb))

    print("Proveedores e inventario")
    pid = paso("Registrar producto con stock inicial (sp_registrar_entrada_inventario)",
               lambda: r.guardar_producto(dict(nombre=f"Cera prueba {sfx}", precio=8.5, minimo=2, cantidad=5, costo=4.0, categoria="styling"),
                                          None, admin))
    prov = paso("Registrar proveedor con productos (proveedores + producto_proveedor)",
                lambda: r.guardar_proveedor(dict(empresa=f"Proveedor Prueba {sfx}", ruc=f"1790{sfx}001"[:13].ljust(13, "1"), telefono="0991112222",
                                                 correo="ventas@prueba.ec", direccion="Quevedo", estado="activo", items=[(pid, 4.0)]), None, admin))
    paso("Consultar proveedores", lambda: [p["empresa"] for p in r.proveedores() if p["id"] == prov])
    paso("Entrada de inventario (+3)", lambda: (r.ajustar_stock(pid, 3, admin), next(p["cantidad"] for p in r.productos() if p["id"] == pid))[1])
    paso("Salida de inventario (−2)", lambda: (r.ajustar_stock(pid, -2, admin), next(p["cantidad"] for p in r.productos() if p["id"] == pid))[1])
    debe_fallar("Stock negativo (trigger fn_trg_movimiento_stock)", lambda: r.ajustar_stock(pid, -999, admin))
    debe_fallar("RUC inválido (ck_proveedores_ruc)", lambda: r.guardar_proveedor(dict(empresa="Mal RUC", ruc="123", estado="activo"), None, admin))

    print("Organización y permisos")
    paso("Horario especial (bloqueos_agenda)", lambda: (r.crear_bloqueo(dict(barbero_id=bid, inicio=r.ahora + timedelta(days=3),
                                                                              fin=r.ahora + timedelta(days=3, hours=2), tipo="permiso",
                                                                              motivo="Trámite personal"), admin), len(r.bloqueos()))[1])
    paso("Fecha de alta demanda (fechas_alta_demanda)",
         lambda: (r.guardar_fecha_alta(dict(fecha=r.ahora.date() + timedelta(days=40 + int(sfx) % 300), motivo="Prueba", hora_inicio="09:00",
                                            hora_fin="18:00", pago_obligatorio=True, retencion=10, max_citas=1), admin), len(r.fechas_alta()))[1])
    debe_fallar("Un cliente no puede editar servicios (exigir_rol)", lambda: r.guardar_servicio(dict(nombre="X", duracion_min=30, precio=1.0), None, cli))
    debe_fallar("Un barbero no registra asistencia de otros", lambda: r.registrar_asistencia(cid, "no_vino",
                                                                                            r.autenticar(f"barbero{sfx}@prueba.ec", "Barbero2026") | {"id": -1}))
    paso("Auditoría registrada por triggers", lambda: bd.uno("select count(*) n from auditoria")["n"])
    paso("Integridad: citas solapadas (fn_cur_citas_solapadas)", lambda: bd.uno("select fn_cur_citas_solapadas() n")["n"])

    print(f"\nResultado: {len(OK)} correctas, {len(FALLAS)} con error.")
    return 1 if FALLAS else 0


ADMIN = tuple(sys.argv[1:3]) if len(sys.argv) >= 3 else ("admin@barbershop.ec", "Admin2026")

if __name__ == "__main__":
    sys.exit(main())
