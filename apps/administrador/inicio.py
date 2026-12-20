"""Administrador · Inicio: resumen del negocio (antes app/web/tablero.py)."""
from apps.acceso.decoradores import rol_requerido
from apps.acceso.menus import MENUS, url_modulo
from apps.acceso.panel import render_panel
from servicios.repositorio import obtener_repositorio

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


@rol_requerido("administrador")
def inicio(request):
    r = obtener_repositorio()
    hoy = r.ahora
    citas = r.citas()
    de_hoy = [c for c in citas if c["inicio"].date() == hoy.date()]
    pagadas = [c for c in citas if c["estado_pago"] == "pagado"]
    prods = r.productos()
    reemb = [x for x in r.reembolsos() if x["estado"] == "pendiente"]
    sin_cobrar = [c for c in citas if c["estado"] in ("en_espera", "en_atencion")]
    por_conf = [c for c in citas if c["estado"] == "pendiente"]
    saludo = "Buenos días" if hoy.hour < 12 else "Buenas tardes" if hoy.hour < 19 else "Buenas noches"
    atencion = [("pendiente", "Citas por confirmar", len(por_conf), "citas", "warn"),
                ("deshacer", "Reembolsos por revisar", len(reemb), "reembolsos", "warn"),
                ("error", "Productos agotados", sum(p["estado"] == "agotado" for p in prods), "inventario", "err"),
                ("info", "Productos con pocas existencias", sum(p["estado"] == "bajo" for p in prods), "inventario", "warn"),
                ("recibo", "Atenciones sin cobrar", len(sin_cobrar), "control-cobros", "warn"),
                ("caja", "Arqueos con diferencia por revisar", len(r.arqueos_pendientes()), "control-cobros", "info")]
    atencion = [dict(icono={"pendiente": "reloj"}.get(i, i), texto=t, n=n, url=url_modulo("administrador", m), tipo=tipo if n else "neutro")
                for i, t, n, m, tipo in atencion]
    equipo = []
    for b in r.barberos(solo_activos=True):
        est, _ = r.disponibilidad(b["id"])
        suyas = sorted((c for c in de_hoy if c["barbero_id"] == b["id"] and c["estado"] != "cancelada"), key=lambda c: c["inicio"])
        prox = next((c for c in suyas if c["estado"] in ("pendiente", "confirmada", "en_espera")), None)
        etq, cls = {"ocupado": ("Atendiendo", "cancelada"), "pausa": ("En pausa", "ausente")}.get(est, ("Disponible", "confirmada"))
        equipo.append(dict(b, n=len(suyas), prox=prox, etiqueta=etq, clase=cls))
    estilos, servicios, turnos = r.estilos(), r.servicios(solo_activos=True), r.turnos()
    datos = {"citas": f"{len(citas)} registradas", "turnos": f"{sum(t['estado'] == 'en_espera' for t in turnos)} en espera",
             "horarios-especiales": f"{sum(b['vigente'] for b in r.bloqueos())} vigentes", "alta-demanda": f"{len(r.fechas_alta())} fechas",
             "servicios": f"{len(servicios)} activos", "catalogo": f"{len(estilos)} estilos", "barberos": f"{len(r.barberos())} en equipo",
             "control-cobros": "caja general " + r.caja()["estado"], "reembolsos": f"{len(r.reembolsos())} solicitudes",
             "inventario": f"{len(prods)} productos", "proveedores": f"{len(r.proveedores())} empresas",
             "pagina-publica": "portada y secciones", "predicciones": "demanda estimada"}
    areas = [dict(nombre=nombre, icono=ic, mods=[dict(nombre=n, icono=i, url=url_modulo("administrador", k), dato=datos.get(k, "")) for k, n, i in mods])
             for clave, nombre, ic, mods in MENUS["administrador"] if clave not in ("inicio", "cuenta")]
    contexto = {"saludo": f"{saludo}, {request.usuario['nombre'].split()[0]}",
                "subtitulo": f"{DIAS[hoy.weekday()].capitalize()} {hoy.day} de {MESES[hoy.month - 1]} · todo el negocio en una pantalla",
                "k_hoy": len(de_hoy), "k_hechas": sum(c["estado"] == "atendida" for c in de_hoy), "k_conf": len(por_conf),
                "k_recaudado": sum(c["precio_cobrado"] or 0 for c in pagadas), "k_cobros": len(pagadas),
                "k_alertas": len(reemb) + sum(p["estado"] != "disponible" for p in prods),
                "atencion": atencion, "n_atencion": sum(a["n"] for a in atencion), "equipo": equipo, "areas": areas}
    return render_panel(request, "administrador/inicio.html", contexto, "inicio")
