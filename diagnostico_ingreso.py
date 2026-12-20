"""Diagnóstico de ingreso: dice por qué una cuenta no puede entrar. No muestra ni guarda contraseñas.
Uso:  py -3.12 diagnostico_ingreso.py            (pregunta el correo y la contraseña; la contraseña no se ve al escribir)
      py -3.12 diagnostico_ingreso.py --desbloquear   (además limpia el bloqueo e intentos fallidos de esa cuenta)"""
import getpass
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "barbershop.settings")
import django

django.setup()
from servicios import conexion as bd
from servicios.seguridad import clave_valida, verificar


def main():
    correo = input("Correo: ").strip().lower()
    clave = getpass.getpass("Contraseña (no se muestra): ")
    u = bd.uno("""select id_usuario, rol, activo, intentos_fallidos, bloqueado_hasta, password_hash, now() as ahora
                  from usuarios where lower(correo) = %s""", (correo,))
    if not u:
        print("✗ No existe ninguna cuenta con ese correo (revise mayúsculas, espacios y que sea el mismo correo del administrador).")
        return
    print(f"✓ La cuenta existe (rol: {u['rol']}).")
    print(("✓" if u["activo"] else "✗") + " Cuenta " + ("activa." if u["activo"] else "DESACTIVADA: por eso no entra."))
    h = u["password_hash"] or ""
    print(f"  Formato del hash guardado: {h.split('$')[0] or 'vacío'}")
    print(f"  Intentos fallidos acumulados: {u['intentos_fallidos']}")
    if u["bloqueado_hasta"] and u["bloqueado_hasta"] > u["ahora"]:
        print(f"✗ Cuenta BLOQUEADA hasta {u['bloqueado_hasta']:%Y-%m-%d %H:%M} (UTC). Espere o use --desbloquear.")
    else:
        print("✓ Cuenta no bloqueada.")
    print(f"  Largo de la contraseña escrita: {len(clave)} caracteres"
          + (" (¡termina o empieza con espacio!)" if clave != clave.strip() else ""))
    if verificar(clave, u["password_hash"]):
        print("✓ La contraseña COINCIDE con la guardada.")
    else:
        print("✗ La contraseña NO coincide con la guardada. Esa no es la contraseña de esta cuenta"
              + ("" if clave_valida(clave) else " (además no cumple las reglas actuales: 8–128 caracteres con letras y números)") + ".")
    if "--desbloquear" in sys.argv:
        with bd.transaccion() as c:
            c.execute("update usuarios set intentos_fallidos = 0, bloqueado_hasta = null where id_usuario = %s", (u["id_usuario"],))
        print("✓ Bloqueo e intentos fallidos limpiados.")


main()
