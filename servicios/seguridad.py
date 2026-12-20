"""Hash de contraseñas compatible con Django (pbkdf2_sha256), formato que cabe en usuarios.password_hash (128).
Verifica también hashes bcrypt ($2a/$2b) si el paquete bcrypt está instalado (cuentas creadas por la V1.2 en Node)."""
import base64
import hashlib
import hmac
import secrets

ITERACIONES = 600_000


def hash_clave(clave: str) -> str:
    sal = secrets.token_urlsafe(12)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), ITERACIONES)
    return f"pbkdf2_sha256${ITERACIONES}${sal}${base64.b64encode(dk).decode()}"


def verificar(clave: str, guardado: str | None) -> bool:
    if not guardado or len(clave) > CLAVE_MAX or "\x00" in clave:
        return False                              # evita calcular hashes de textos enormes
    if guardado.startswith("pbkdf2_sha256$"):
        _, it, sal, h = guardado.split("$", 3)
        dk = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), int(it))
        return hmac.compare_digest(base64.b64encode(dk).decode(), h)
    if guardado.startswith("$2"):
        try:
            import bcrypt
            return bcrypt.checkpw(clave.encode(), guardado.encode())
        except Exception:
            return False
    return False


CLAVE_MIN, CLAVE_MAX = 8, 128


def clave_valida(clave: str) -> bool:
    """8 a 128 caracteres, con al menos una letra y un número (ASCII o con acentos, no cualquier símbolo)."""
    return (isinstance(clave, str) and CLAVE_MIN <= len(clave) <= CLAVE_MAX and "\x00" not in clave
            and any(c.isalpha() for c in clave) and any("0" <= c <= "9" for c in clave))
