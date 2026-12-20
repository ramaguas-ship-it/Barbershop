"""Rol barbero: Mi agenda, Mis citas, Registro de asistencia, Cita rápida, Mis clientes e Historial (antes app/web/barbero.py).
El barbero solo ve su propio trabajo; toda consulta y cambio pasa por el repositorio."""
from datetime import datetime, timedelta

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_GET, require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from apps.cliente.views import ESTADOS
from servicios.repositorio import ErrorNegocio, obtener_repositorio

ABIERTAS = ("pendiente", "confirmada", "en_espera")
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
GRUPOS = [("todas", "Todas", None), ("pendiente", "Pendientes", {"pendiente"}), ("confirmada", "Confirmadas", {"confirmada"}),
          ("curso", "En curso", {"en_espera", "en_atencion"}), ("atendida", "Completadas", {"atendida"}),
          ("ausente", "Ausentes", {"ausente"}), ("cancelada", "Canceladas", {"cancelada"})]
ACCIONES = {"confirmar": "Cita confirmada.", "vino": "Estado actualizado: llegada o inicio de la atención.", "no_vino": "Registrado: el cliente no se presentó.",
            "cancelar": "Cita cancelada."}


def _mi_barbero(request, repo):
    return next((b for b in repo.barberos() if b["usuario_id"] == request.usuario["id"]), None)


def _fecha(texto, repo, por_defecto=True):
    try:
        return datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError:
        return repo.ahora.date() if por_defecto else None


def _nav(fecha, repo):
    return {"fecha": fecha, "anterior": (fecha - timedelta(days=1)).isoformat(), "siguiente": (fecha + timedelta(days=1)).isoformat(),
            "es_hoy": fecha == repo.ahora.date()}


def _volver(request, defecto):
    destino = request.POST.get("next", "")
    return redirect(destino if destino.startswith("/barbero/") and not destino.startswith("//") else defecto)


def _monto(repo, c):
    """Lo que se cobra al cerrar la atención (fn_precio_a_cobrar) o lo ya pagado en línea."""
    if c.get("pago_estado") == "aprobado":
        return c["precio_cobrado"]
    return repo.monto_a_cobrar(c["id"])


def _decorar(citas, servicios, repo=None):
    ahora = repo.ahora if repo else None
    for c in citas:
        c["puede_confirmar"] = bool(ahora and c["estado"] == "pendiente" and c["inicio"] >= ahora and not c.get("retenida"))
        if repo and c["estado"] == "en_atencion":
            c["monto"] = _monto(repo, c)
        c["estado_texto"] = ESTADOS.get(c["estado"], c["estado"])
        c["imagen"] = servicios.get(c["servicio_id"], "")
        c["duracion"] = int((c["fin"] - c["inicio"]).total_seconds() // 60)
    return citas


def _imagenes(repo):
    return {s["id"]: s["imagen"] for s in repo.servicios()}


def _estado_barbero(repo, b):
    estado, info = repo.disponibilidad(b["id"])
    if estado == "ocupado":
        texto = f"Atendiendo a {info['cliente']} · {info['servicio']}"
    elif estado == "pausa":
        texto = "No recibe atenciones sin cita."
    elif info["proxima"]:
        texto = f"Libre {info['minutos']} min · próxima cita {info['proxima']:%H:%M}"
    else:
        texto = "Sin más citas hoy · libre el resto de la jornada"
    etiqueta = {"ocupado": "Ocupado", "pausa": "En pausa", "disponible": "Disponible"}[estado]
    if estado == "ocupado":
        info["monto"] = _monto(repo, info)
    return {"estado": estado, "etiqueta": etiqueta, "texto": texto, "info": info, "barbero": b}


def _metodos(repo):
    return repo.metodos_pago()


# ====================================================================== Mi agenda
@rol_requerido("barbero")
def agenda(request):
    repo = obtener_repositorio()
    b = _mi_barbero(request, repo)
    fecha = _fecha(request.GET.get("fecha"), repo)
    citas = sorted((c for c in repo.citas(barbero_usuario_id=request.usuario["id"], fecha=fecha) if c["estado"] != "cancelada"),
                   key=lambda c: c["inicio"])
    _decorar(citas, _imagenes(repo), repo)
    n = lambda *e: sum(c["estado"] in e for c in citas)
    _, h_ini, h_fin = repo.horario_crudo(b["id"])
    ini = datetime.combine(fecha, datetime.strptime(h_ini, "%H:%M").time())
    fin = datetime.combine(fecha, datetime.strptime(h_fin, "%H:%M").time())
    if citas:
        ini = min(ini, datetime.combine(fecha, citas[0]["inicio"].time())).replace(minute=0)
    filas, t = [], ini
    while t < fin:
        c = next((x for x in citas if x["inicio"] <= t < x["fin"]), None)
        if c and c["inicio"] == t:
            filas.append({"hora": t, "cita": c, "alto": max(1, c["duracion"] // 30)})
        elif not c:
            filas.append({"hora": t, "cita": None})
        t += timedelta(minutes=30)
    contexto = {**_nav(fecha, repo), "citas": citas, "filas": filas, "h_ini": h_ini, "h_fin": h_fin,
                "kpi_total": len(citas), "kpi_pend": n(*ABIERTAS), "kpi_curso": n("en_atencion"), "kpi_hechas": n("atendida"),
                "kpi_aus": n("ausente"), "estado_barbero": _estado_barbero(repo, b), "horario": repo.horario_barbero(b["id"]),
                "metodos": _metodos(repo)}
    return render_panel(request, "barbero/agenda.html", contexto, "agenda")


@rol_requerido("barbero")
@require_POST
def pausa(request):
    repo = obtener_repositorio()
    b = _mi_barbero(request, repo)
    if repo.disponibilidad(b["id"])[0] == "ocupado":
        messages.error(request, "Termine la atención en curso antes de pausar.")
    else:
        repo.cambiar_pausa(b["id"])
    return _volver(request, "/barbero/agenda/")


# ====================================================================== Registro de asistencia
@rol_requerido("barbero")
def asistencia(request):
    repo = obtener_repositorio()
    fecha = _fecha(request.GET.get("fecha"), repo)
    citas = _decorar(sorted(repo.citas(barbero_usuario_id=request.usuario["id"], fecha=fecha), key=lambda c: c["inicio"]), _imagenes(repo), repo)
    grupos = [("Por atender", "reloj", [c for c in citas if c["estado"] in ABIERTAS]),
              ("En atención", "tijeras", [c for c in citas if c["estado"] == "en_atencion"]),
              ("Registradas", "ok", [c for c in citas if c["estado"] in ("atendida", "ausente", "cancelada")])]
    contexto = {**_nav(fecha, repo), "grupos": grupos, "citas": citas, "ausencias": sum(c["estado"] == "ausente" for c in citas),
                "metodos": _metodos(repo)}
    return render_panel(request, "barbero/asistencia.html", contexto, "asistencia")


@rol_requerido("barbero")
@require_POST
def registrar(request, cita_id, accion):
    if accion not in ACCIONES:
        messages.error(request, "Acción no válida.")
        return _volver(request, "/barbero/asistencia/")
    repo = obtener_repositorio()
    try:
        repo.registrar_asistencia(cita_id, accion, request.usuario)
    except ErrorNegocio as e:
        messages.error(request, str(e))
    else:
        messages.success(request, ACCIONES[accion])
    return _volver(request, "/barbero/asistencia/")


@rol_requerido("barbero")
@require_POST
def cobrar(request, cita_id):
    """Terminar y cobrar: sp_cobrar_cita cierra la atención como «atendida»."""
    repo = obtener_repositorio()
    cita = repo.cita(cita_id)
    metodo = request.POST.get("metodo", "")
    pagada = bool(cita) and cita.get("pago_estado") == "aprobado"
    if not pagada and metodo not in _metodos(repo):
        messages.error(request, "Elija un método de pago.")
        return _volver(request, "/barbero/asistencia/")
    try:
        repo.registrar_asistencia(cita_id, "terminar", request.usuario, metodo or "Efectivo")
    except ErrorNegocio as e:
        messages.error(request, str(e))
    else:
        messages.success(request, "Atención cerrada (ya estaba pagada en línea)." if pagada else f"Cobro registrado · {metodo}.")
    return _volver(request, "/barbero/asistencia/")


# ====================================================================== Cita rápida (opción B)
@rol_requerido("barbero")
def cita_rapida(request):
    repo = obtener_repositorio()
    b = _mi_barbero(request, repo)
    est = _estado_barbero(repo, b)
    if request.method == "POST":
        return _guardar_rapida(request, repo, b, est)
    hoy = [c for c in repo.citas(barbero_usuario_id=request.usuario["id"], fecha=repo.ahora.date()) if c.get("origen") == "sin_cita"]
    _decorar(hoy, _imagenes(repo))
    libres = est["info"]["minutos"] if est["estado"] == "disponible" else None
    servicios = [dict(s, cabe=libres is None or s["duracion_min"] <= libres) for s in repo.servicios(solo_activos=True)]
    contexto = {"estado_barbero": est, "hoy": hoy, "servicios": servicios, "libres": libres, "metodos": _metodos(repo),
                "ahora": repo.ahora, "barbero": b}
    return render_panel(request, "barbero/cita_rapida.html", contexto, "atencion-sin-cita")


def _guardar_rapida(request, repo, b, est):
    if est["estado"] != "disponible":
        messages.error(request, "Está ocupado o en pausa: no puede recibir otra atención sin cita ahora.")
        return redirect("barbero:cita_rapida")
    sid = _entero(request.POST.get("servicio"))
    s = repo.servicio(sid) if sid else None
    if not s or not s["activo"]:
        messages.error(request, "Elija el servicio que va a realizar.")
        return redirect("barbero:cita_rapida")
    datos = {"servicio_id": s["id"], "barbero_id": b["id"], "precio": s["precio"]}
    cid = _entero(request.POST.get("cliente"))
    if cid:
        datos["cliente_id"] = cid
    else:
        datos.update(nombre=request.POST.get("nombre", "").strip(), telefono=request.POST.get("telefono", "").strip())
    try:
        r = repo.registrar_sin_cita(datos, request.usuario)
    except ErrorNegocio as e:
        messages.error(request, str(e))
        return redirect("barbero:cita_rapida")
    if r["cita"]:
        messages.success(request, "Atención registrada en su agenda.")
    else:
        messages.info(request, "No tiene un hueco inmediato: el cliente quedó en la cola de turnos.")
    return redirect("barbero:cita_rapida")


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


@rol_requerido("barbero")
@require_GET
def buscar_clientes(request):
    repo = obtener_repositorio()
    return JsonResponse({"clientes": [{"id": c["id"], "nombre": c["nombre"], "telefono": c["telefono"]}
                                      for c in repo.buscar_clientes(request.GET.get("q", ""))]})


# ====================================================================== Mis citas
@rol_requerido("barbero")
def mis_citas(request):
    repo = obtener_repositorio()
    todas = repo.citas(barbero_usuario_id=request.usuario["id"])
    ahora, hoy = repo.ahora, repo.ahora.date()
    futuras = sorted((c for c in todas if c["inicio"] >= ahora), key=lambda c: c["inicio"])
    pasadas = sorted((c for c in todas if c["inicio"] < ahora), key=lambda c: c["inicio"], reverse=True)
    todas = _decorar(futuras + pasadas, _imagenes(repo), repo)
    fecha = _fecha(request.GET.get("fecha"), repo, False)
    grupo = request.GET.get("g", "todas")
    q = request.GET.get("q", "").strip().lower()
    base = [c for c in todas if (not fecha or c["inicio"].date() == fecha) and (not q or q in f"{c['cliente']} {c['servicio']}".lower())]
    chips = [(k, nombre, len(base) if e is None else sum(c["estado"] in e for c in base)) for k, nombre, e in GRUPOS]
    elegido = dict((k, e) for k, _, e in GRUPOS).get(grupo)
    if grupo not in dict((k, 0) for k, _, _ in GRUPOS):
        grupo, elegido = "todas", None
    filas = [c for c in base if elegido is None or c["estado"] in elegido]
    for c in filas:
        c["hoy"] = c["inicio"].date() == hoy
        c["acciones"] = c["hoy"] and c["estado"] in ABIERTAS + ("en_atencion",)
    n = lambda *e: sum(c["estado"] in e for c in todas)
    contexto = {"citas": filas, "chips": chips, "grupo": grupo, "fecha": fecha, "q": request.GET.get("q", ""), "metodos": _metodos(repo),
                "kpi_hoy": sum(c["inicio"].date() == hoy for c in todas), "kpi_pend": n("pendiente"),
                "kpi_conf": n("confirmada", "en_espera", "en_atencion"), "kpi_hechas": n("atendida"),
                "kpi_nota": f"{n('ausente')} ausentes · {n('cancelada')} canceladas"}
    return render_panel(request, "barbero/mis_citas.html", contexto, "mis-citas")


# ====================================================================== Mis clientes
@rol_requerido("barbero")
def mis_clientes(request):
    repo = obtener_repositorio()
    ahora = repo.ahora
    res = {}
    for c in _decorar(repo.citas(barbero_usuario_id=request.usuario["id"]), _imagenes(repo)):
        d = res.setdefault(c["cliente_id"], {"nombre": c["cliente"], "telefono": c["telefono"], "citas": []})
        d["citas"].append(c)
    for d in res.values():
        d["visitas"] = [c for c in d["citas"] if c["estado"] == "atendida"]
        d["proxima"] = min((c for c in d["citas"] if c["inicio"] >= ahora and c["estado"] in ABIERTAS), key=lambda c: c["inicio"], default=None)
        d["ultima"] = max(d["visitas"], key=lambda c: c["inicio"], default=None)
        d["citas"].sort(key=lambda c: c["inicio"], reverse=True)
    lista = sorted(res.values(), key=lambda d: (d["proxima"] is None, d["nombre"]))
    contexto = {"clientes": lista, "n_clientes": len(lista), "n_proxima": sum(1 for d in lista if d["proxima"]),
                "n_frecuentes": sum(1 for d in lista if len(d["visitas"]) >= 2), "n_visitas": sum(len(d["visitas"]) for d in lista)}
    return render_panel(request, "barbero/clientes.html", contexto, "mis-clientes")


# ====================================================================== Historial
CERRADAS = ("atendida", "ausente", "cancelada")


@rol_requerido("barbero")
def historial(request):
    repo = obtener_repositorio()
    ahora = repo.ahora
    cerradas = _decorar([c for c in repo.citas(barbero_usuario_id=request.usuario["id"]) if c["estado"] in CERRADAS], _imagenes(repo))
    estado = request.GET.get("e", "todas")
    periodo = request.GET.get("p", "todo")
    q = request.GET.get("q", "").strip().lower()
    if estado not in ("todas",) + CERRADAS:
        estado = "todas"
    if periodo not in ("7", "30", "todo"):
        periodo = "todo"
    desde = None if periodo == "todo" else ahora - timedelta(days=int(periodo))
    vis = sorted((c for c in cerradas if (estado == "todas" or c["estado"] == estado) and (not desde or c["inicio"] >= desde)
                  and (not q or q in f"{c['cliente']} {c['servicio']}".lower())), key=lambda c: c["inicio"], reverse=True)
    grupos = {}
    for c in vis:
        grupos.setdefault(c["inicio"].date(), []).append(c)
    bloques = [{"titulo": f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}", "anio": d.year, "citas": l} for d, l in grupos.items()]
    hechas = [c for c in cerradas if c["estado"] == "atendida"]
    cuenta = {}
    for c in hechas:
        cuenta[c["servicio"]] = cuenta.get(c["servicio"], 0) + 1
    tope = max(cuenta.values(), default=1)
    servicios = [{"nombre": k, "n": v, "pct": round(100 * v / tope)} for k, v in sorted(cuenta.items(), key=lambda x: -x[1])]
    n = lambda e: sum(c["estado"] == e for c in cerradas)
    ultima = max(hechas, key=lambda c: c["inicio"], default=None)
    contexto = {"bloques": bloques, "servicios": servicios, "ultima": ultima, "estado": estado, "periodo": periodo, "q": request.GET.get("q", ""),
                "estados": [("todas", "Todas"), ("atendida", "Completadas"), ("ausente", "Ausentes"), ("cancelada", "Canceladas")],
                "periodos": [("7", "Últimos 7 días"), ("30", "Últimos 30 días"), ("todo", "Todo")],
                "k_hechas": n("atendida"), "k_aus": n("ausente"), "k_canc": n("cancelada"),
                "tasa": round(100 * n("atendida") / len(cerradas)) if cerradas else 0, "k_clientes": len({c["cliente_id"] for c in cerradas})}
    return render_panel(request, "barbero/historial.html", contexto, "historial")
