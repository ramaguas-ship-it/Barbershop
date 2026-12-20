"""Fotos en Supabase Storage (opcional). Sin configurar, la app sigue guardando las imágenes en app/assets como antes.

.env:  SUPABASE_URL=https://<ref-del-proyecto>.supabase.co   SUPABASE_SECRET_KEY=<clave secreta o service_role>
       SUPABASE_BUCKET=barbershop   (bucket PÚBLICO creado en Storage)
La clave secreta solo vive en el servidor; las fotos personales usan barbershop-perfiles (privado).
Prueba:  py -3.12 -m app.servicios.almacenamiento ruta\\de\\una\\imagen.png
"""
import json
import mimetypes
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

EXTENSIONES = (".jpg", ".jpeg", ".png", ".webp")


def activo():
    return bool(config.valor("SUPABASE_URL") and config.valor("SUPABASE_SECRET_KEY"))


def _base():
    return config.valor("SUPABASE_URL").rstrip("/")


def _bucket():
    return config.valor("SUPABASE_BUCKET", "barbershop")


def _cabeceras(extra=None):
    clave = config.valor("SUPABASE_SECRET_KEY")
    h = {"apikey": clave}
    if clave.startswith("eyJ"):                       # clave service_role clásica (JWT)
        h["Authorization"] = f"Bearer {clave}"
    h.update(extra or {})
    return h


def url_publica(ruta):
    return f"{_base()}/storage/v1/object/public/{_bucket()}/{urllib.parse.quote(ruta)}"


PREFIJO_PRIVADO = "storage-privado:"


def subir(archivo, ruta):
    """Conserva la interfaz de carga desde un archivo local."""
    return subir_bytes(Path(archivo).read_bytes(), ruta)


def subir_bytes(contenido, ruta):
    """Las fotos personales van a un bucket privado; el catálogo es público."""
    privado = ruta.startswith("perfiles/")
    bucket = "barbershop-perfiles" if privado else _bucket()
    tipo = mimetypes.guess_type(ruta)[0] or "application/octet-stream"
    req = urllib.request.Request(
        f"{_base()}/storage/v1/object/{bucket}/{urllib.parse.quote(ruta)}",
        data=contenido, method="POST",
        headers=_cabeceras({"Content-Type": tipo, "x-upsert": "false"}))
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read()
    except (OSError, urllib.error.URLError) as e:
        raise RuntimeError("No se pudo guardar la imagen en Storage.") from e
    return PREFIJO_PRIVADO + ruta if privado else url_publica(ruta)


def foto_privada(ruta, usuario_id):
    """Genera un enlace temporal solo para el propietario del perfil."""
    if not ruta or not ruta.startswith(PREFIJO_PRIVADO):
        return ruta
    objeto = ruta[len(PREFIJO_PRIVADO):]
    if not activo() or not objeto.startswith(f"perfiles/u{usuario_id}_"):
        return None
    req = urllib.request.Request(
        f"{_base()}/storage/v1/object/sign/barbershop-perfiles/{urllib.parse.quote(objeto)}",
        data=json.dumps({"expiresIn": 300}).encode(), method="POST",
        headers=_cabeceras({"Content-Type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            enlace = json.loads(resp.read()).get("signedURL", "")
        if enlace.startswith("/object/sign/barbershop-perfiles/"):
            return f"{_base()}/storage/v1{enlace}"
    except (OSError, ValueError):
        pass
    return None


def listar(carpeta):
    """URLs públicas de las imágenes de una carpeta del bucket ([] si no está activo o falla)."""
    if not activo():
        return []
    cuerpo = json.dumps({"prefix": carpeta, "limit": 200, "sortBy": {"column": "name", "order": "asc"}}).encode()
    req = urllib.request.Request(f"{_base()}/storage/v1/object/list/{_bucket()}", data=cuerpo, method="POST",
                                 headers=_cabeceras({"Content-Type": "application/json"}))
    try:
        filas = json.loads(urllib.request.urlopen(req, timeout=15).read())
    except Exception:
        return []
    return [url_publica(f"{carpeta}/{f['name']}") for f in filas if f.get("name", "").lower().endswith(EXTENSIONES)]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Uso: py -3.12 -m app.servicios.almacenamiento ruta\\imagen.png")
    if not activo():
        sys.exit("Faltan SUPABASE_URL o SUPABASE_SECRET_KEY en el archivo .env.")
    try:
        print("✓ Subida correcta:", subir(sys.argv[1], f"pruebas/{Path(sys.argv[1]).name}"))
    except Exception as e:
        sys.exit(f"✗ {e}")
