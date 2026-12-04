"""Genera el hash de una contraseña para los usuarios de Recursos (Seguimiento 1 y 2).

    python herramientas/hash_contrasena.py

Pide la contraseña (no se muestra al escribir) e imprime la línea `contrasena = "..."`
para pegar en los secrets de Streamlit Cloud, en la sección del usuario:

    [recursos_usuarios."Seguimiento 1"]
    persona = "Nombre en SUNIED v6"
    contrasena = "pbkdf2_sha256$..."

En los secrets solo queda el hash: con él no se puede recuperar la contraseña.
"""
import getpass

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from components.contrasenas import generar_hash  # noqa: E402

if __name__ == "__main__":
    c1 = getpass.getpass("Contraseña nueva: ")
    if getpass.getpass("Repítela: ") != c1:
        sys.exit("No coinciden.")
    print(f'\ncontrasena = "{generar_hash(c1)}"')
