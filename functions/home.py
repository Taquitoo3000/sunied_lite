# functions/home.py
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from components.contrasenas import verificar
from components.usuarios import USUARIOS, SECRETARIA_GENERAL, SEGUIMIENTO, ZONAS, zona_de, es_sg
from functions.dashboards.indice_prioridad import calcular_indice_prioridad, PESOS

VERSION = "v2.0"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

COLOR_NIVEL = {"Urgente": "#b91c1c", "Alta": "#ea580c", "Media": "#ca8a04", "Baja": "#16a34a"}
ORDEN_NIVEL = ["Urgente", "Alta", "Media", "Baja"]
ICONO_NIVEL = {"Urgente": "🔴", "Alta": "🟠", "Media": "🟡", "Baja": "🟢"}


# ─────────────────────────────────────────────
# Piezas visuales
# ─────────────────────────────────────────────
def _fecha_hoy() -> str:
    h = datetime.now()
    return f"{DIAS[h.weekday()].capitalize()} {h.day} de {MESES[h.month - 1]} de {h.year}"


def _banner():
    st.markdown(f"""
        <div style="background: #8055AB; padding: 28px 32px; border-radius: 14px; margin-bottom: 8px;">
            <h1 style="color: white; margin: 0; font-size: 2.2rem;">SUNIED Lite
                <span style="display: inline-block; background: rgba(255,255,255,0.18); color: white;
                             padding: 4px 14px; border-radius: 20px; font-size: 0.78rem;
                             font-weight: 600; letter-spacing: 0.5px;">
                    {VERSION}
                </span>
            </h1>
            <p style="color: #EDE4F7; margin: 6px 0 0 0; font-size: 1.05rem;">
                Software de la Unidad de Información Estadística y Documental
            </p>
            <p style="color: #CDB8E6; margin: 2px 0 0 0; font-size: .9rem;">
                Procuraduría de los Derechos Humanos del Estado de Guanajuato · PRODHEG
            </p>
        </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Ingreso
# ─────────────────────────────────────────────
def _ingresar_seguimiento(user, contrasena):
    """Usuarios de Recursos: contraseña propia (hash en secrets) y su persona en SUNIED v6."""
    datos = st.secrets.get("recursos_usuarios", {}).get(user)
    if not datos or not datos.get("contrasena") or not datos.get("persona"):
        st.error("Este usuario aún no está configurado. Avisa a la Unidad de Estadística.")
        return
    if not verificar(contrasena or "", datos["contrasena"]):
        st.error("Contraseña incorrecta")
        return
    s = st.session_state
    s.autenticado = True
    s.usuario = user
    s.persona = str(datos["persona"]).strip()
    s.permisos = set(SEGUIMIENTO[user])
    st.rerun()


def render_login():
    """Pantalla de ingreso. Detiene la app hasta que el usuario entra."""
    _, col, _ = st.columns([1, 2, 1])
    with col:
        _banner()
        st.write("")
        with st.container(border=True):
            st.markdown("##### Iniciar sesión")
            user = st.selectbox("**Usuario:**", options=USUARIOS + list(SEGUIMIENTO), index=None,
                                placeholder="Selecciona tu área", key='sel_miembro')
            sg_pass = None
            if user == SECRETARIA_GENERAL or user in SEGUIMIENTO:
                sg_pass = st.text_input("Contraseña", type="password")
            if st.button("Ingresar", width='stretch', disabled=(user is None), type='primary',
                         icon=":material/login:"):
                if user in SEGUIMIENTO:
                    _ingresar_seguimiento(user, sg_pass)
                elif user == SECRETARIA_GENERAL and sg_pass != st.secrets['SG_PASS']:
                    st.error("Contraseña incorrecta")
                else:
                    st.session_state.autenticado = True
                    st.session_state.usuario = user
                    st.rerun()
    st.stop()


# ─────────────────────────────────────────────
# Índice de prioridad (expedientes en trámite)
# ─────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def _cargar_pendientes(_conn):
    query = """
        select
            e.Expediente, e.SubProcu as Subprocu, e.`Fecha de Inicio` as FechaInicio,
            e.Conclusión as Estatus, c.Inegi as Hecho, q.Dependencia, q.AliasDependencia,
            e.GrupoVulnerable, q.LugarProcedencia, e.`Tipo de Violencia`
        from Expediente as e
            left join Quejas as q on q.Expediente = e.Expediente
            left join Catalogo_Hechos as c on q.Hecho = c.Hecho
        where e.F_Conclusion is null
    """
    df = pd.read_sql(query, _conn).drop_duplicates()
    df["FechaInicio"] = pd.to_datetime(df["FechaInicio"], errors="coerce")
    df = calcular_indice_prioridad(df)

    # Un renglón por expediente: el de mayor puntaje, con todos sus hechos/autoridades juntos
    unir = lambda x: ", ".join(sorted({str(v) for v in x.dropna() if str(v).strip()}))
    extras = df.groupby("Expediente").agg(Hechos=("Hecho", unir), Autoridades=("Dependencia", unir))
    df = (df.sort_values("prioridad_score", ascending=False)
            .drop_duplicates("Expediente")
            .set_index("Expediente").join(extras).reset_index())
    df["DiasAbierto"] = (pd.Timestamp.now().normalize() - df["FechaInicio"]).dt.days
    return df


def _metodologia():
    with st.expander("¿Cómo se calcula la prioridad?", icon=":material/functions:"):
        st.markdown("El puntaje (0–100) es una suma ponderada de 5 componentes, cada uno en escala 0–10:")
        st.latex(r"""
            \text{prioridad} = 10 \times \Big(
                0.30 \cdot S_{gv} + 0.25 \cdot S_{tv} + 0.25 \cdot S_{h}
                + 0.10 \cdot S_{a} + 0.10 \cdot S_{l} \Big)
        """)
        st.markdown("""
        - $S_{gv}$ **Grupo vulnerable** · $S_{tv}$ **Tipo de violencia** · $S_{h}$ **Hecho violatorio** (clasificación INEGI)
        - $S_{a}$ **Autoridad señalada** · $S_{l}$ **Lugar de procedencia**

        **Niveles:** 🔴 Urgente · 🟠 Alta · 🟡 Media · 🟢 Baja.
        Capturar completo el grupo vulnerable, tipo de violencia y hechos hace que el índice sea más preciso.
        """)
        st.caption("Pesos actuales: " + " + ".join(f"{v:.2f}" for v in PESOS.values()))


def _pendientes(conn):
    zona = zona_de(st.session_state.get("usuario"))

    c_tit, c_sel = st.columns([3, 1], vertical_alignment="bottom")
    with c_tit:
        st.subheader("Pendientes por prioridad", anchor=False)
        st.caption("Expedientes en trámite ordenados por su índice de prioridad.")
    if es_sg():
        with c_sel:
            zona = st.selectbox("Subprocuraduría", ["Todas"] + ZONAS, key="home_zona")
            zona = None if zona == "Todas" else zona

    try:
        with st.spinner("Calculando prioridades..."):
            df = _cargar_pendientes(conn)
    except Exception as e:
        st.warning(f"No se pudo calcular el índice de prioridad ({str(e)[:200]}).")
        return
    if zona:
        df = df[df["Subprocu"] == zona]
    if df.empty:
        st.success("No hay expedientes en trámite. 🎉")
        return

    conteo = df["prioridad_nivel"].value_counts()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("En trámite", f"{len(df):,}", border=True)
    c2.metric("🔴 Urgentes", int(conteo.get("Urgente", 0)), border=True)
    c3.metric("🟠 Alta", int(conteo.get("Alta", 0)), border=True)
    c4.metric("Más de 6 meses abiertos", int((df["DiasAbierto"] > 180).sum()), border=True)

    niveles = st.pills("Mostrar niveles", ORDEN_NIVEL, default=["Urgente", "Alta"],
                       selection_mode="multi", format_func=lambda n: f"{ICONO_NIVEL[n]} {n}",
                       key="home_niveles")
    tabla = df[df["prioridad_nivel"].isin(niveles or ORDEN_NIVEL)].sort_values(
        ["prioridad_score", "DiasAbierto"], ascending=[False, False])

    columnas = ["Expediente", "prioridad_nivel", "prioridad_score", "FechaInicio", "DiasAbierto",
                "Estatus", "GrupoVulnerable", "Hechos", "Autoridades"]
    if es_sg() and not zona:
        columnas.insert(1, "Subprocu")
    st.dataframe(
        tabla[columnas], hide_index=True, width='stretch', height=420,
        column_config={
            "Subprocu": "Subprocuraduría",
            "prioridad_nivel": "Nivel",
            "prioridad_score": st.column_config.ProgressColumn(
                "Prioridad", min_value=0, max_value=100, format="%.0f"),
            "FechaInicio": st.column_config.DateColumn("Fecha de inicio", format="DD/MM/YYYY"),
            "DiasAbierto": st.column_config.NumberColumn("Días abierto", format="%d"),
            "GrupoVulnerable": "Grupo vulnerable",
            "Hechos": "Hechos (INEGI)",
            "Autoridades": "Autoridades señaladas",
        },
    )
    st.caption(f"{len(tabla):,} expediente(s) mostrados.")

    with st.expander("Ver gráficas", icon=":material/bar_chart:"):
        g1, g2 = st.columns([1, 2])
        with g1:
            dist = df["prioridad_nivel"].value_counts().reindex(ORDEN_NIVEL).fillna(0).reset_index()
            dist.columns = ["nivel", "cantidad"]
            fig = px.pie(dist, names="nivel", values="cantidad", color="nivel",
                         color_discrete_map=COLOR_NIVEL, hole=0.5, title="Distribución por nivel")
            fig.update_layout(margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig, width='stretch')
        with g2:
            serie = df.dropna(subset=["FechaInicio"]).copy()
            serie["mes"] = serie["FechaInicio"].dt.to_period("M").dt.to_timestamp()
            serie = serie.groupby(["mes", "prioridad_nivel"]).size().reset_index(name="cantidad")
            fig = px.bar(serie, x="mes", y="cantidad", color="prioridad_nivel",
                         color_discrete_map=COLOR_NIVEL, category_orders={"prioridad_nivel": ORDEN_NIVEL},
                         title="Expedientes en trámite por mes de inicio")
            fig.update_layout(margin=dict(t=40, b=10, l=10, r=10), legend_title="", xaxis_title="", yaxis_title="")
            st.plotly_chart(fig, width='stretch')

    d1, d2 = st.columns([3, 1], vertical_alignment="center")
    with d1:
        _metodologia()
    with d2:
        st.download_button(
            "Descargar (CSV)", icon=":material/download:", width='stretch',
            data=tabla[columnas].to_csv(index=False).encode("utf-8-sig"),
            file_name="pendientes_por_prioridad.csv", mime="text/csv",
        )


# ─────────────────────────────────────────────
# Inicio
# ─────────────────────────────────────────────
def _guia():
    with st.expander("¿Cómo funciona el sistema?", icon=":material/help:"):
        st.markdown("""
        - **Buscar**: consultas por expediente, personas, autoridades o búsqueda general. Desde aquí se **edita** una queja.
        - **Nueva Queja**: registro de nuevas quejas (formato de expediente `0123/2026` o `0123/2026-A`).
        - **Reportes y Dashboard**: tablas, reporte semanal y estadísticas de los expedientes.
        - **Asistente Suny** :material/chat:: botón flotante en la esquina inferior derecha para resolver dudas.
        """)


def render(conn):
    _banner()
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    with c1:
        st.subheader(f"Hola, {st.session_state.get('usuario', '')}", anchor=False)
        st.caption("Esto es lo que tienes pendiente hoy.")
    with c2:
        st.badge(_fecha_hoy(), icon=":material/calendar_today:", color="gray")
    st.divider()
    _pendientes(conn)
    st.write("")
    _guia()
    st.session_state.buscar_clicked = False
