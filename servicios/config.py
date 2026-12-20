"""Configuración leída de variables de entorno o del archivo .env (las credenciales nunca van en el código)."""
import os
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

RAIZ = Path(__file__).resolve().parents[1]


def _cargar_env():
    archivo = RAIZ / ".env"
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env()


def valor(clave, defecto=None):
    return os.environ.get(clave, defecto)


def datos_bd():
    """Datos de conexión para settings.DATABASES (Django). Lee BARBERSHOP_DB_URL
    (postgresql://usuario:clave@host:5432/bd?sslmode=require) o, si no existe, las variables PG*.
    Devuelve None si no hay conexión configurada."""
    url = valor("BARBERSHOP_DB_URL")
    if url:
        p = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(p.query).items()}
        return {"NAME": unquote(p.path.lstrip("/")) or "postgres", "USER": unquote(p.username or ""),
                "PASSWORD": unquote(p.password or ""), "HOST": p.hostname or "", "PORT": str(p.port or 5432),
                "SSLMODE": q.get("sslmode", "")}
    if valor("PGHOST"):
        return {"NAME": valor("PGDATABASE", "postgres"), "USER": valor("PGUSER", "postgres"), "PASSWORD": valor("PGPASSWORD", ""),
                "HOST": valor("PGHOST"), "PORT": valor("PGPORT", "5432"), "SSLMODE": valor("PGSSLMODE", "")}
    return None


def url_bd():
    """Cadena postgresql://… para herramientas externas (pg_dump, pg_restore). None si no hay conexión."""
    d = datos_bd()
    if not d:
        return None
    cred = quote(d["USER"], safe="") + (":" + quote(d["PASSWORD"], safe="") if d["PASSWORD"] else "")
    return f"postgresql://{cred}@{d['HOST']}:{d['PORT']}/{d['NAME']}" + (f"?sslmode={d['SSLMODE']}" if d["SSLMODE"] else "")


MODO = valor("BARBERSHOP_MODO", "bd")          # «bd» (real) o «demo» (solo para presentaciones sin base)
ZONA = "America/Guayaquil"
