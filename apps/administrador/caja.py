"""Administrador · Cobros y caja, y Reembolsos (antes CobrosCaja y Reembolsos de app/web/gestion.py)."""
from django.contrib import messages
from django.views.decorators.http import require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from apps.barbero.views import _decorar, _imagenes, _monto
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .comun import aplicar

from apps.acceso.templatetags.ui import dinero as _d

ESTADO_REEMBOLSO = {"pendiente": "Pendiente", "aprobado": "Aprobado", "rechazado": "Rechazado", "ejecutado": "Ejecutado"}


@rol_requerido("administrador")
def cobros(request):
    repo = obtener_repositorio()
    citas = repo.citas()
    pagadas = [c for c in citas if c["estado_pago"] == "pagado"]
    pend = [c for c in citas if c["estado"] in ("en_espera", "en_atencion")]
    arqueos = repo.arqueos_pendientes()
    total = sum(c["precio_cobrado"] or 0 for c in pagadas)
    pestana = request.GET.get("t", "historial")
    if pestana not in ("historial", "pendientes", "arqueos"):
        pestana = "historial"
    q = request.GET.get("q", "").strip().lower()
    metodos = repo.metodos_pago() + repo.metodos_pago(en_linea=True)
    m = request.GET.get("m", "todos")
    if m not in metodos:
        m = "todos"
    coincide = lambda c: not q or q in f"{c['cliente']} {c['barbero']} {c['servicio']}".lower()
    hist = [c for c in sorted(pagadas, key=lambda c: c["inicio"], reverse=True) if coincide(c) and m in ("todos", c["metodo"])]
    pendientes = _decorar([c for c in pend if coincide(c)], _imagenes(repo))
    for c in pendientes:
        c["monto"] = _monto(repo, c)
    datos = repo.ingresos_semana()
    tope = max(v for _, v in datos) or 1
    barras = [dict(dia=d, valor=v, alto=max(4, round(150 * v / tope)), hoy=d == "Hoy") for d, v in datos]
    por_metodo = []
    for nombre in metodos:
        v = sum(c["precio_cobrado"] or 0 for c in pagadas if c["metodo"] == nombre)
        por_metodo.append(dict(nombre=nombre, valor=v, pct=round(v / total * 100) if total else 0))
    contexto = {"pestana": pestana, "q": request.GET.get("q", ""), "m": m, "metodos": metodos, "historial": hist, "pendientes": pendientes, "arqueos": arqueos,
                "k_total": total, "k_n": len(pagadas), "k_pend": len(pend), "k_nota_pend": f"{_d(sum(c['precio'] or 0 for c in pend))} por cobrar",
                "k_ticket": total / len(pagadas) if pagadas else 0, "barras": barras, "k_semana": sum(v for _, v in datos), "por_metodo": por_metodo,
                "caja": repo.caja(), "metodos_mostrador": repo.metodos_pago()}
    return render_panel(request, "administrador/cobros.html", contexto, "control-cobros")


@rol_requerido("administrador")
@require_POST
def cobrar(request, cita_id):
    repo = obtener_repositorio()
    metodo = request.POST.get("metodo", "")
    cita = repo.cita(cita_id)

    def hacer():
        pagada = bool(cita) and cita.get("pago_estado") == "aprobado"
        if not pagada and metodo not in repo.metodos_pago():
            raise ErrorNegocio("Elija un método de pago.")
        repo.registrar_cobro(cita_id, metodo or "Efectivo", request.usuario)
        messages.success(request, "Atención cerrada (ya estaba pagada en línea)." if pagada else f"Cobro registrado · {metodo}.")
    return aplicar(request, hacer, "", "/administrador/control-cobros/")


@rol_requerido("administrador")
@require_POST
def abrir_caja(request):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.cerrar_caja(request.usuario), "Caja general abierta.", "/administrador/control-cobros/")


@rol_requerido("administrador")
@require_POST
def arqueo(request, aid, resultado):
    repo = obtener_repositorio()

    def hacer():
        if resultado not in ("justificado", "ajustado"):
            raise ErrorNegocio("Resultado de revisión no válido.")
        repo.revisar_arqueo(aid, resultado, request.usuario)
        messages.success(request, f"Arqueo marcado como {resultado}.")
    return aplicar(request, hacer, "", "/administrador/control-cobros/?t=arqueos")


# ====================================================================== Reembolsos
@rol_requerido("administrador")
def reembolsos(request):
    repo = obtener_repositorio()
    todos = repo.reembolsos()
    n = lambda e: [r for r in todos if r["estado"] == e]
    f = request.GET.get("e", "pendiente")
    if f != "todos" and f not in ESTADO_REEMBOLSO:
        f = "pendiente"
    q = request.GET.get("q", "").strip().lower()
    lista = [dict(r, estado_texto=ESTADO_REEMBOLSO[r["estado"]]) for r in todos
             if (f == "todos" or r["estado"] == f) and (not q or q in f"{r['cliente']} {r['servicio']}".lower())]
    chips = [("todos", "Todas", len(todos))] + [(k, v + "s", len(n(k))) for k, v in ESTADO_REEMBOLSO.items()]
    contexto = {"reembolsos": lista, "chips": chips, "e": f, "q": request.GET.get("q", ""),
                "k_pend": len(n("pendiente")), "k_nota_pend": f"{_d(sum(r['valor'] for r in n('pendiente')))} en revisión", "k_apr": len(n("aprobado")),
                "k_rech": len(n("rechazado")), "k_total": sum(r["valor"] for r in n("ejecutado")), "k_nota_ejec": f"{len(n('ejecutado'))} ejecutadas"}
    return render_panel(request, "administrador/reembolsos.html", contexto, "reembolsos")


@rol_requerido("administrador")
@require_POST
def reembolso_resolver(request, rid):
    repo = obtener_repositorio()
    estado = "aprobado" if request.POST.get("decision") == "aprobar" else "rechazado"
    if request.POST.get("decision") not in ("aprobar", "rechazar"):
        messages.error(request, "Decisión no válida.")
        return aplicar(request, lambda: None, "", "/administrador/reembolsos/")
    resp = request.POST.get("respuesta", "").strip()
    if resp and len(resp) < 5:
        messages.error(request, "El motivo de la resolución debe tener al menos 5 caracteres.")
        return aplicar(request, lambda: None, "", "/administrador/reembolsos/")
    return aplicar(request, lambda: repo.resolver_reembolso(rid, estado, resp, request.usuario),
                   "Reembolso aprobado." if estado == "aprobado" else "Solicitud rechazada.", "/administrador/reembolsos/")


@rol_requerido("administrador")
@require_POST
def reembolso_ejecutar(request, rid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.ejecutar_reembolso(rid, request.usuario),
                   "Devolución ejecutada: salió de caja y el pago quedó devuelto.", "/administrador/reembolsos/")
