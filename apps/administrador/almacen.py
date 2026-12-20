"""Administrador · Proveedores e Inventario (antes Proveedores e Inventario de app/web/gestion.py)."""
import json

from django.contrib import messages
from django.views.decorators.http import require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from apps.acceso.templatetags.ui import dinero

from .comun import aplicar, decimal, entero

CATEGORIAS = [("cabello", "Cabello"), ("barba", "Barba"), ("styling", "Styling"), ("herramientas", "Herramientas"), ("desechables", "Desechables")]
NOMBRE_CAT = dict(CATEGORIAS)
ESTADOS_STOCK = {"disponible": "Disponible", "bajo": "Pocas existencias", "agotado": "Agotado"}


# ====================================================================== Proveedores
@rol_requerido("administrador")
def proveedores(request):
    repo = obtener_repositorio()
    todos = repo.proveedores()
    f = request.GET.get("e", "todos")
    if f not in ("todos", "activo", "inactivo"):
        f = "todos"
    q = request.GET.get("q", "").strip().lower()
    productos = repo.productos()
    lista = [p for p in todos if (f == "todos" or p["estado"] == f) and (not q or q in f"{p['empresa']} {p['ruc']} {' '.join(p['productos'])}".lower())]
    for p in lista:
        costos = {i: c for i, _, c in p["items"]}
        p["resumen"] = [f"{n}" for _, n, _ in p["items"]]
        p["items_vista"] = p["items"][:4]
        p["mas"] = max(0, len(p["items"]) - 4)
        p["valores_json"] = json.dumps(dict(id=p["id"], empresa=p["empresa"], ruc=p["ruc"], telefono=p["telefono"], correo=p["correo"],
                                            direccion=p["direccion"], estado=p["estado"], prod=[str(i) for i in costos],
                                            **{f"costo_{i}": f"{c:.2f}" for i, c in costos.items()}))
    n = lambda e: sum(p["estado"] == e for p in todos)
    contexto = {"proveedores": lista, "e": f, "q": request.GET.get("q", ""), "productos": productos,
                "chips": [("todos", "Todos", len(todos)), ("activo", "Activos", n("activo")), ("inactivo", "Inactivos", n("inactivo"))],
                "k_n": len(todos), "k_act": n("activo"), "k_inact": n("inactivo"), "k_prod": len({x for p in todos for x in p["productos"]})}
    return render_panel(request, "administrador/proveedores.html", contexto, "proveedores")


@rol_requerido("administrador")
@require_POST
def proveedor_guardar(request):
    repo = obtener_repositorio()
    pid = entero(request.POST.get("id"))

    def hacer():
        ids = {p["id"] for p in repo.productos()}
        items = []
        for raw in request.POST.getlist("prod"):
            i = entero(raw)
            if i not in ids:
                raise ErrorNegocio("Producto no válido.")
            items.append((i, decimal(request.POST.get(f"costo_{i}", "0"), "Costo", 0, 99999)))
        ruc = request.POST.get("ruc", "").strip()
        if not (ruc.isdigit() and len(ruc) == 13):
            raise ErrorNegocio("El RUC debe tener exactamente 13 dígitos.")
        estado = "inactivo" if request.POST.get("estado") == "inactivo" else "activo"
        repo.guardar_proveedor(dict(empresa=request.POST.get("empresa", ""), ruc=ruc, telefono=request.POST.get("telefono", ""),
                                    correo=request.POST.get("correo", ""), direccion=request.POST.get("direccion", ""), estado=estado, items=items),
                               pid, request.usuario)
    return aplicar(request, hacer, "Proveedor guardado.", "/administrador/proveedores/")


# ====================================================================== Inventario
@rol_requerido("administrador")
def inventario(request):
    repo = obtener_repositorio()
    todos = repo.productos()
    f = request.GET.get("e", "todos")
    if f != "todos" and f not in ESTADOS_STOCK:
        f = "todos"
    cat = request.GET.get("c", "todas")
    if cat != "todas" and cat not in NOMBRE_CAT:
        cat = "todas"
    q = request.GET.get("q", "").strip().lower()
    vista = "tabla" if request.GET.get("v") == "tabla" else "tarjetas"
    lista = [p for p in todos if (f == "todos" or p["estado"] == f) and (cat == "todas" or p["categoria"] == cat) and (not q or q in p["nombre"].lower())]
    provs = [x for x in repo.proveedores() if x["estado"] == "activo"]
    for p in lista:
        p["cat_nombre"] = NOMBRE_CAT.get(p["categoria"], p["categoria"])
        p["pct"] = min(100, round(100 * p["cantidad"] / max(1, p["minimo"] * 3)))
        p["valor"] = p["cantidad"] * p["precio"]
        p["valores_json"] = json.dumps(dict(id=p["id"], nombre=p["nombre"], descripcion=p["descripcion"], categoria=p["categoria"], minimo=p["minimo"],
                                            precio=f"{p['precio']:.2f}", costo=f"{p['costo']:.2f}" if p.get("costo") is not None else "",
                                            proveedor=str(p["proveedor_id"] or ""), cantidad=""))
        p["detalle_json"] = json.dumps(dict(nombre=p["nombre"], sub=f"{p['cat_nombre']} · {p['proveedor']}", estado=ESTADOS_STOCK[p["estado"]],
                                            cantidad=f"{p['cantidad']} u.", minimo=f"{p['minimo']} u.", precio=f"${p['precio']:.2f}",
                                            valor=f"${p['valor']:.2f}", costo=f"{p['costo']:.2f}" if p.get("costo") is not None else "",
                                            proveedor=str(p["proveedor_id"] if p["proveedor_id"] in {x["id"] for x in provs} else (provs[0]["id"] if provs else "")),
                                            movs=[dict(t=m[0], c=f"{m[1]:+d}", f=m[2]) for m in p["movimientos"][:5]]))
    n = lambda e: sum(p["estado"] == e for p in todos)
    contexto = {"productos": lista, "e": f, "c": cat, "q": request.GET.get("q", ""), "vista": vista, "categorias": CATEGORIAS, "proveedores": provs,
                "chips": [("todos", "Todos", len(todos))] + [(k, v, n(k)) for k, v in ESTADOS_STOCK.items()],
                "k_n": len(todos), "k_nota_valor": f"valor {dinero(sum(p['cantidad'] * p['precio'] for p in todos))}", "k_disp": n("disponible"), "k_bajo": n("bajo"), "k_ago": n("agotado")}
    return render_panel(request, "administrador/inventario.html", contexto, "inventario")


@rol_requerido("administrador")
@require_POST
def producto_guardar(request):
    repo = obtener_repositorio()
    pid = entero(request.POST.get("id"))

    def hacer():
        cat = request.POST.get("categoria")
        if cat not in NOMBRE_CAT:
            raise ErrorNegocio("Elija la categoría.")
        cantidad = 0 if pid else entero(request.POST.get("cantidad") or "0")
        minimo = entero(request.POST.get("minimo") or "0")
        if cantidad is None or cantidad < 0 or cantidad > 99999 or minimo is None or minimo < 0 or minimo > 99999:
            raise ErrorNegocio("Cantidad y mínimo deben ser números enteros positivos.")
        prov = entero(request.POST.get("proveedor"))
        if prov and prov not in {x["id"] for x in repo.proveedores() if x["estado"] != "inactivo"}:
            raise ErrorNegocio("Elija un proveedor activo.")
        if cantidad > 0 and not prov:
            raise ErrorNegocio("Elija el proveedor de la compra inicial.")
        costo_texto = (request.POST.get("costo") or "").strip()
        if costo_texto and not prov:
            raise ErrorNegocio("Elija un proveedor para guardar el costo de compra.")
        if prov and not costo_texto:
            raise ErrorNegocio("Ingrese el costo de compra del proveedor (0 si corresponde).")
        datos = dict(nombre=request.POST.get("nombre", ""), descripcion=request.POST.get("descripcion", ""), categoria=cat, cantidad=cantidad,
                     minimo=minimo, precio=decimal(request.POST.get("precio", "0"), "Precio de venta", 0, 99999),
                     costo=decimal(costo_texto or "0", "Costo de compra", 0, 99999), proveedor_id=prov)
        repo.guardar_producto(datos, pid, request.usuario)
    return aplicar(request, hacer, "Producto guardado.", "/administrador/inventario/")


@rol_requerido("administrador")
@require_POST
def producto_ajustar(request, pid):
    repo = obtener_repositorio()
    delta = 1 if request.POST.get("delta") == "1" else -1 if request.POST.get("delta") == "-1" else 0
    if not delta:
        messages.error(request, "Movimiento no válido.")
        return aplicar(request, lambda: None, "", "/administrador/inventario/")
    return aplicar(request, lambda: repo.ajustar_stock(pid, delta, request.usuario),
                   "Ingreso registrado (+1, al costo del proveedor)." if delta > 0 else "Salida registrada (−1, consumo interno).",
                   "/administrador/inventario/")


@rol_requerido("administrador")
@require_POST
def producto_ingreso(request, pid):
    repo = obtener_repositorio()

    def hacer():
        n = entero(request.POST.get("cantidad"))
        if n is None or n <= 0 or n > 99999:
            raise ErrorNegocio("Ingrese una cantidad válida.")
        costo = decimal(request.POST.get("costo"), "Costo unitario", 0, 99999)
        prov = entero(request.POST.get("proveedor"))
        if prov not in {x["id"] for x in repo.proveedores() if x["estado"] == "activo"}:
            raise ErrorNegocio("Elija el proveedor de la compra.")
        repo.ajustar_stock(pid, n, request.usuario, costo, prov, "Compra")
        messages.success(request, f"Ingreso de {n} unidades registrado.")
    return aplicar(request, hacer, "", "/administrador/inventario/")
