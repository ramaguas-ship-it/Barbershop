"""Respaldo y restauración de la base (esquemas public y app) con pg_dump / pg_restore.

  py -3.12 respaldar_bd.py                       crea respaldos/barbershop_AAAAMMDD_HHMM.dump y conserva los últimos 14
  py -3.12 respaldar_bd.py --restaurar ARCHIVO   restaura en la BD del .env (USAR SOLO EN UNA BD DE PRUEBA; reemplaza tablas)
Requiere las «Command Line Tools» de PostgreSQL (versión igual o mayor que la del servidor) en el PATH.
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from servicios import config  # noqa: E402

RAIZ = Path(__file__).resolve().parent
DESTINO = RAIZ / "respaldos"


def _conexion():
    url = config.url_bd()
    if not url or "://" not in url:
        sys.exit("Falta BARBERSHOP_DB_URL en el archivo .env.")
    u = urlsplit(url)
    env = dict(os.environ, PGPASSWORD=unquote(u.password or ""), PGSSLMODE="require")
    args = ["-h", u.hostname, "-p", str(u.port or 5432), "-U", unquote(u.username or ""), "-d", (u.path or "/postgres").lstrip("/") or "postgres"]
    return args, env


def _herramienta(nombre):
    ruta = shutil.which(nombre)
    if not ruta:                                   # el instalador de PostgreSQL no agrega bin al PATH: se busca en su carpeta
        carpetas = sorted(Path(os.environ.get("ProgramFiles", r"C:\Program Files")).glob("PostgreSQL/*/bin"), reverse=True)
        ruta = next((str(c / f"{nombre}.exe") for c in carpetas if (c / f"{nombre}.exe").exists()), None)
    if not ruta:
        sys.exit(f"No se encontró {nombre}. Instale las «Command Line Tools» de PostgreSQL y reabra la terminal.")
    return ruta


def respaldar(conservar):
    args, env = _conexion()
    DESTINO.mkdir(exist_ok=True)
    archivo = DESTINO / f"barbershop_{datetime.now():%Y%m%d_%H%M}.dump"
    r = subprocess.run([_herramienta("pg_dump"), *args, "-Fc", "-n", "public", "-n", "app", "--no-owner", "--no-privileges",
                        "-f", str(archivo)], env=env, capture_output=True, text=True)
    if r.returncode:
        archivo.unlink(missing_ok=True)
        sys.exit(f"✗ pg_dump falló: {r.stderr.strip()[:400]}")
    print(f"✓ Respaldo creado: {archivo} ({archivo.stat().st_size / 1024:.0f} KB)")
    for viejo in sorted(DESTINO.glob("barbershop_*.dump"))[:-conservar]:
        viejo.unlink()


def restaurar(archivo):
    archivo = Path(archivo)
    if not archivo.exists():
        sys.exit(f"No existe {archivo}.")
    args, env = _conexion()
    print(f"Se restaurará {archivo.name} en {args[args.index('-h') + 1]}. Esto REEMPLAZA las tablas de public y app.")
    if input("Escriba RESTAURAR para continuar: ").strip() != "RESTAURAR":
        sys.exit("Cancelado.")
    r = subprocess.run([_herramienta("pg_restore"), *args, "--clean", "--if-exists", "--no-owner", "--no-privileges", str(archivo)],
                       env=env, capture_output=True, text=True)
    avisos = [l for l in r.stderr.splitlines() if "error" in l.lower()]
    print("✓ Restauración terminada." + (f" Con {len(avisos)} avisos (revise abajo)." if avisos else ""))
    for l in avisos[:10]:
        print("  ", l[:200])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--restaurar", metavar="ARCHIVO")
    p.add_argument("--conservar", type=int, default=14)
    o = p.parse_args()
    restaurar(o.restaurar) if o.restaurar else respaldar(o.conservar)
