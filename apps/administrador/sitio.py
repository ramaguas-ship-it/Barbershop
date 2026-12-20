"""Administrador · Página pública: edición de portada, aviso, contacto, beneficios, textos, imágenes y secciones visibles."""
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.views.decorators.http import require_POST

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .comun import aplicar, imagen_subida

TABS = [("portada", "Portada"), ("aviso", "Aviso y contacto"), ("beneficios", "Beneficios"), ("secciones", "Secciones y textos")]
CAMPOS_PORTADA = ("etiqueta", "linea1", "linea2", "destacada", "boton", "valoracion", "clientes", "texto")
CAMPOS_CONTACTO = ("telefono", "horario", "direccion", "ciudad", "instagram")
BLOQUES = (("servicios", "Servicios"), ("estilos", "Catálogo de estilos"), ("equipo", "Barberos"), ("nosotros", "Nosotros"))
SECCIONES = {"beneficios": "Beneficios", "servicios": "Servicios", "estilos": "Catálogo de estilos", "equipo": "Barberos", "nosotros": "Nosotros"}
ETIQUETAS = {"etiqueta": "Etiqueta superior", "linea1": "Título · línea 1", "linea2": "Título · línea 2", "destacada": "Palabra destacada",
             "boton": "Texto del botón", "valoracion": "Valoración", "clientes": "Clientes atendidos", "texto": "Descripción",
             "telefono": "Teléfono de reservas", "horario": "Horario", "direccion": "Dirección", "ciudad": "Ciudad", "instagram": "Instagram",
             "titulo": "Título"}
EXT = {".jpg", ".jpeg", ".png", ".webp"}


def galeria(actuales=()):
    base = Path(settings.BASE_DIR) / "static"
    rutas = []
    for carpeta in ("img", "portada"):
        d = base / carpeta
        if d.is_dir():
            rutas += [f"{carpeta}/{p.name}" for p in sorted(d.iterdir()) if p.suffix.lower() in EXT]
    return rutas + [a for a in actuales if a and a not in rutas]


def _texto(request, nombre, maximo, obligatorio=False, etiqueta=None):
    v = request.POST.get(nombre, "").strip()
    if obligatorio and not v:
        raise ErrorNegocio(f"{etiqueta or ETIQUETAS.get(nombre.split("_")[-1], nombre)}: no puede quedar vacío.")
    if len(v) > maximo:
        raise ErrorNegocio(f"{etiqueta or ETIQUETAS.get(nombre.split("_")[-1], nombre)}: máximo {maximo} caracteres.")
    return v


def _imagen(request, campo, valores_validos, actual):
    subida = imagen_subida(request, f"{campo}_nueva", "portada", campo)
    if subida:
        return subida
    elegida = request.POST.get(campo, actual)
    if elegida not in valores_validos:
        raise ErrorNegocio("Elija una imagen de la galería.")
    return elegida


@rol_requerido("administrador")
def pagina_publica(request):
    repo = obtener_repositorio()
    k = repo.contenido()
    t = request.GET.get("t", "portada")
    if t not in {x for x, _ in TABS}:
        t = "portada"
    contexto = {"k": k, "t": t, "pestanas": TABS, "galeria": galeria([k["portada"]["imagen"], k["nosotros"]["imagen"]]),
                "bloques": [(c, n, k[c]) for c, n in BLOQUES],
                "secciones": [(c, n, k["secciones"].get(c, True)) for c, n in SECCIONES.items()]}
    return render_panel(request, "administrador/sitio.html", contexto, "pagina-publica")


@rol_requerido("administrador")
@require_POST
def sitio_guardar(request, seccion):
    repo = obtener_repositorio()
    k = repo.contenido()
    destino = f"/administrador/pagina-publica/?t={'aviso' if seccion in ('aviso', 'contacto') else seccion}"

    def hacer():
        validas = set(galeria([k["portada"]["imagen"], k["nosotros"]["imagen"]]))
        if seccion == "portada":
            d = {c: _texto(request, c, 400 if c == "texto" else 80, c in ("linea1", "boton"), ETIQUETAS[c]) for c in CAMPOS_PORTADA}
            d["imagen"] = _imagen(request, "imagen", validas, k["portada"]["imagen"])
            repo.guardar_contenido("portada", d, request.usuario)
        elif seccion == "aviso":
            repo.guardar_contenido("aviso", {"activo": bool(request.POST.get("activo")), "texto": _texto(request, "texto", 120)}, request.usuario)
        elif seccion == "contacto":
            d = {c: _texto(request, c, 80, c == "telefono", ETIQUETAS[c]) for c in CAMPOS_CONTACTO}
            repo.guardar_contenido("contacto", d, request.usuario)
        elif seccion == "beneficios":
            fila = []
            for i in range(len(k["beneficios"])):
                fila.append({"visible": bool(request.POST.get(f"visible_{i}")), "titulo": _texto(request, f"titulo_{i}", 40),
                             "texto": _texto(request, f"texto_{i}", 110)})
            repo.guardar_contenido("beneficios", fila, request.usuario)
        elif seccion == "secciones":
            repo.guardar_contenido("secciones", {c: bool(request.POST.get(f"sec_{c}")) for c in SECCIONES}, request.usuario)
            for clave, _ in BLOQUES:
                d = dict(k[clave], **{c: _texto(request, f"{clave}_{c}", 300 if c == "texto" else 80) for c in ("titulo", "destacada", "texto")})
                if clave == "nosotros":
                    d["imagen"] = _imagen(request, "nosotros_imagen", validas, k["nosotros"]["imagen"])
                repo.guardar_contenido(clave, d, request.usuario)
        else:
            raise ErrorNegocio("Sección no válida.")
    return aplicar(request, hacer, "Cambios publicados en la página pública.", destino)


@rol_requerido("administrador")
@require_POST
def sitio_restablecer(request):
    repo = obtener_repositorio()
    return aplicar(request, lambda: repo.restablecer_contenido(request.usuario), "Contenido original restablecido.", "/administrador/pagina-publica/")
