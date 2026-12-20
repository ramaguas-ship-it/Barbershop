"""Administrador · Citas generales (antes VistaCitas de app/web/gestion.py)."""
from django.contrib import messages
from django.views.decorators.http import require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from apps.barbero.views import GRUPOS, _decorar, _imagenes
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .comun import aplicar, entero, fecha


@rol_requerido("administrador")
def citas(request):
    repo = obtener_repositorio()
    ahora, hoy = repo.ahora, repo.ahora.date()
    todas = repo.citas()
    futuras = sorted((c for c in todas if c["inicio"] >= ahora), key=lambda c: c["inicio"])
    pasadas = sorted((c for c in todas if c["inicio"] < ahora), key=lambda c: c["inicio"], reverse=True)
    todas = _decorar(futuras + pasadas, _imagenes(repo))
    f = fecha(request.GET.get("fecha"))
    grupo = request.GET.get("g", "todas")
    q = request.GET.get("q", "").strip().lower()
    barbero = entero(request.GET.get("b"))
    vista = "tablero" if request.GET.get("v") == "tablero" else "lista"
    base = [c for c in todas if (not f or c["inicio"].date() == f) and (not q or q in f"{c['cliente']} {c['servicio']}".lower())
            and (not barbero or c["barbero_id"] == barbero)]
    chips = [(k, nombre, len(base) if e is None else sum(c["estado"] in e for c in base)) for k, nombre, e in GRUPOS]
    elegido = {k: e for k, _, e in GRUPOS}.get(grupo)
    if grupo not in {k for k, _, _ in GRUPOS}:
        grupo = "todas"
    filas = [c for c in base if elegido is None or c["estado"] in elegido]
    barberos = repo.barberos()
    for c in filas:
        c["abierta"] = c["estado"] in ("pendiente", "confirmada", "en_espera")
        c["foto"] = next((b["foto"] for b in barberos if b["id"] == c["barbero_id"]), "")
    columnas = []
    if vista == "tablero":
        dia = f or hoy
        for b in barberos:
            if barbero and b["id"] != barbero:
                continue
            suyas = sorted((c for c in filas if c["barbero_id"] == b["id"] and c["inicio"].date() == dia), key=lambda c: c["inicio"])
            columnas.append({"barbero": b, "citas": suyas})
    n = lambda *e: sum(c["estado"] in e for c in todas)
    contexto = {"citas": filas, "chips": chips, "grupo": grupo, "fecha": f, "q": request.GET.get("q", ""), "barbero": barbero, "barberos": barberos,
                "vista": vista, "columnas": columnas, "dia": f or hoy,
                "k_hoy": sum(c["inicio"].date() == hoy for c in todas), "k_pend": n("pendiente"), "k_conf": n("confirmada", "en_espera", "en_atencion"),
                "k_hechas": n("atendida"), "k_nota": f"{n('ausente')} ausentes · {n('cancelada')} canceladas"}
    return render_panel(request, "administrador/citas.html", contexto, "citas")


@rol_requerido("administrador")
@require_POST
def cita_accion(request, cita_id, accion):
    repo = obtener_repositorio()
    if accion == "confirmar":
        return aplicar(request, lambda: repo.cambiar_estado(cita_id, "confirmada", request.usuario), "Cita confirmada.", "/administrador/citas/")
    if accion == "cancelar":
        return aplicar(request, lambda: repo.cancelar(cita_id, request.usuario, "Cancelada por la administración"), "Cita cancelada.", "/administrador/citas/")
    messages.error(request, "Acción no válida.")
    return aplicar(request, lambda: None, "", "/administrador/citas/")
