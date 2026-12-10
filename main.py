# main.py
import uuid
import streamlit as st
from components import suny, novedades
from components.usuarios import es_sg, es_seguimiento
import modulo_recursos
from modulo_recursos import vista as rc_vista, dashboard as rc_dashboard
from database import obtener_catalogos, get_connection_mysql, log_event
from components.sidebar import render_sidebar
from functions import home, buscar, reports, status, nueva_NR, editar, nueva_R, dashboard
from datetime import datetime

# Configuración de página
st.set_page_config(
    page_title="SUNIED Lite",
    page_icon="img/loguito.png",
    layout="wide",
    menu_items={}
)

# CSS personalizado
def load_css():
    with open("style.css", "r", encoding="utf-8") as f:
        css = f.read()
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

# Inicializar estado de sesión
def init_session_state():
    if 'session_id' not in st.session_state:
        st.session_state.session_id = uuid.uuid4().hex[:8]
        st.session_state.start_time = datetime.now()
    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False
    if 'last_page' not in st.session_state:
        st.session_state.last_page = None
    if 'expediente_editar' not in st.session_state:
        st.session_state.expediente_editar = ""
    if 'buscar_clicked' not in st.session_state:
        st.session_state.buscar_clicked = False

# Función principal
def main():
    load_css()
    init_session_state()
    if not st.session_state.autenticado:
        home.render_login()   # detiene la app hasta que se ingresa

    # Aviso de actualización (una vez por sesión, justo después de iniciar sesión)
    #novedades.mostrar_una_vez()

    # Conexión a BD
    conn = get_connection_mysql()
    if not conn:
        st.error("No se pudo conectar a la base de datos")
        st.stop()

    usuario = st.session_state.usuario

    # Registrar inicio de sesión (solo una vez)
    if "logged" not in st.session_state:
        log_event(conn, st.session_state.session_id, usuario, {"": ""}, "NEW_SESSION", None)
        st.session_state.logged = True

    if es_seguimiento():
        _app_recursos(conn, usuario)
        return

    catalogos = obtener_catalogos(conn)

    # ── Páginas ────────────────────────────────────────────
    def pg_inicio():
        home.render(conn)

    def pg_buscar():
        buscar.render(conn, catalogos)

    def pg_nueva_queja():
        s = st.session_state
        # Al llegar por el menú se empieza una captura nueva; solo se edita
        # cuando se llega desde el botón "Editar" de Buscar.
        if not s.pop("_ir_editar", False) and s.get("recien_llegado"):
            if s.get("modo_edicion"):
                # Venía de editar: no arrastrar autoridades/personas de ese expediente
                for k in [k for k in s.keys() if k.startswith(("autoridades_", "personas_"))]:
                    del s[k]
            s.modo_edicion = False
            s.expediente_editar = ""
        if s.get('modo_edicion') and s.get('expediente_editar'):
            editar.render(conn, catalogos, modo_edicion=True, expediente_editar=s.expediente_editar)
        else:
            editar.render(conn, catalogos, modo_edicion=False)

    def pg_nueva_r():
        nueva_R.render(conn, catalogos)

    def pg_nueva_nr():
        nueva_NR.render(conn, catalogos)

    def pg_estatus():
        status.render(conn, catalogos)

    def pg_reportes():
        reports.render(conn, catalogos)

    def pg_dashboard():
        dashboard.render(conn, contenedor_filtros)

    paginas = {
        "": [
            st.Page(pg_inicio, title="Inicio", icon=":material/home:", url_path="inicio", default=True),
            st.Page(pg_buscar, title="Buscar", icon=":material/search:", url_path="buscar"),
        ],
        "Captura": [
            st.Page(pg_nueva_queja, title="Nueva Queja", icon=":material/note_add:", url_path="nueva-queja"),
        ],
        "Estadística": [
            st.Page(pg_reportes, title="Reportes", icon=":material/summarize:", url_path="reportes"),
            st.Page(pg_dashboard, title="Dashboard", icon=":material/dashboard:", url_path="dashboard"),
        ],
    }
    if es_sg():
        paginas["Captura"] += [
            st.Page(pg_nueva_r, title="Nueva Recomendación", icon=":material/gavel:", url_path="nueva-recomendacion"),
            st.Page(pg_nueva_nr, title="Nueva No Recomendación", icon=":material/do_not_disturb_on:", url_path="nueva-no-recomendacion"),
            st.Page(pg_estatus, title="Modificar Estatus", icon=":material/sync:", url_path="estatus"),
        ]
    # Para que otras pantallas puedan saltar a una página (st.switch_page)
    st.session_state["_paginas"] = {p.url_path: p for grupo in paginas.values() for p in grupo}

    st.logo(
        "img/logo_horizontal.png",
        icon_image="img/loguito.png",    # versión chica cuando el sidebar se colapsa
        link="https://unied-prodheg.vercel.app/",
        size="large",
    )
    contenedor_filtros = render_sidebar()
    pg = st.navigation(paginas)
    st.session_state.opcion_actual = pg.title

    # Log de navegación (antes de pg.run: las páginas pueden hacer st.rerun)
    st.session_state.recien_llegado = st.session_state.last_page != pg.title
    if st.session_state.recien_llegado:
        log_data = {
            "expediente_editar": st.session_state.get("expediente_editar"),
            "busqueda_principal": st.session_state.get("busqueda_principal"),
            "busqueda_persona": st.session_state.get("busqueda_persona"),
            "busqueda_autoridad": st.session_state.get("busqueda_autoridad"),
            "messages": st.session_state.get("messages"),
        }
        log_event(conn, st.session_state.session_id, usuario, log_data, "NAVIGATION",
                  pg.title.encode('ascii', 'ignore').decode())
        st.session_state.last_page = pg.title

    pg.run()

    # Footer
    render_footer()

    with st.container(key='chat-flotante'):
        with st.popover(":material/chat: Asistente Suny", type='primary'):
            suny.chat_asistente()

def _app_recursos(conn, usuario):
    """Seguimiento 1 y 2: solo Recursos (datos en MySQL, mismo módulo que SUNIED v6)."""
    s = st.session_state
    modulo_recursos.configurar(
        motor=get_connection_mysql,
        registrar=lambda mensaje: log_event(conn, s.session_id, usuario, {"accion": mensaje},
                                            "RECURSOS", mensaje[:250]),
        usuario=lambda: s.get("persona"),
        avisos_en_menu=True,                 # en Lite no hay Inicio
    )

    def pg_recursos():
        rc_vista.al_entrar(s.recien_llegado)
        rc_vista.render(conn)

    def pg_dashboard_recursos():
        rc_dashboard.render(conn, contenedor_filtros)

    paginas = {"Recursos": [
        st.Page(pg_recursos, title="Recursos", icon=":material/description:", url_path="recursos", default=True),
        st.Page(pg_dashboard_recursos, title="Dashboard de recursos", icon=":material/dashboard:",
                url_path="dashboard-recursos"),
    ]}
    s["_paginas"] = {p.url_path: p for grupo in paginas.values() for p in grupo}
    st.logo("img/logo_horizontal.png", icon_image="img/loguito.png",
            link="https://unied-prodheg.vercel.app/", size="large")
    contenedor_filtros = render_sidebar()
    pg = st.navigation(paginas)
    s.opcion_actual = pg.title
    s.recien_llegado = s.last_page != pg.title
    if s.recien_llegado:
        log_event(conn, s.session_id, usuario, {}, "NAVIGATION", pg.title)
        s.last_page = pg.title
    pg.run()
    render_footer()


def render_footer():
    st.markdown("""
    <hr>
    <div style="text-align: center; color: grey; font-size: 0.9em;">
        © 2026 Unidad de Información Estadística y Documental - PRODHEG |
        Desarrollado por <a href="https://taquitoo3000.github.io/isael/" style="color: mediumorchid;">SECtech</a>
    </div>
    """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()
