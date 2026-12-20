"""Configuración y perfil (los tres roles). Secciones comunes: datos personales y seguridad; por rol: preferencias (cliente) y
perfil profesional / horario (barbero). Todo dato pasa por servicios/repositorio_pg.py."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.shortcuts import redirect

from servicios import almacenamiento
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .imagenes import guardar_imagen
from .decoradores import rol_requerido
from .panel import render_panel

SECCIONES = {
    "cliente": [("datos", "Datos personales"), ("preferencias", "Preferencias"), ("seguridad", "Seguridad")],
    "barbero": [("datos", "Datos personales"), ("profesional", "Perfil profesional"), ("horario", "Mi horario"), ("caja", "Mi caja"), ("seguridad", "Seguridad")],
    "administrador": [("datos", "Datos personales"), ("barberia", "Barbería"), ("parametros", "Parámetros"), ("avisos", "Notificaciones"), ("seguridad", "Seguridad")],
}
SUBTITULO = {"cliente": "Sus datos, su foto, sus preferencias de reserva y su acceso.",
             "barbero": "Su foto y perfil profesional que ven los clientes, su horario y su acceso.",
             "administrador": "Su cuenta de administración, datos de la barbería y avisos del sistema."}


AVISOS_ADMIN = [("reservas", "Nuevas reservas", "Cada vez que un cliente reserva.", True),
                ("reembolsos", "Reembolsos pendientes", "Solicitudes por revisar.", True),
                ("stock", "Stock bajo", "Productos con pocas existencias o agotados.", True),
                ("caja", "Resumen diario de caja", "Al cerrar la caja del día.", False)]


def _guardar_foto(archivo, usuario_id):
    return guardar_imagen(archivo, "perfiles", f"u{usuario_id}")


def _barbero_de(repo, usuario):
    return next((b for b in repo.barberos() if b["usuario_id"] == usuario["id"]), None)


@rol_requerido("cliente", "barbero", "administrador")
def perfil(request, rol):
    u = request.usuario
    if rol != u["rol"]:
        return redirect("acceso:modulo", rol=u["rol"], modulo="perfil")
    repo = obtener_repositorio()
    secciones = SECCIONES[rol]
    seccion = request.GET.get("s") if request.GET.get("s") in dict(secciones) else "datos"
    if request.method == "POST":
        return _accion(request, repo, u, seccion)
    foto = almacenamiento.foto_privada(repo.foto_usuario(u["id"]), u["id"])
    barbero = _barbero_de(repo, u) if rol == "barbero" else None
    if rol == "cliente":
        mis = repo.citas(cliente_id=u["id"])
        cifras = [("Citas", len(mis)), ("Visitas", sum(c["estado"] == "atendida" for c in mis)), ("Pagos", sum(c["estado_pago"] == "pagado" for c in mis))]
    elif rol == "barbero":
        suyas = repo.citas(barbero_usuario_id=u["id"])
        cifras = [("Atenciones", sum(c["estado"] == "atendida" for c in suyas)), ("Clientes", len({c["cliente_id"] for c in suyas})),
                  ("Hoy", sum(c["inicio"].date() == repo.ahora.date() for c in suyas))]
    else:
        cifras = [("Barberos", len(repo.barberos())), ("Servicios", len(repo.servicios())), ("Catálogos", len(repo.categorias()))]
    ctx = {"secciones": secciones, "seccion": seccion, "subtitulo": SUBTITULO[rol], "foto": foto, "cifras": cifras, "barbero": barbero}
    if seccion == "datos" and rol == "cliente":
        ctx["domicilio"] = next((d for d in repo.domicilios(u["id"]) if d["es_principal"]), None)
    if seccion == "preferencias":
        ctx["prefs"] = repo.preferencias(u["id"])
        ctx["barberos"] = repo.barberos(solo_activos=True)
    if seccion == "profesional" and barbero:
        ctx["servicios_nombres"] = [s["nombre"] for s in repo.servicios(solo_activos=True)]
    if seccion == "horario" and barbero:
        estado, _ = repo.disponibilidad(barbero["id"])
        ctx["horario"] = repo.horario_barbero(barbero["id"])
        ctx["recibe"] = estado != "pausa"
    if seccion == "caja" and barbero:
        ctx["caja"] = repo.mi_caja(u)
    if seccion == "barberia" and rol == "administrador":
        ctx["contacto"] = repo.contenido()["contacto"]
    if seccion == "parametros" and rol == "administrador":
        ctx["parametros"] = repo.parametros()
    if seccion == "avisos" and rol == "administrador":
        p = repo.preferencias(u["id"])
        ctx["avisos"] = [(k, n, d, p.get(k, por_defecto)) for k, n, d, por_defecto in AVISOS_ADMIN]
    return render_panel(request, "acceso/perfil.html", ctx, "perfil")


def _monto(texto, campo):
    """Monto en dólares: número finito, no negativo y razonable (hasta 99.999,99)."""
    try:
        v = Decimal((texto or "0").strip().replace(",", ".") or "0")
    except InvalidOperation:
        raise ErrorNegocio(f"{campo}: escriba un número.")
    if not v.is_finite() or v < 0 or v > Decimal("99999.99") or v != v.quantize(Decimal("0.01")):
        raise ErrorNegocio(f"{campo}: escriba un monto entre 0 y 99999,99 con hasta 2 decimales.")
    return float(v)


def _accion(request, repo, u, seccion):
    accion = request.POST.get("accion")
    destino = f"{request.path}?s={seccion}"
    try:
        if accion == "datos":
            repo.actualizar_perfil(u["id"], request.POST.get("nombre", ""), request.POST.get("telefono", "").strip())
            messages.success(request, "Perfil actualizado.")
        elif accion == "clave":
            nueva = request.POST.get("nueva", "")
            if nueva != request.POST.get("repetir", ""):
                raise ErrorNegocio("Las contraseñas nuevas no coinciden.")
            repo.cambiar_clave(u["id"], request.POST.get("actual", ""), nueva)
            messages.success(request, "Contraseña actualizada.")
        elif accion == "foto":
            archivo = request.FILES.get("foto")
            if not archivo:
                raise ErrorNegocio("Elija una imagen.")
            repo.actualizar_foto(u["id"], _guardar_foto(archivo, u["id"]), u)
            messages.success(request, "Fotografía actualizada.")
            destino = request.path + "?s=datos"
        elif accion == "preferencias" and u["rol"] == "cliente":
            prefs = repo.preferencias(u["id"])
            barbero = request.POST.get("barbero")
            validos = {str(b["id"]) for b in repo.barberos(solo_activos=True)}
            prefs.update(recordatorio="recordatorio" in request.POST, correo="correo" in request.POST, promociones="promociones" in request.POST,
                         barbero=int(barbero) if barbero in validos else None)
            repo.guardar_preferencias(u["id"], prefs)
            messages.success(request, "Preferencias guardadas.")
        elif accion == "parametro" and u["rol"] == "administrador":
            clave = request.POST.get("clave", "")
            actual = next((p for p in repo.parametros() if p["clave"] == clave), None)
            if not actual:
                raise ErrorNegocio("Parámetro no válido.")
            valor = request.POST.get("valor", "").strip()
            if not valor:
                raise ErrorNegocio("Escriba un valor.")
            if actual["valor"].strip().replace(".", "", 1).isdigit() and not valor.replace(".", "", 1).isdigit():
                raise ErrorNegocio("Este parámetro debe ser un número (por ejemplo 10).")
            repo.actualizar_parametro(clave, valor, u)
            messages.success(request, "Parámetro actualizado (queda en auditoría).")
        elif accion == "avisos" and u["rol"] == "administrador":
            prefs = repo.preferencias(u["id"])
            for k, _, _, _ in AVISOS_ADMIN:
                prefs[k] = k in request.POST
            repo.guardar_preferencias(u["id"], prefs)
            messages.success(request, "Notificaciones guardadas.")
        elif accion == "profesional" and u["rol"] == "barbero":
            repo.actualizar_especialidad(u, request.POST.get("especialidad", ""))
            messages.success(request, "Perfil profesional actualizado.")
        elif accion == "abrir_caja" and u["rol"] == "barbero":
            repo.abrir_mi_caja(u, _monto(request.POST.get("saldo"), "Saldo inicial"))
            messages.success(request, "Caja abierta.")
        elif accion == "cerrar_caja" and u["rol"] == "barbero":
            caja = repo.mi_caja(u)
            if not caja:
                raise ErrorNegocio("No tiene una caja abierta.")
            conteo = [{"id_metodo_pago": mid, "monto_contado": _monto(request.POST.get(f"m_{mid}"), nombre),
                       "justificacion": request.POST.get(f"j_{mid}", "").strip()[:300]} for mid, nombre in caja["metodos"]]
            r = repo.cerrar_mi_caja(u, conteo)
            messages.success(request, "Caja cerrada sin diferencias." if r["estado"] == "sin_diferencia"
                             else f"Caja cerrada con diferencia de {r['diferencia']:+.2f}: queda para revisión del administrador.")
        elif accion == "pausa" and u["rol"] == "barbero":
            b = _barbero_de(repo, u)
            estado, _ = repo.disponibilidad(b["id"])
            if (estado != "pausa") != ("recibe" in request.POST):
                repo.cambiar_pausa(b["id"])
            messages.success(request, "Disponibilidad actualizada.")
    except ErrorNegocio as e:
        messages.error(request, str(e))
    return redirect(destino)
