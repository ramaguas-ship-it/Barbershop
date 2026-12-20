"""Administrador · Turnos, Horarios especiales y Alta demanda (antes app/web/organizacion.py)."""
import calendar
import datetime as dt

from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .comun import aplicar, entero, fecha

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
HORAS = [f"{h:02d}:00" for h in range(6, 23)]
ESTADO_TURNO = {"en_espera": ("En espera", "pendiente"), "en_atencion": ("En atención", "en_atencion"), "atendido": ("Atendido", "atendida"),
                "abandonado": ("Abandonó", "ausente")}
TIPOS = [("descanso", "Descanso", "reloj"), ("feriado", "Feriado", "calendario"), ("permiso", "Permiso", "calendario-x"), ("otro", "Otro", "info")]
MOTIVOS_DEMANDA = ["Nochebuena", "Fin de año", "Feriado nacional", "Evento local", "Temporada escolar"]


# ====================================================================== Turnos
@rol_requerido("administrador")
def turnos(request):
    repo = obtener_repositorio()
    barberos = repo.barberos(solo_activos=True)
    regs = repo.turnos()
    f = request.GET.get("b", "todos")
    e = request.GET.get("e", "en_espera")
    if e not in ("en_espera", "en_atencion", "cerrados", "todos"):
        e = "en_espera"
    fid = entero(f)
    if f not in ("todos", "sin") and fid not in {b["id"] for b in barberos}:
        f = "todos"
    vis = [r for r in regs if (f == "todos" or (f == "sin" and r["barbero_id"] is None) or r["barbero_id"] == fid)
           and (e == "todos" or (e == "cerrados" and r["estado"] in ("atendido", "abandonado")) or r["estado"] == e)]
    for r in vis:
        r["etq"], r["clase"] = ESTADO_TURNO[r["estado"]]
        r["foto"] = next((b["foto"] for b in barberos if b["id"] == r["barbero_id"]), None)
    disp = sum(repo.disponibilidad(b["id"])[0] == "disponible" for b in barberos)
    espera = [r for r in regs if r["estado"] == "en_espera"]
    conteo = {b["id"]: sum(r["barbero_id"] == b["id"] and r["estado"] == "en_espera" for r in regs) for b in barberos}
    contexto = {"turnos": vis, "barberos": [dict(b, n=conteo[b["id"]]) for b in barberos], "f": f, "e": e, "servicios": repo.servicios(solo_activos=True),
                "estados": [("en_espera", "En espera"), ("en_atencion", "En atención"), ("cerrados", "Cerrados"), ("todos", "Todos")],
                "k_espera": len(espera), "k_nota": f"máx. {max([r['espera'] or 0 for r in espera], default=0)} min estimados",
                "k_curso": sum(r["estado"] == "en_atencion" for r in regs), "k_disp": f"{disp}/{len(barberos)}"}
    return render_panel(request, "administrador/turnos.html", contexto, "turnos")


@rol_requerido("administrador")
@require_POST
def turno_nuevo(request):
    repo = obtener_repositorio()

    def hacer():
        sid = entero(request.POST.get("servicio"))
        if not sid or not repo.servicio(sid):
            raise ErrorNegocio("Elija el servicio.")
        bid = entero(request.POST.get("barbero"))
        if bid and bid not in {b["id"] for b in repo.barberos(solo_activos=True)}:
            raise ErrorNegocio("Elija un barbero activo.")
        datos = dict(servicio_id=sid, barbero_id=bid)
        cid = entero(request.POST.get("cliente"))
        if cid:
            datos["cliente_id"] = cid
        else:
            datos.update(nombre=request.POST.get("nombre", "").strip(), telefono=request.POST.get("telefono", "").strip())
        r = repo.crear_turno(datos, request.usuario)
        messages.success(request, "Había hueco inmediato: se creó la cita en espera." if r["cita"] else "Cliente agregado a la cola de turnos.")
    return aplicar(request, hacer, "", "/administrador/turnos/")


@rol_requerido("administrador")
@require_POST
def turno_asignar(request, tid):
    repo = obtener_repositorio()
    bid = entero(request.POST.get("barbero"))

    def hacer():
        if bid not in {b["id"] for b in repo.barberos(solo_activos=True)}:
            raise ErrorNegocio("Elija el barbero.")
        repo.asignar_turno(tid, bid, request.usuario)
    return aplicar(request, hacer, "Turno asignado: se creó la cita en el primer hueco del barbero.", "/administrador/turnos/")


@rol_requerido("administrador")
@require_POST
def turno_cerrar(request, tid, estado):
    repo = obtener_repositorio()
    textos = {"atendido": "Turno atendido.", "abandonado": "Turno cerrado: el cliente se retiró."}
    if estado not in textos:
        return aplicar(request, lambda: (_ for _ in ()).throw(ErrorNegocio("Acción no válida.")), "", "/administrador/turnos/")
    return aplicar(request, lambda: repo.cerrar_turno(tid, estado, request.usuario), textos[estado], "/administrador/turnos/")


@rol_requerido("administrador")
@require_GET
def buscar_clientes(request):
    repo = obtener_repositorio()
    return JsonResponse({"clientes": [{"id": c["id"], "nombre": c["nombre"], "telefono": c["telefono"]} for c in repo.buscar_clientes(request.GET.get("q", ""))]})


# ====================================================================== Horarios especiales
@rol_requerido("administrador")
def horarios_especiales(request):
    repo = obtener_repositorio()
    barberos = repo.barberos(solo_activos=True)
    regs = repo.bloqueos()
    f = request.GET.get("b", "todos")
    e = request.GET.get("e", "vigentes")
    if e not in ("vigentes", "pasados", "todos"):
        e = "vigentes"
    fid = entero(f)
    if f not in ("todos", "local") and fid not in {b["id"] for b in barberos}:
        f = "todos"
    vis = [r for r in regs if (f == "todos" or (f == "local" and r["barbero_id"] is None) or r["barbero_id"] == fid)
           and (e == "todos" or (e == "vigentes") == r["vigente"])]
    tipos = {k: (n, i) for k, n, i in TIPOS}
    for r in vis:
        r["tipo_nombre"], r["tipo_icono"] = tipos.get(r["tipo"], tipos["otro"])
        r["mismo_dia"] = r["inicio"].date() == r["fin"].date()
    vig = [r for r in regs if r["vigente"]]
    conteo = {b["id"]: sum(r["barbero_id"] == b["id"] and r["vigente"] for r in regs) for b in barberos}
    mañana = (repo.ahora + dt.timedelta(days=1)).date().isoformat()
    contexto = {"bloqueos": vis, "barberos": [dict(b, n=conteo[b["id"]]) for b in barberos], "f": f, "e": e, "tipos": TIPOS, "horas": HORAS, "manana": mañana,
                "k_vig": len(vig), "k_barb": len({r["barbero_id"] for r in vig if r["barbero_id"]}), "k_nota": f"de {len(barberos)}",
                "k_local": sum(r["barbero_id"] is None for r in vig)}
    return render_panel(request, "administrador/horarios.html", contexto, "horarios-especiales")


@rol_requerido("administrador")
@require_POST
def horario_guardar(request):
    repo = obtener_repositorio()

    def hacer():
        bid = entero(request.POST.get("barbero"))
        if bid is None or (bid != 0 and bid not in {b["id"] for b in repo.barberos(solo_activos=True)}):
            raise ErrorNegocio("Elija el barbero o «Todo el local».")
        d1, d2 = fecha(request.POST.get("desde_dia")), fecha(request.POST.get("hasta_dia"))
        if not d1 or not d2:
            raise ErrorNegocio("Indique las fechas de inicio y fin.")
        tipo = request.POST.get("tipo")
        if tipo not in {k for k, _, _ in TIPOS}:
            raise ErrorNegocio("Elija el tipo de horario especial.")
        if request.POST.get("todo_dia"):
            h1, h2 = "00:00", "23:59"
        else:
            h1, h2 = request.POST.get("desde_hora", ""), request.POST.get("hasta_hora", "")
            if h1 not in HORAS or h2 not in HORAS:
                raise ErrorNegocio("Elija la franja bloqueada.")
        ini = dt.datetime.combine(d1, dt.datetime.strptime(h1, "%H:%M").time())
        fin = dt.datetime.combine(d2, dt.datetime.strptime(h2, "%H:%M").time())
        if fin <= ini:
            raise ErrorNegocio("El final debe ser posterior al inicio.")
        repo.crear_bloqueo(dict(barbero_id=bid or None, inicio=ini, fin=fin, tipo=tipo, motivo=request.POST.get("motivo", "")), request.usuario)
    return aplicar(request, hacer, "Horario especial registrado.", "/administrador/horarios-especiales/")


@rol_requerido("administrador")
@require_POST
def horario_anular(request, rid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.anular_bloqueo(rid, request.usuario), "Horario especial anulado.", "/administrador/horarios-especiales/")


# ====================================================================== Alta demanda
@rol_requerido("administrador")
def alta_demanda(request):
    repo = obtener_repositorio()
    hoy = repo.ahora.date()
    try:
        mes = dt.datetime.strptime(request.GET.get("mes", ""), "%Y-%m").date().replace(day=1)
    except ValueError:
        mes = hoy.replace(day=1)
    regs = repo.fechas_alta()
    act = [r for r in regs if r["activo"] and r["fecha"] >= hoy]
    marcadas = {r["fecha"] for r in regs if r["activo"]}
    semanas = [[{"dia": d, "on": bool(d) and dt.date(mes.year, mes.month, d) in marcadas} for d in sem]
               for sem in calendar.Calendar(firstweekday=0).monthdayscalendar(mes.year, mes.month)]
    ant = (mes - dt.timedelta(days=1)).replace(day=1)
    sig = (mes + dt.timedelta(days=32)).replace(day=1)
    for r in regs:
        r["reglas"] = [f"{r['hora_inicio']:%H:%M} – {r['hora_fin']:%H:%M}", "Pago obligatorio" if r["pago_obligatorio"] else "Pago opcional",
                       f"Retención {r['retencion']} min", f"Máx. {r['max_citas']} cita(s) por cliente"]
    contexto = {"fechas": regs, "semanas": semanas, "mes_nombre": f"{MESES[mes.month - 1].capitalize()} {mes.year}", "ant": ant.strftime("%Y-%m"),
                "sig": sig.strftime("%Y-%m"), "motivos": MOTIVOS_DEMANDA, "horas": HORAS, "propuesta": (hoy + dt.timedelta(days=7)).isoformat(),
                "k_act": len(act), "k_prox": f"{act[0]['fecha']:%d/%m}" if act else "—", "k_motivo": act[0]["motivo"] if act else "sin fechas",
                "k_pago": sum(r["pago_obligatorio"] for r in act)}
    return render_panel(request, "administrador/alta_demanda.html", contexto, "alta-demanda")


@rol_requerido("administrador")
@require_POST
def alta_guardar(request):
    repo = obtener_repositorio()

    def hacer():
        f = fecha(request.POST.get("fecha"))
        if not f:
            raise ErrorNegocio("Indique la fecha.")
        h1, h2 = request.POST.get("hora_inicio", ""), request.POST.get("hora_fin", "")
        if h1 not in HORAS or h2 not in HORAS or h1 >= h2:
            raise ErrorNegocio("La hora final debe ser posterior a la inicial.")
        ret, mx = entero(request.POST.get("retencion")), entero(request.POST.get("max_citas"))
        if ret not in (5, 10, 15, 30) or mx not in (1, 2, 3):
            raise ErrorNegocio("Revise el tiempo de retención y el máximo de citas.")
        motivo = request.POST.get("otro", "").strip() or request.POST.get("motivo", "")
        repo.guardar_fecha_alta(dict(fecha=f, motivo=motivo, hora_inicio=h1, hora_fin=h2, pago_obligatorio=bool(request.POST.get("pago")),
                                     retencion=ret, max_citas=mx), request.usuario)
    return aplicar(request, hacer, "Fecha de alta demanda registrada.", "/administrador/alta-demanda/")


@rol_requerido("administrador")
@require_POST
def alta_alternar(request, fid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.alternar_fecha_alta(fid, request.usuario), "Estado de la fecha actualizado.", "/administrador/alta-demanda/")
