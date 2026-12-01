# components/sidebar.py
import streamlit as st
from datetime import datetime


def cerrar_sesion():
    """Borra la sesión y regresa a la pantalla de ingreso."""
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def render_sidebar():
    with st.sidebar:
        st.badge(f"**{st.session_state.get('usuario')}**",
                 icon=':material/account_circle:', color='violet')

        contenedor_filtros = st.container()   # los dashboards dibujan aquí sus filtros

        st.divider()
        st.button("Cerrar sesión", icon=":material/logout:", on_click=cerrar_sesion, type='tertiary')
        st.caption(f"Actualizado: {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    return contenedor_filtros
