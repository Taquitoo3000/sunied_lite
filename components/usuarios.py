"""Usuarios de SUNIED Lite y su relación con las zonas (Subprocuradurías)."""
import streamlit as st

SECRETARIA_GENERAL = "Secretaría General"

USUARIOS = [
    SECRETARIA_GENERAL,
    "Subprocuraduría A",
    "Subprocuraduría B",
    "Subprocuraduría C",
    "Subprocuraduría D",
    "Subprocuraduría E",
]

# Valor que se guarda en Expediente.SubProcu para cada zona
ZONAS = ["A (ZONA A)", "B (ZONA B)", "C (ZONA C)", "D (ZONA D)", "E (ZONA E)"]


def zona_de(usuario):
    """'Subprocuraduría A' -> 'A (ZONA A)'. None para Secretaría General."""
    if usuario and usuario.startswith("Subprocuraduría "):
        letra = usuario[-1]
        return f"{letra} (ZONA {letra})"
    return None


def es_sg():
    return st.session_state.get("usuario") == SECRETARIA_GENERAL


# ── Recursos (acceso remoto de Seguimiento) ──────────────────────────────
# Cada usuario entra con su propia contraseña; la persona y el hash de la contraseña
# van en los secrets (ver herramientas/hash_contrasena.py):
#   [recursos_usuarios."Seguimiento 1"]
#   persona = "..."          # nombre con que aparece en SUNIED v6 (asignaciones y avisos)
#   contrasena = "pbkdf2_sha256$..."
# Los proyectistas no entran desde Lite: trabajan en SUNIED v6.
_RECURSOS_BASE = {"recursos.ver", "recursos.crear", "recursos.editar", "recursos.eliminar",
                  "recursos.asignados", "recursos.ver_todos", "dashboard.recursos"}
SEGUIMIENTO = {
    "Seguimiento 1": _RECURSOS_BASE | {"recursos.asignar"},   # asigna proyectista
    "Seguimiento 2": set(_RECURSOS_BASE),                      # captura
}


def es_seguimiento(usuario=None):
    return (usuario or st.session_state.get("usuario")) in SEGUIMIENTO
