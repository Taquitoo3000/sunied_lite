"""Lo que cada app le pasa al módulo (ver __init__.py) y los permisos."""
import pandas as pd
import streamlit as st
from sqlalchemy import text

_cfg = {
    "motor": None,
    "personas": None,
    "registrar": lambda mensaje: print(mensaje),
    "usuario": lambda: st.session_state.get("usuario"),
    "avisos_en_menu": False,
}


def configurar(motor, personas=None, registrar=None, usuario=None, avisos_en_menu=False):
    _cfg["motor"] = motor
    _cfg["avisos_en_menu"] = avisos_en_menu
    if personas is not None:
        _cfg["personas"] = personas
    if registrar is not None:
        _cfg["registrar"] = registrar
    if usuario is not None:
        _cfg["usuario"] = usuario


def motor():
    """Engine de MySQL; detiene la página con un aviso si no hay conexión."""
    eng = _cfg["motor"]() if _cfg["motor"] else None
    if eng is None:
        st.error("No hay conexión con la base de datos de Recursos (MySQL). Intenta de nuevo en un momento.",
                 icon=":material/cloud_off:")
        st.stop()
    return eng


def motor_opcional():
    """Engine de MySQL o None, sin detener la página (para bloques secundarios como los avisos)."""
    try:
        return _cfg["motor"]() if _cfg["motor"] else None
    except Exception:
        return None


def avisos_en_menu() -> bool:
    return bool(_cfg["avisos_en_menu"])


def usuario() -> str | None:
    return _cfg["usuario"]()


def registrar(mensaje: str):
    try:
        _cfg["registrar"](mensaje)
    except Exception as e:                       # la bitácora nunca debe tumbar un guardado
        print(f"[recursos] no se pudo registrar «{mensaje}»: {e}")


@st.cache_data(ttl=120, show_spinner=False)
def _personas_mysql(_eng, permiso):
    return pd.read_sql(text("SELECT Nombre FROM recursos_personas WHERE Permiso = :p ORDER BY Nombre"),
                       _eng, params={"p": permiso})["Nombre"].tolist()


def personas(permiso: str) -> list[str]:
    """Nombres con ese permiso. Si la app no da cómo saberlo, se lee de recursos_personas."""
    if _cfg["personas"] is not None:
        return list(_cfg["personas"](permiso))
    return _personas_mysql(motor(), permiso)


def has_perm(codigo: str) -> bool:
    permisos = st.session_state.get("permisos") or set()
    return "*" in permisos or codigo in permisos


def require_perm(codigo: str):
    if not has_perm(codigo):
        st.error("No tienes acceso a esta sección.")
        st.stop()
