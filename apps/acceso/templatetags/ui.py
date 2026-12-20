"""Etiquetas de plantilla de la interfaz: íconos del sprite local (static/img/iconos.svg)."""
from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def ico(nombre, tam=18, clase=""):
    return format_html('<svg class="ico {}" width="{}" height="{}" aria-hidden="true"><use href="{}#{}"></use></svg>',
                       clase, tam, tam, static("img/iconos.svg"), nombre)


@register.filter
def dinero(valor):
    """$1.234,50 (formato de la interfaz)."""
    if valor is None or valor == "":
        return "—"
    return "${:,.2f}".format(float(valor)).replace(",", "X").replace(".", ",").replace("X", ".")


@register.filter
def inicial(nombre):
    return "".join(p[0] for p in (nombre or "").split()[:2]).upper()


@register.filter
def imagen(ruta):
    """Ruta de imagen guardada en la base → URL. Las de Supabase Storage (http) se usan tal cual; el resto está en static/."""
    ruta = (ruta or "").strip()
    if not ruta:
        return static("barberos/sin_foto.png")
    if ruta.startswith(("http://", "https://")):
        return ruta
    ruta = ruta.lstrip("/")
    if ruta.startswith("static/"):
        ruta = ruta[len("static/"):]
    if ruta.startswith("storage-privado:") or (ruta.startswith("barberos/") and not finders.find(ruta)):
        return static("barberos/sin_foto.png")
    return static(ruta)


@register.filter
def primero(nombre):
    """Primer nombre: «Ana María Pérez» → «Ana»."""
    return (nombre or "").split(" ")[0]
