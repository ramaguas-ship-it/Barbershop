"""Subida de imágenes (PNG/JPG/WEBP, hasta 2 MB): se valida por el contenido, no por el nombre, y se guarda en static/<carpeta>/.
Si Supabase Storage está configurado, también se sube allí y se devuelve la URL pública."""
import os
import re
import secrets
from pathlib import Path

from django.conf import settings

from servicios import almacenamiento
from servicios.repositorio import ErrorNegocio

FIRMAS = {b"\x89PNG\r\n\x1a\n": ".png", b"\xff\xd8\xff": ".jpg"}
MAX_BYTES = 2 * 1024 * 1024
CARPETAS = {"perfiles", "servicios", "barberos", "portada", "catalogo"}


def extension(contenido):
    for firma, ext in FIRMAS.items():
        if contenido.startswith(firma):
            return ext
    if contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        return ".webp"
    return None


def guardar_imagen(archivo, carpeta, prefijo="img"):
    """Devuelve la ruta relativa a static/ (o la URL pública de Storage)."""
    if carpeta.split("/")[0] not in CARPETAS or ".." in carpeta:
        raise ErrorNegocio("Carpeta de imagen no válida.")
    contenido = archivo.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise ErrorNegocio("La imagen no debe pesar más de 2 MB.")
    ext = extension(contenido)
    if not ext:
        raise ErrorNegocio("Suba una imagen PNG, JPG o WEBP.")
    prefijo = re.sub(r"[^a-z0-9_]", "", prefijo.lower())[:20] or "img"
    nombre = f"{carpeta}/{prefijo}_{secrets.token_hex(16)}{ext}"
    if almacenamiento.activo():
        try:
            return almacenamiento.subir_bytes(contenido, nombre)
        except RuntimeError as e:
            raise ErrorNegocio("No se pudo subir la imagen. Intente de nuevo.") from e
    if os.environ.get("RENDER"):
        raise ErrorNegocio("El almacenamiento de imágenes no está configurado.")
    destino = Path(settings.BASE_DIR) / "static" / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return nombre
