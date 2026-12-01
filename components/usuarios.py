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
