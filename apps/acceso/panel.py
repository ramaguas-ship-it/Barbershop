"""Marco del panel interno (barra superior, áreas, talonario). Reúne lo que necesita templates/panel/base_panel.html."""
from django.shortcuts import render

from servicios.repositorio import obtener_repositorio

from .menus import ACCION_ROL, INICIO_ROL, MENUS, MESES, SUBTITULO_ROL, url_modulo


def _avisos(repo, usuario):
    """Contadores en las pestañas: lo que requiere atención sin entrar a cada módulo."""
    rol = usuario["rol"]
    if rol == "administrador":
        return {"agenda": sum(c["estado"] == "pendiente" for c in repo.citas()),
                "caja": sum(x["estado"] == "pendiente" for x in repo.reembolsos()),
                "almacen": sum(p["estado"] != "disponible" for p in repo.productos())}
    if rol == "barbero":
        hoy = repo.ahora.date()
        return {"jornada": sum(c["estado"] in ("pendiente", "confirmada", "en_espera")
                               for c in repo.citas(barbero_usuario_id=usuario["id"], fecha=hoy))}
    citas = repo.citas(cliente_id=usuario["id"])
    return {"pagos": sum(c["estado_pago"] != "pagado" and c["estado"] not in ("cancelada", "ausente") for c in citas),
            "reservas": sum(c["estado"] == "pendiente" for c in citas)}


def contexto_panel(request, modulo):
    usuario, repo = request.usuario, obtener_repositorio()
    rol = usuario["rol"]
    avisos = _avisos(repo, usuario)
    activo = "mis-citas" if modulo == "reprogramar" else modulo
    tabs, subnav, area_activa, todas = [], [], None, []
    for clave, nombre, icono, mods in MENUS[rol]:
        mods_ctx = [dict(clave=k, nombre=n, icono=i, url=url_modulo(rol, k), activo=k == activo) for k, n, i in mods]
        todas.append(dict(clave=clave, nombre=nombre, modulos=mods_ctx))
        es_activa = any(m["activo"] for m in mods_ctx)
        if es_activa:
            area_activa = dict(clave=clave, nombre=nombre, icono=icono)
            subnav = mods_ctx
        if clave != "cuenta":
            tabs.append(dict(clave=clave, nombre=nombre, icono=icono, url=mods_ctx[0]["url"], activa=es_activa, avisos=avisos.get(clave, 0)))
    accion = ACCION_ROL[rol]
    hoy = repo.ahora
    return {
        "rol": rol, "rol_texto": rol.capitalize(), "subtitulo_rol": SUBTITULO_ROL[rol],
        "inicio_url": url_modulo(rol, INICIO_ROL[rol]),
        "tabs": tabs, "subnav": subnav, "area_activa": area_activa, "todas_areas": todas,
        "eyebrow": area_activa["nombre"] if area_activa and area_activa["clave"] != "inicio" else "",
        "fecha_hoy": f"{hoy.day} {MESES[hoy.month - 1]}",
        "accion": dict(nombre=accion[0], url=url_modulo(rol, accion[1]), icono=accion[2]) if accion else None,
        "menu_ancho": rol != "administrador",
    }


def render_panel(request, plantilla, contexto, modulo):
    return render(request, plantilla, {**contexto_panel(request, modulo), **contexto})
