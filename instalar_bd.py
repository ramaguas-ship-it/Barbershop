"""Instalación y preparación de la base de datos de Barbershop.

Uso (con el archivo .env configurado):
    py -3.12 instalar_bd.py                 # aplica extensiones, crea el administrador si no existe
    py -3.12 instalar_bd.py --cargar-base   # además carga db/01_BarberShop.sql si la base está vacía
    py -3.12 instalar_bd.py --catalogo-inicial   # carga los 6 servicios y 28 estilos de la barbería (si no hay servicios)

Antes de cualquier cambio estructural guarda una copia de seguridad del esquema y los datos en respaldos/
(requiere pg_dump en el PATH; si no está, lo avisa y continúa solo con lo idempotente).
"""
import argparse
import getpass
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "barbershop.settings")
import django                                            # noqa: E402

django.setup()
from datos import demo                                   # noqa: E402
from servicios import config, conexion                   # noqa: E402
from servicios.seguridad import clave_valida, hash_clave  # noqa: E402


def conectar():
    if not config.datos_bd():
        sys.exit("Falta la conexión: copie .env.ejemplo como .env y complete BARBERSHOP_DB_URL.")
    conexion.verificar()
    return conexion.sin_transaccion()


def respaldo():
    if not shutil.which("pg_dump"):
        print("· pg_dump no está disponible: no se generó respaldo (los scripts son idempotentes y no borran datos).")
        return
    destino = RAIZ / "respaldos"
    destino.mkdir(exist_ok=True)
    archivo = destino / f"barbershop_{datetime.now():%Y%m%d_%H%M%S}.sql"
    r = subprocess.run(["pg_dump", "--no-owner", "-f", str(archivo), config.url_bd()], capture_output=True, text=True)
    print(f"· Respaldo: {archivo}" if r.returncode == 0 else f"· No se pudo respaldar: {r.stderr.strip()[:200]}")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--cargar-base", action="store_true", help="carga db/01_BarberShop.sql si la tabla usuarios no existe")
    a.add_argument("--catalogo-inicial", action="store_true", help="carga servicios, categorías y estilos de la barbería")
    a.add_argument("--admin-nombre"), a.add_argument("--admin-correo"), a.add_argument("--admin-telefono"), a.add_argument("--admin-clave")
    a.add_argument("--predicciones-vera", action="store_true", help="instala el SQL de predicciones entregado por Vera en una BD de prueba o validada")
    o = a.parse_args()

    con = conectar()
    print("✓ Conectado a la base de datos.")
    existe = con.execute("select to_regclass('public.usuarios') as t").fetchone()["t"]
    respaldo()
    if not existe:
        if not o.cargar_base:
            sys.exit("La base no tiene el modelo Barbershop. Ejecute de nuevo con --cargar-base.")
        con.execute("create extension if not exists btree_gist")
        con.execute((RAIZ / "db" / "01_BarberShop.sql").read_text(encoding="utf-8"))
        print("✓ Modelo V1.2 cargado (tablas, funciones, triggers, vistas y procedimientos).")
    con.execute((RAIZ / "db" / "02_extensiones_app.sql").read_text(encoding="utf-8"))
    print("✓ Extensiones de la aplicación (esquema app) aplicadas.")
    if o.predicciones_vera:
        # Idempotente según el archivo entregado. Ejecutar primero en una COPIA de la BD.
        # Una transacción evita dejar objetos parcialmente instalados si hay un error SQL.
        with con.transaction():
            con.execute((RAIZ / "db" / "03_predicciones_vera.sql").read_text(encoding="utf-8"))
        print("✓ Módulo SQL de predicciones de Vera aplicado.")

    if not con.execute("select 1 from usuarios where rol = 'administrador' and activo").fetchone():
        print("No hay administrador. Créelo ahora:")
        nombre = o.admin_nombre or input("  Nombre: ").strip()
        correo = (o.admin_correo or input("  Correo: ")).strip().lower()
        telefono = o.admin_telefono or input("  Teléfono (solo dígitos): ").strip()
        clave = o.admin_clave or getpass.getpass("  Contraseña (8+ con letras y números): ")
        if not clave_valida(clave):
            sys.exit("La contraseña debe tener al menos 8 caracteres, con letras y números.")
        con.execute("""insert into usuarios (nombre, telefono, correo, password_hash, rol, consentimiento)
                       values (%s, %s, %s, %s, 'administrador', true)""", (nombre, telefono, correo, hash_clave(clave)))
        print(f"✓ Administrador {correo} creado.")
    else:
        print("✓ Ya existe un administrador.")

    if o.catalogo_inicial:
        cats = {c for (c,) in [(r["clave"],) for r in con.execute("select clave from app.categorias_catalogo")]}
        for orden, (clave, nombre) in enumerate(demo.CATEGORIAS, 1):
            if clave not in cats:
                con.execute("insert into app.categorias_catalogo (clave, nombre, orden) values (%s, %s, %s)", (clave, nombre, orden))
        if con.execute("select count(*) as n from servicios").fetchone()["n"] == 0:
            for _, nombre, dur, precio, cat, img, desc in demo.SERVICIOS:
                sid = con.execute("call sp_registrar_servicio(%s, %s, %s, null)", (nombre, dur, precio)).fetchone()["p_id_servicio"]
                con.execute("insert into app.servicio_detalle (id_servicio, descripcion, imagen, categoria) values (%s, %s, %s, %s)",
                            (sid, desc, img, cat))
            print(f"✓ {len(demo.SERVICIOS)} servicios registrados con sp_registrar_servicio.")
        if con.execute("select count(*) as n from app.estilos").fetchone()["n"] == 0:
            for cat, nombre, desc, img, _ in demo.ESTILOS:
                con.execute("insert into app.estilos (categoria, nombre, descripcion, imagen) values (%s, %s, %s, %s)", (cat, nombre, desc, img))
            print(f"✓ {len(demo.ESTILOS)} estilos del catálogo registrados.")
    print("Listo. Inicie la aplicación con:  py -3.12 manage.py runserver")


if __name__ == "__main__":
    main()
