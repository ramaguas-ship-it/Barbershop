"""Rol cliente. Pantallas migradas: Mis citas, Reservar y Reprogramar (antes app/web/cliente.py)."""
from datetime import datetime, timedelta

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_GET, require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from datos import demo
from servicios.repositorio import ErrorNegocio, obtener_repositorio

ESTADOS = {
    "pendiente": "Pendiente", "confirmada": "Confirmada", "en_espera": "En espera", "en_atencion": "En atención",
    "atendida": "Completada", "ausente": "Ausente", "cancelada": "Cancelada", "reprogramada": "Reprogramada",
    "interrumpida": "Interrumpida",
}
FILTROS_ESTADO = [("pendiente", "Pendientes"), ("confirmada", "Confirmadas"), ("atendida", "Atendidas"), ("cancelada", "Canceladas")]


@rol_requerido("cliente")
def mis_citas(request):
    repo = obtener_repositorio()
    citas = repo.citas(cliente_id=request.usuario["id"])
    ahora = repo.ahora
    futuras = sorted((c for c in citas if c["inicio"] >= ahora and c["estado"] in ("pendiente", "confirmada")), key=lambda c: c["inicio"])
    for c in citas:
        c["estado_texto"] = ESTADOS.get(c["estado"], c["estado"])
    contexto = {
        "citas": citas, "proxima": futuras[0] if futuras else None,
        "pendientes": sum(c["estado"] == "pendiente" for c in citas),
        "atendidas": sum(c["estado"] == "atendida" for c in citas),
        "total_invertido": sum(c["precio_cobrado"] or 0 for c in citas if c["estado_pago"] == "pagado"),
        "filtros_estado": FILTROS_ESTADO, "plazo_horas": demo.PLAZO_HORAS,
    }
    return render_panel(request, "cliente/mis_citas.html", contexto, "mis-citas")


@rol_requerido("cliente")
@require_POST
def cancelar_cita(request, cita_id):
    repo = obtener_repositorio()
    cita = repo.cita(cita_id)
    if not cita or cita["cliente_usuario"] != request.usuario["id"]:
        messages.error(request, "La cita no existe.")
        return redirect("cliente:mis_citas")
    try:
        repo.cancelar(cita_id, request.usuario)
    except ErrorNegocio as e:
        messages.error(request, str(e))
    else:
        messages.success(request, "Cita cancelada. El horario quedó libre.")
    return redirect("cliente:mis_citas")


NOMBRE_CATEGORIA = {"clasicos": "Estilo de corte", "barba": "Estilo de corte y barba", "infantil": "Estilo infantil", "tintes": "Tono de tinte"}


def _fecha(texto, repo):
    """Fecha válida (AAAA-MM-DD) y no anterior a hoy; None si no lo es."""
    try:
        f = datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError:
        return None
    return f if f >= repo.ahora.date() else None


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


@rol_requerido("cliente")
@require_GET
def horarios(request):
    """Horarios libres (JSON) para la reserva y la reprogramación; los consulta con el repositorio."""
    repo = obtener_repositorio()
    barbero, servicio, fecha = _entero(request.GET.get("barbero")), _entero(request.GET.get("servicio")), _fecha(request.GET.get("fecha"), repo)
    if not (barbero and servicio and fecha):
        return JsonResponse({"horas": [], "error": "Elija servicio, barbero y una fecha que no haya pasado."})
    cita = _entero(request.GET.get("cita"))
    return JsonResponse({"horas": repo.horarios_libres(barbero, servicio, fecha, cita)})


@rol_requerido("cliente")
def reservar(request):
    repo = obtener_repositorio()
    servicios = repo.servicios(solo_activos=True)
    barberos = repo.barberos(solo_activos=True)
    previa = request.session.get("reserva") or {}
    if request.method == "POST":
        servicio = next((s for s in servicios if s["id"] == _entero(request.POST.get("servicio"))), None)
        barbero = next((b for b in barberos if b["id"] == _entero(request.POST.get("barbero"))), None)
        fecha, hora = _fecha(request.POST.get("fecha"), repo), request.POST.get("hora", "")
        estilo = repo.estilo(_entero(request.POST.get("estilo"))) if request.POST.get("estilo") else None
        if estilo and (not servicio or estilo["categoria"] != servicio["categoria"]):
            estilo = None
        if not (servicio and barbero and fecha and len(hora) == 5):
            messages.error(request, "Complete servicio, barbero, fecha y hora para reservar.")
            return redirect("cliente:reservar")
        try:
            cid = repo.reservar(request.usuario["id"], barbero["id"], servicio["id"], fecha, hora, estilo["id"] if estilo else None)
        except ErrorNegocio as e:
            messages.error(request, str(e))
            request.session["reserva"] = {"servicio_id": servicio["id"], "barbero_id": barbero["id"], **({"estilo": estilo["id"]} if estilo else {})}
            return redirect("cliente:reservar")
        request.session.pop("reserva", None)
        minutos = repo.retencion_pendiente(cid)
        if minutos is not None:   # fecha de alta demanda con pago obligatorio: horario retenido
            request.session["pago_cita"] = cid
            messages.info(request, f"Fecha de alta demanda: su horario queda retenido {minutos} min. Pague para confirmarlo.")
            return redirect("/cliente/pago-en-linea/")
        messages.success(request, "Reserva registrada. Queda pendiente de confirmación.")
        return redirect("cliente:mis_citas")
    servicio_id = previa.get("servicio_id")
    favorito = repo.preferencias(request.usuario["id"]).get("barbero")
    if favorito not in [b["id"] for b in barberos]:
        favorito = None
    categorias = sorted({s["categoria"] for s in servicios if s["categoria"]})
    contexto = {
        "servicios": servicios, "barberos": barberos,
        "estilos": [dict(e, precio_texto=e["precio"]) for e in repo.estilos()],
        "nombres_categoria": NOMBRE_CATEGORIA, "categorias": categorias,
        "servicio_id": servicio_id, "estilo_id": previa.get("estilo"),
        "barbero_id": previa.get("barbero_id") or favorito,
        "hoy": repo.ahora.date().isoformat(), "plazo_horas": demo.PLAZO_HORAS,
    }
    return render_panel(request, "cliente/reservar.html", contexto, "reservar")


@rol_requerido("cliente")
def reprogramar(request, cita_id):
    repo = obtener_repositorio()
    cita = next((c for c in repo.citas(cliente_id=request.usuario["id"]) if c["id"] == cita_id and c["modificable"]), None)
    if not cita:
        messages.error(request, "La cita ya no se puede modificar.")
        return redirect("cliente:mis_citas")
    if request.method == "POST":
        fecha, hora = _fecha(request.POST.get("fecha"), repo), request.POST.get("hora", "")
        if not (fecha and len(hora) == 5):
            messages.error(request, "Elija una fecha y un horario.")
            return redirect("cliente:reprogramar", cita_id=cita_id)
        try:
            repo.reprogramar(cita_id, fecha, hora, request.usuario)
        except ErrorNegocio as e:
            messages.error(request, str(e))
            return redirect("cliente:reprogramar", cita_id=cita_id)
        messages.success(request, "Cita reprogramada.")
        return redirect("cliente:mis_citas")
    contexto = {"cita": cita, "fecha_inicial": max(cita["inicio"].date(), repo.ahora.date()).isoformat(), "hoy": repo.ahora.date().isoformat()}
    return render_panel(request, "cliente/reprogramar.html", contexto, "reprogramar")


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


@rol_requerido("cliente")
def mis_pagos(request):
    repo = obtener_repositorio()
    citas = [c for c in repo.citas(cliente_id=request.usuario["id"]) if c["estado"] not in ("cancelada", "ausente")]
    pagadas = sorted((c for c in citas if c["estado_pago"] in ("pagado", "devuelto")), key=lambda c: c["inicio"], reverse=True)
    pendientes = sorted((c for c in citas if c["estado_pago"] == "no_pagado" and c["estado"] != "reprogramada"), key=lambda c: c["inicio"])
    filtro = request.GET.get("f") if request.GET.get("f") in ("pagado", "pendiente") else "todos"
    meses = []
    for c in pagadas:
        clave = (c["inicio"].year, c["inicio"].month)
        if not meses or meses[-1]["clave"] != clave:
            meses.append({"clave": clave, "titulo": f"{MESES[clave[1] - 1].capitalize()} {clave[0]}", "total": 0, "citas": []})
        meses[-1]["citas"].append(c)
        meses[-1]["total"] += c["precio_cobrado"] or 0
    contexto = {
        "filtro": filtro, "n_todos": len(citas), "n_pagadas": len(pagadas), "n_pendientes": len(pendientes),
        "total_pagado": sum(c["precio_cobrado"] or 0 for c in pagadas), "por_pagar": sum(c["precio"] or 0 for c in pendientes),
        "ultimo": pagadas[0] if pagadas else None,
        "pendientes": pendientes if filtro in ("todos", "pendiente") else [],
        "meses": meses if filtro in ("todos", "pagado") else [],
    }
    return render_panel(request, "cliente/mis_pagos.html", contexto, "mis-pagos")


def _pendientes_de_pago(repo, usuario):
    """sp_registrar_pago_en_linea solo acepta citas «pendiente» sin pago."""
    return sorted((c for c in repo.citas(cliente_id=usuario["id"]) if c["estado_pago"] == "no_pagado" and c["estado"] == "pendiente"),
                  key=lambda c: c["inicio"])


@rol_requerido("cliente")
def pago_en_linea(request):
    repo = obtener_repositorio()
    pendientes = _pendientes_de_pago(repo, request.usuario)
    if request.method == "POST":
        # Los datos de la tarjeta se validan en el navegador y NO se envían: la pasarela es de prueba y no se guardan.
        cita_id = _entero(request.POST.get("cita"))
        if cita_id not in [c["id"] for c in pendientes]:
            messages.error(request, "Seleccione una de sus citas pendientes de pago.")
            return redirect("cliente:pago_en_linea")
        try:
            repo.pagar_en_linea(cita_id, "En línea", request.usuario)
        except ErrorNegocio as e:
            messages.error(request, str(e))
            return redirect("cliente:pago_en_linea")
        request.session["pago_listo"] = cita_id
        return redirect("cliente:pago_en_linea")
    listo = request.session.pop("pago_listo", None)
    if listo:
        c = next((x for x in repo.citas(cliente_id=request.usuario["id"]) if x["id"] == listo), None)
        if c:
            return render_panel(request, "cliente/pago_listo.html", {"c": c}, "pago-en-linea")
    elegida = _entero(request.GET.get("cita")) or request.session.get("pago_cita")
    lista = []
    for c in pendientes:
        lista.append(dict(c, monto=repo.monto_a_cobrar(c["id"]), minutos=int((c["fin"] - c["inicio"]).total_seconds() // 60),
                          retencion=repo.retencion_pendiente(c["id"]), imagen=(repo.servicio(c["servicio_id"]) or {}).get("imagen")))
    if not any(c["id"] == elegida for c in lista):
        elegida = lista[0]["id"] if lista else None
    return render_panel(request, "cliente/pago_en_linea.html", {"pendientes": lista, "elegida": elegida}, "pago-en-linea")


@rol_requerido("cliente")
def servicios(request):
    return render_panel(request, "cliente/servicios.html", {"servicios": obtener_repositorio().servicios(solo_activos=True)}, "servicios")


@rol_requerido("cliente")
def estilos(request):
    repo = obtener_repositorio()
    cats = repo.categorias()
    todos = repo.estilos()
    servicios_ = repo.servicios(solo_activos=True)
    precio_cat = {}
    for s in servicios_:
        precio_cat.setdefault(s["categoria"], s["precio"])
    return render_panel(request, "cliente/estilos.html", {
        "categorias": [{"clave": c, "nombre": n, "total": sum(e["categoria"] == c for e in todos)} for c, n in cats],
        "estilos": [dict(e, precio_servicio=precio_cat.get(e["categoria"])) for e in todos], "total": len(todos),
    }, "estilos")


@rol_requerido("cliente")
def barberos(request):
    repo = obtener_repositorio()
    hoy = repo.ahora.date()
    try:
        fecha = datetime.strptime(request.GET.get("fecha", ""), "%Y-%m-%d").date()
    except ValueError:
        fecha = hoy
    fecha = max(fecha, hoy)
    servicio = next(iter(repo.servicios(solo_activos=True)), None)
    tarjetas = []
    for b in repo.barberos(solo_activos=True):
        libres = repo.horarios_libres(b["id"], servicio["id"], fecha) if servicio else []
        tarjetas.append(dict(b, libres=libres[:12], mas=max(0, len(libres) - 12), n_libres=len(libres), horario=repo.horario_barbero(b["id"])[:2]))
    return render_panel(request, "cliente/barberos.html", {
        "tarjetas": tarjetas, "fecha": fecha, "hoy": hoy, "es_hoy": fecha == hoy,
        "anterior": (fecha - timedelta(days=1)).isoformat(), "siguiente": (fecha + timedelta(days=1)).isoformat(),
    }, "barberos")


MOTIVOS_REEMBOLSO = ["No pude asistir", "Cobro duplicado", "Servicio no conforme", "Cita cancelada por la barbería"]
ESTADO_REEMBOLSO = {"pendiente": "Pendiente", "aprobado": "Aprobado", "rechazado": "Rechazado", "ejecutado": "Ejecutado"}


@rol_requerido("cliente")
def reembolsos(request):
    repo = obtener_repositorio()
    if request.method == "POST":
        motivo = request.POST.get("motivo", "")
        detalle = request.POST.get("detalle", "").strip()[:200]
        cita_id = _entero(request.POST.get("cita"))
        validas = [c["id"] for c in repo.citas(cliente_id=request.usuario["id"]) if c.get("pago_estado") == "aprobado"]
        if cita_id not in validas or motivo not in MOTIVOS_REEMBOLSO:
            messages.error(request, "Seleccione la cita pagada y el motivo.")
            return redirect("cliente:reembolsos")
        try:
            repo.solicitar_reembolso(request.usuario["id"], cita_id, motivo + (f": {detalle}" if detalle else ""))
        except ErrorNegocio as e:
            messages.error(request, str(e))
        else:
            messages.success(request, "Solicitud enviada. La revisará la administración.")
        return redirect("cliente:reembolsos")
    lista = [dict(r, estado_texto=ESTADO_REEMBOLSO.get(r["estado"], r["estado"])) for r in repo.reembolsos(request.usuario["id"])]
    pagadas = [dict(c, imagen=(repo.servicio(c["servicio_id"]) or {}).get("imagen")) for c in repo.citas(cliente_id=request.usuario["id"])
               if c.get("pago_estado") == "aprobado"][:6]
    return render_panel(request, "cliente/reembolsos.html", {"reembolsos": lista, "pagadas": pagadas, "motivos": MOTIVOS_REEMBOLSO}, "reembolsos")


ALIAS_DOMICILIO = [("Casa", "casa"), ("Trabajo", "agenda"), ("Otro", "pin")]
CAMPOS_DOMICILIO = ("principal", "secundaria", "numero", "barrio", "ciudad", "telefono")


@rol_requerido("cliente")
def domicilio(request):
    repo = obtener_repositorio()
    uid = request.usuario["id"]
    doms = repo.domicilios(uid)
    if request.method == "POST":
        accion = request.POST.get("accion")
        indice = _entero(request.POST.get("indice"))
        if indice is not None and not 0 <= indice < len(doms):
            messages.error(request, "El domicilio no existe.")
            return redirect("cliente:domicilio")
        try:
            if accion == "guardar":
                datos = {k: request.POST.get(k, "").strip()[:60] for k in CAMPOS_DOMICILIO}
                datos["referencia"] = request.POST.get("referencia", "").strip()[:200]
                datos["alias"] = request.POST.get("alias") if request.POST.get("alias") in ("Casa", "Trabajo", "Otro") else "Casa"
                datos["es_principal"] = request.POST.get("es_principal") == "on"
                if datos["telefono"] and not (datos["telefono"].isascii() and datos["telefono"].isdigit() and len(datos["telefono"]) == 10):
                    raise ErrorNegocio("El teléfono de contacto debe tener exactamente 10 dígitos.")
                repo.guardar_domicilio(uid, datos, indice)
                messages.success(request, "Domicilio guardado.")
                if indice is None:
                    indice = len(repo.domicilios(uid)) - 1
                return redirect(f"{request.path}?d={indice}")
            if accion == "principal" and indice is not None:
                repo.guardar_domicilio(uid, dict(doms[indice], es_principal=True), indice)
                messages.success(request, "Domicilio principal actualizado.")
                return redirect(f"{request.path}?d={indice}")
            if accion == "eliminar" and indice is not None:
                repo.eliminar_domicilio(uid, indice)
                messages.success(request, "Domicilio eliminado.")
                return redirect("cliente:domicilio")
        except ErrorNegocio as e:
            messages.error(request, str(e))
            return redirect(f"{request.path}?d={indice}" if indice is not None else f"{request.path}?d=nuevo")
        return redirect("cliente:domicilio")
    sel = request.GET.get("d")
    if sel == "nuevo":
        indice = None
    else:
        indice = _entero(sel)
        if indice is None or not 0 <= indice < len(doms):
            indice = next((k for k, d in enumerate(doms) if d["es_principal"]), 0) if doms else None
    actual = doms[indice] if indice is not None else dict(alias="Casa", principal="", secundaria="", numero="", barrio="", ciudad="", referencia="",
                                                           telefono=request.usuario["telefono"], es_principal=False)
    iconos = dict(ALIAS_DOMICILIO)
    return render_panel(request, "cliente/domicilio.html", {
        "domicilios": [dict(d, indice=k, icono=iconos.get(d["alias"], "pin"), activo=k == indice) for k, d in enumerate(doms)],
        "d": actual, "indice": indice, "alias_opciones": [a for a, _ in ALIAS_DOMICILIO],
    }, "domicilio")
