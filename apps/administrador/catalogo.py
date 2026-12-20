"""Administrador · Servicios, Cortes y tintes (catálogo) y Barberos (antes app/web/admin.py)."""
import json

from django.contrib import messages
from django.views.decorators.http import require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .comun import aplicar, decimal, entero, imagen_subida

ICONOS_CAT = {"clasicos": "tijeras", "barba": "cara", "infantil": "usuario", "tintes": "etiqueta"}
HORAS = [f"{h:02d}:00" for h in range(6, 23)]
DIAS = [(1, "Lun"), (2, "Mar"), (3, "Mié"), (4, "Jue"), (5, "Vie"), (6, "Sáb"), (7, "Dom")]


def _json(filas):
    """Valores de cada registro para rellenar el formulario de edición (atributo data-valores)."""
    for f in filas:
        f["valores_json"] = json.dumps(f["valores"], ensure_ascii=False)


# ====================================================================== Servicios
@rol_requerido("administrador")
def servicios(request):
    repo = obtener_repositorio()
    todos = repo.servicios()
    n = len(todos) or 1
    cats = dict(repo.categorias())
    for s in todos:
        s["catalogo"] = cats.get(s["categoria"])
        s["n_estilos"] = len(repo.estilos(s["categoria"])) if s["categoria"] else 0
        s["valores"] = {"id": s["id"], "nombre": s["nombre"], "duracion_min": s["duracion_min"], "precio": f"{s['precio']:.2f}",
                        "descripcion": s["descripcion"], "con_catalogo": bool(s["categoria"]), "modo": "existente",
                        "categoria": s["categoria"] or "", "imagen_actual": s["imagen"]}
    _json(todos)
    contexto = {"servicios": todos, "categorias": repo.categorias(),
                "k_n": len(todos), "k_act": sum(s["activo"] for s in todos), "k_precio": sum(s["precio"] for s in todos) / n,
                "k_dur": round(sum(s["duracion_min"] for s in todos) / n)}
    return render_panel(request, "administrador/servicios.html", contexto, "servicios")


@rol_requerido("administrador")
@require_POST
def servicio_guardar(request):
    repo = obtener_repositorio()
    sid = entero(request.POST.get("id"))

    def hacer():
        nombre = request.POST.get("nombre", "").strip()
        dur = entero(request.POST.get("duracion_min"))
        if not dur or not 5 <= dur <= 480:
            raise ErrorNegocio("La duración debe estar entre 5 y 480 minutos.")
        precio = decimal(request.POST.get("precio"), "Precio", 0.01)
        actual = repo.servicio(sid) if sid else None
        if sid and not actual:
            raise ErrorNegocio("El servicio no existe.")
        datos = dict(nombre=nombre, duracion_min=dur, precio=precio, descripcion=request.POST.get("descripcion", "").strip()[:300],
                     imagen=imagen_subida(request, "imagen", "servicios", "srv", actual["imagen"] if actual else None) or "catalogo/clasicos/mid_fade.png")
        if request.POST.get("con_catalogo"):
            if request.POST.get("modo") == "nuevo":
                datos["nuevo_catalogo"] = True
                datos["categoria"] = None
            else:
                cat = request.POST.get("categoria")
                if cat not in dict(repo.categorias()):
                    raise ErrorNegocio("Elija un catálogo existente.")
                datos["categoria"] = cat
        else:
            datos["categoria"] = None
        repo.guardar_servicio(datos, sid, request.usuario)
    return aplicar(request, hacer, "Servicio actualizado." if sid else "Servicio registrado.", "/administrador/servicios/")


@rol_requerido("administrador")
@require_POST
def servicio_estado(request, sid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.cambiar_estado_servicio(sid, request.usuario), "Estado del servicio actualizado.", "/administrador/servicios/")


@rol_requerido("administrador")
@require_POST
def servicio_retirar(request, sid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.eliminar_servicio(sid, request.usuario), "Servicio desactivado (la base no borra registros).", "/administrador/servicios/")


# ====================================================================== Cortes y tintes
@rol_requerido("administrador")
def catalogo(request):
    repo = obtener_repositorio()
    cats = repo.categorias()
    todos = repo.estilos()
    cat = request.GET.get("cat", "todas")
    if cat not in dict(cats):
        cat = "todas"
    q = request.GET.get("q", "").strip().lower()
    orden = "recientes" if request.GET.get("o") == "recientes" else "az"
    serv = repo.servicios()
    if q:
        estilos = [e for e in todos if q in f"{e['nombre']} {e['descripcion']}".lower()]
    else:
        estilos = [e for e in todos if cat == "todas" or e["categoria"] == cat]
    estilos.sort(key=(lambda e: e["nombre"].lower()) if orden == "az" else (lambda e: -e["id"]))
    nombres = dict(cats)
    agrupar = bool(q) or cat == "todas"
    grupos = [{"clave": c, "nombre": n, "icono": ICONOS_CAT.get(c, "etiqueta"), "estilos": [e for e in estilos if e["categoria"] == c]} for c, n in cats] if agrupar else []
    grupos = [g for g in grupos if g["estilos"]]
    s_cat = next((x for x in serv if x["categoria"] == cat), None)
    for e in estilos:
        s = next((x for x in serv if x["categoria"] == e["categoria"]), None)
        e["servicio"] = s["nombre"] if s else "—"
        e["precio_final"] = e["precio"] if e["precio"] is not None else (s["precio"] if s else None)
        e["cat_nombre"] = nombres.get(e["categoria"], "")
        e["valores"] = {"id": e["id"], "nombre": e["nombre"], "descripcion": e["descripcion"], "categoria": e["categoria"], "imagen_actual": e["imagen"]}
    _json(estilos)
    contexto = {"categorias": [dict(clave=c, nombre=n, icono=ICONOS_CAT.get(c, "etiqueta"), n=sum(e["categoria"] == c for e in todos)) for c, n in cats],
                "total": len(todos), "cat": cat, "q": request.GET.get("q", ""), "orden": orden, "estilos": estilos, "grupos": grupos, "agrupar": agrupar,
                "titulo": f"Resultados para «{request.GET.get('q', '').strip()}»" if q else nombres.get(cat, "Todo el catálogo"),
                "servicio_cat": s_cat if not q else None, "cats_form": cats}
    return render_panel(request, "administrador/catalogo.html", contexto, "catalogo")


@rol_requerido("administrador")
@require_POST
def estilo_guardar(request):
    repo = obtener_repositorio()
    eid = entero(request.POST.get("id"))
    cat = request.POST.get("categoria", "")

    def hacer():
        if cat not in dict(repo.categorias()):
            raise ErrorNegocio("Elija la categoría del estilo.")
        actual = repo.estilo(eid) if eid else None
        imagen = imagen_subida(request, "imagen", f"catalogo/{cat}", "est", actual["imagen"] if actual else None)
        repo.guardar_estilo(dict(nombre=request.POST.get("nombre", ""), descripcion=request.POST.get("descripcion", ""), categoria=cat, imagen=imagen),
                            eid, request.usuario)
    return aplicar(request, hacer, "Estilo actualizado." if eid else "Estilo agregado al catálogo.", f"/administrador/catalogo/?cat={cat}")


@rol_requerido("administrador")
@require_POST
def estilo_eliminar(request, eid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.eliminar_estilo(eid, request.usuario), "Estilo eliminado del catálogo.", "/administrador/catalogo/")


# ====================================================================== Barberos
@rol_requerido("administrador")
def barberos(request):
    repo = obtener_repositorio()
    todos = repo.barberos()
    hoy = repo.ahora.date()
    citas_hoy = len([c for c in repo.citas(fecha=hoy) if c["estado"] not in ("cancelada", "ausente")])
    for b in todos:
        dias, ini, fin = repo.horario_crudo(b["id"])
        b["valores"] = {"id": b["id"], "nombre": b["nombre"], "telefono": b["telefono"], "correo": b["correo"], "especialidad": b["especialidad"],
                        "dias": dias, "entrada": ini, "salida": fin, "foto_actual": b["foto"]}
    _json(todos)
    contexto = {"barberos": todos, "horas": HORAS, "dias": DIAS, "k_n": len(todos), "k_act": sum(b["activo"] for b in todos),
                "k_inact": sum(not b["activo"] for b in todos), "k_hoy": citas_hoy}
    return render_panel(request, "administrador/barberos.html", contexto, "barberos")


@rol_requerido("administrador")
@require_POST
def barbero_guardar(request):
    repo = obtener_repositorio()
    bid = entero(request.POST.get("id"))

    def hacer():
        actual = next((b for b in repo.barberos() if b["id"] == bid), None) if bid else None
        if bid and not actual:
            raise ErrorNegocio("El barbero no existe.")
        dias = sorted({d for d in (entero(x) for x in request.POST.getlist("dias")) if d in range(1, 8)})
        entrada, salida = request.POST.get("entrada", ""), request.POST.get("salida", "")
        if dias and (entrada not in HORAS or salida not in HORAS):
            raise ErrorNegocio("Elija la hora de entrada y de salida.")
        foto = imagen_subida(request, "foto", "barberos", "b", actual["foto"] if actual else "barberos/sin_foto.png")
        repo.guardar_barbero(dict(nombre=request.POST.get("nombre", ""), telefono=request.POST.get("telefono", "").strip(),
                                  correo=actual["correo"] if actual else request.POST.get("correo", ""), clave=request.POST.get("clave", ""),
                                  especialidad=request.POST.get("especialidad", ""), foto=foto, horario=(dias, entrada, salida) if dias else None),
                             bid, request.usuario)
    return aplicar(request, hacer, "Barbero actualizado." if bid else "Barbero registrado con acceso al panel.", "/administrador/barberos/")


@rol_requerido("administrador")
@require_POST
def barbero_estado(request, bid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.cambiar_estado_barbero(bid, request.usuario), "Estado del barbero actualizado.", "/administrador/barberos/")


@rol_requerido("administrador")
@require_POST
def barbero_retirar(request, bid):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.eliminar_barbero(bid, request.usuario), "Barbero desactivado (la base no borra registros).", "/administrador/barberos/")
