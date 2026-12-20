"""Utilidades comunes de las vistas de administración."""
from datetime import datetime, timedelta

from django.contrib import messages
from django.shortcuts import redirect

from apps.acceso.imagenes import guardar_imagen
from servicios.repositorio import ErrorNegocio


def entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def decimal(texto, campo, minimo=0, maximo=99999.99):
    """Número con hasta 2 decimales (acepta coma). Lanza ErrorNegocio si no es válido."""
    from decimal import Decimal, InvalidOperation
    try:
        v = Decimal((texto or "").strip().replace(",", "."))
    except InvalidOperation:
        raise ErrorNegocio(f"{campo}: escriba un número.")
    if not v.is_finite() or v < minimo or v > maximo or v != v.quantize(Decimal("0.01")):
        raise ErrorNegocio(f"{campo}: escriba un valor entre {minimo} y {maximo} con hasta 2 decimales.")
    return float(v)


def fecha(texto, por_defecto=None):
    try:
        return datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError:
        return por_defecto


def volver(request, defecto):
    """Redirige a «next» solo si es una ruta propia del área de administración."""
    destino = request.POST.get("next", "")
    ok = destino.startswith("/administrador/") and not destino.startswith("//")
    return redirect(destino if ok else defecto)


def imagen_subida(request, campo, carpeta, prefijo, actual=None):
    """Guarda la imagen subida en `campo` (si hay) y devuelve su ruta; si no, conserva la actual."""
    archivo = request.FILES.get(campo)
    return guardar_imagen(archivo, carpeta, prefijo) if archivo else actual


def aplicar(request, accion, ok, defecto):
    """Ejecuta accion(); muestra `ok` si sale bien o el ErrorNegocio si no. Devuelve el redirect."""
    try:
        accion()
    except ErrorNegocio as e:
        messages.error(request, str(e))
    else:
        if ok:
            messages.success(request, ok)
    return volver(request, defecto)
