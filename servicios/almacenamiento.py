"""Fotos en Supabase Storage (opcional). Sin configurar, la app sigue guardando las imágenes en app/assets como antes.

.env:  SUPABASE_URL=https://<ref-del-proyecto>.supabase.co   SUPABASE_SECRET_KEY=<clave secreta o service_role>
       SUPABASE_BUCKET=barbershop   (bucket PÚBLICO creado en Storage)
La clave secreta solo vive en el servidor (.env); el navegador solo recibe la URL pública de cada imagen.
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


def subir(archivo, ruta):
    """Sube un archivo local al bucket (misma ruta = reemplaza) y devuelve su URL pública."""
    archivo = Path(archivo)
    tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
    req = urllib.request.Request(f"{_base()}/storage/v1/object/{_bucket()}/{urllib.parse.quote(ruta)}",
                                 data=archivo.read_bytes(), method="POST",
                                 headers=_cabeceras({"Content-Type": tipo, "x-upsert": "true"}))
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Storage respondió {e.code}: {e.read().decode(errors='replace')[:200]}") from e
    return url_publica(ruta)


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
