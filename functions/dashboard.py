import streamlit as st
from components.usuarios import es_sg
from functions.dashboards import general, monitoreo

MODOS = {
    "general": {
        "icono": ":material/public:",
        "titulo": "General",
        "descripcion": "Estadísticas generales de los expedientes de queja. "
                       "Rankings de autoridades y geolocalizaciones.",
    },
    "monitoreo": {
        "icono": ":material/monitoring:",
        "titulo": "Monitoreo de capturas",
        "descripcion": "Actividad y calidad de captura de cada Subprocuraduría.",
    },
}


def render(conn, contenedor_filtros):
    # Las Subprocuradurías solo tienen el General; Secretaría General también tiene Monitoreo.
    modos = MODOS if es_sg() else {"general": MODOS["general"]}

    s = st.session_state
    if s.get("recien_llegado") or s.get("modo_dash") not in modos:
        s.modo_dash = "general"
        s.pop("modo_dash_sel", None)

    c_tit, c_ref = st.columns([4, 1], vertical_alignment="center")
    with c_tit:
        if len(modos) > 1:
            # Si se "deselecciona", vuelve a marcar el modo vigente
            if s.get("modo_dash_sel") is None:
                s.modo_dash_sel = s.modo_dash
            elegido = st.segmented_control(
                "Dashboard", list(modos), key="modo_dash_sel", label_visibility="collapsed",
                format_func=lambda k: f"{modos[k]['icono']} {modos[k]['titulo']}",
            )
            if elegido:
                st.session_state.modo_dash = elegido
        else:
            st.markdown(f"### {modos['general']['icono']} Dashboard {modos['general']['titulo']}")
    with c_ref:
        if st.button("Actualizar", icon=":material/refresh:", width='stretch',
                     help="Vuelve a leer los datos de la base (se guardan 5 minutos en memoria)."):
            st.cache_data.clear()
            st.rerun()

    modo = st.session_state.modo_dash or "general"
    st.caption(modos[modo]["descripcion"])
    st.markdown("---")

    if modo == "general":
        general.render(conn, contenedor_filtros)
    elif modo == "monitoreo":
        monitoreo.render(conn, contenedor_filtros)
