"""Hash y verificación de contraseñas (PBKDF2-SHA256 con sal; solo biblioteca estándar)."""
import hashlib
import hmac
import os

ITERACIONES = 240_000


def generar_hash(contrasena: str) -> str:
    sal = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"), sal, ITERACIONES)
    return f"pbkdf2_sha256${ITERACIONES}${sal.hex()}${h.hex()}"


def verificar(contrasena: str, guardado: str) -> bool:
    try:
        algoritmo, iteraciones, sal, esperado = str(guardado).split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        h = hashlib.pbkdf2_hmac("sha256", (contrasena or "").encode("utf-8"), bytes.fromhex(sal), int(iteraciones))
        return hmac.compare_digest(h.hex(), esperado)
    except (ValueError, TypeError):
        return False
