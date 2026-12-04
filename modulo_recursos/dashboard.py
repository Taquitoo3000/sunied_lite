"""Dashboard de Recursos (lee MySQL). `conn` es el engine de SQLAlchemy."""
import streamlit as st
import pandas as pd
import plotly.express as px

from . import catalogo as cr
from . import config as cfg
from . import flujo
from .datos import leer

COLOR_TIPO = {"Queja": "#C39BEF", "Revisión": "#821EE0", "Impugnación": "#4B1E78"}


def _barras(df, columna, titulo):
    """Barras por valor del catálogo, apiladas por tipo de recurso (un mismo valor,
    p. ej. 'Desechado', existe en varios tipos)."""
    datos = df.groupby([columna, "Tipo"]).size().reset_index(name="Cantidad")
    orden = datos.groupby(columna)["Cantidad"].sum().sort_values(ascending=False).index.tolist()
    fig = px.bar(datos, x=columna, y="Cantidad", color="Tipo", title=titulo, text="Cantidad",
                 category_orders={columna: orden}, color_discrete_map=COLOR_TIPO)
    fig.update_layout(xaxis_title=None)
    return fig


# ----------------------------
# CARGA DE DATOS
# ----------------------------
@st.cache_data(ttl=300, show_spinner=False)   # la base no se relee en cada clic de un filtro
def cargar_data(_conn):
    conn = _conn
    if conn is None:
        st.stop()
    try:
        df = leer(conn, """
            select Tipo, Expediente, ACMTE, ExpCNDH, Quejoso, ActoControvertido,
                   Recibido, Termino, Proyectando, Estatus, `Determinación`,
                   Notificado, Observaciones
            from Recursos
        """)
    except Exception as e:
        st.error(f"❌ Error al cargar datos: {e}")
        st.stop()

    # Normalizar nombres de columnas (por si vienen con espacios/acentos raros)
    df.columns = [c.strip() for c in df.columns]

    # Acto y determinación al catálogo por tipo de recurso (functions/catalogo_recursos.py)
    df = cr.normalizar_df(df)
    df["ActoControvertido"] = df.pop("Acto")
    df["Determinación"] = df.pop("Determinación normalizada")
    df.insert(df.columns.get_loc("ActoControvertido") + 1, "Causa", df.pop("Causa"))
    df["Proyectando"] = df["Proyectando"].fillna('NA')

    # Convertir fechas
    for col in ["Recibido", "Termino", "Notificado"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)

    return df


# ----------------------------
# SEGUIMIENTO DEL FLUJO (asignación y plazos)
# ----------------------------
def _seguimiento_flujo(conn, tipo_sel):
    """Sin asignar, carga y plazos por proyectista, y tiempos de asignación y de atención.
    Solo si la base ya tiene el flujo (database/migracion_recursos.py)."""
    if not flujo.disponible(conn):
        return
    try:
        df = leer(conn, "SELECT id, Tipo, Expediente, Recibido, Termino, Proyectando, Estatus, "
                        "FechaAsignacion, FechaConcluido FROM Recursos")
    except Exception as e:
        st.caption(f"No se pudo cargar el seguimiento del flujo ({e}).")
        return
    if tipo_sel != "Todos":
        df = df[df["Tipo"] == tipo_sel]
    for c in ("Recibido", "Termino", "FechaAsignacion", "FechaConcluido"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    abiertos = df[~df["Estatus"].map(flujo.concluido)]
    sin = abiertos[abiertos["Proyectando"].fillna("").str.strip() == ""]
    hoy = pd.Timestamp.today().normalize()
    dias = (abiertos["Termino"] - hoy).dt.days
    a_asignar = (df["FechaAsignacion"].dt.normalize() - df["Recibido"]).dt.days
    a_concluir = (df["FechaConcluido"].dt.normalize() - df["FechaAsignacion"].dt.normalize()).dt.days

    st.subheader("Seguimiento de la asignación")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Sin proyectista", len(sin))
    m2.metric("🔴 Vencidos", int((dias < 0).sum()), help="En trámite con término ya pasado.")
    m3.metric(f"🟠 Vencen en {flujo.DIAS_POR_VENCER} días", int(dias.between(0, flujo.DIAS_POR_VENCER).sum()))
    m4.metric("Días a asignar (prom.)", f"{a_asignar[a_asignar >= 0].mean():.1f}"
              if (a_asignar >= 0).any() else "N/A", help="De Recibido a la asignación (desde que existe el flujo).")
    m5.metric("Días de atención (prom.)", f"{a_concluir[a_concluir >= 0].mean():.1f}"
              if (a_concluir >= 0).any() else "N/A", help="De la asignación a CONCLUIDO (desde que existe el flujo).")

    nombres = flujo.proyectistas()
    carga = flujo.carga(conn, nombres) if tipo_sel == "Todos" else None
    c1, c2 = st.columns([3, 2])
    with c1:
        if carga is not None and not carga.empty:
            largo = carga.melt(id_vars="Proyectista", var_name="Situación", value_name="Recursos")
            fig = px.bar(largo, x="Proyectista", y="Recursos", color="Situación", barmode="group",
                         title="Carga por proyectista (en trámite)",
                         color_discrete_sequence=["#821EE0", "#D62728", "#FF9F1C"])
            st.plotly_chart(fig, width="stretch")
        elif tipo_sel != "Todos":
            st.caption("La carga por proyectista se muestra con el tipo «Todos».")
    with c2:
        st.markdown("**Sin proyectista**")
        if sin.empty:
            st.caption("Todos los recursos en trámite tienen proyectista.")
        else:
            st.dataframe(sin[["Tipo", "Expediente", "Recibido", "Termino"]], hide_index=True, width="stretch",
                         column_config={"Recibido": st.column_config.DateColumn("Recibido", format="DD/MM/YYYY"),
                                        "Termino": st.column_config.DateColumn("Término", format="DD/MM/YYYY")})
    vencidos = abiertos[dias < 0]
    if not vencidos.empty:
        with st.expander(f"🔴 {len(vencidos)} recurso(s) vencido(s)"):
            st.dataframe(vencidos.assign(**{"Días vencido": -dias[dias < 0]})
                         [["Proyectando", "Tipo", "Expediente", "Estatus", "Termino", "Días vencido"]]
                         .sort_values("Días vencido", ascending=False),
                         hide_index=True, width="stretch",
                         column_config={"Termino": st.column_config.DateColumn("Término", format="DD/MM/YYYY")})
    st.divider()


# ----------------------------
# RENDER DEL DASHBOARD
# ----------------------------
def render(conn, contenedor_filtros):
    conn = conn if conn is not None else cfg.motor()
    with st.spinner("Cargando datos desde el servidor..."):
        df = cargar_data(conn)

    if df.empty:
        st.warning("No hay datos disponibles.")
        return
    # ----------------------------
    # FILTROS (sidebar)
    # ----------------------------
    with contenedor_filtros:
        tipos = ["Todos"]+sorted(df["Tipo"].dropna().unique())
        tipo_sel = st.selectbox("Tipo", tipos)
        if tipo_sel=="Todos": df=df
        else: df = df[df["Tipo"]==tipo_sel]

    # Aplicar filtros
    with st.container(border=True):
        ci1,ci2=st.columns(2)
        with ci1:
            estatus_list = sorted(df["Estatus"].dropna().unique())
            estatus_sel = st.multiselect("Estatus", estatus_list, default=estatus_list)
        with ci2:
            determinacion_list = sorted(df["Determinación"].unique())
            determinacion_sel = st.multiselect(
                "Determinación", determinacion_list, default=determinacion_list
            )
    df_filtrado = df[
        df["Estatus"].isin(estatus_sel)
        & df["Determinación"].isin(determinacion_sel)
    ]

    # ----------------------------
    # MÉTRICAS
    # ----------------------------
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total de expedientes", len(df_filtrado))
    col2.metric("Concluidos", (df_filtrado["Estatus"] == "CONCLUIDO").sum())
    col3.metric(
        "En trámite",
        len(df_filtrado) - (df_filtrado["Estatus"] == "CONCLUIDO").sum(),
    )
    fechas_mal = 0
    if "Termino" in df_filtrado.columns and "Recibido" in df_filtrado.columns:
        # "Termino" es la fecha límite, así que esto es el plazo otorgado,
        # no lo que tardó el trámite. Un término anterior a la recepción es
        # un error de captura y no entra al promedio.
        plazo = (df_filtrado["Termino"] - df_filtrado["Recibido"]).dt.days
        fechas_mal = int((plazo < 0).sum())
        dias_prom = plazo[plazo >= 0].mean()
        col4.metric(
            "Plazo promedio (días)",
            f"{dias_prom:.1f}" if pd.notna(dias_prom) else "N/A",
            help="Días entre Recibido y Término. Excluye registros con Término anterior a Recibido.",
        )

    if fechas_mal:
        with st.expander(f"⚠️ {fechas_mal} expediente(s) con Término anterior a Recibido (revisar captura)"):
            malos = df_filtrado[df_filtrado["Termino"] < df_filtrado["Recibido"]]
            st.dataframe(
                malos[["Tipo", "Expediente", "Recibido", "Termino", "Proyectando", "Estatus"]],
                hide_index=True, width="stretch",
                column_config={
                    "Recibido": st.column_config.DateColumn("Recibido", format="DD/MM/YYYY"),
                    "Termino": st.column_config.DateColumn("Término", format="DD/MM/YYYY"),
                })

    st.divider()
    _seguimiento_flujo(conn, tipo_sel)

    # ----------------------------
    # GRÁFICAS
    # ----------------------------
    c1, c2 = st.columns(2)
    with c1:
        fig_proyectando = px.pie(
            df_filtrado, names="Proyectando", title="Distribución por Proyectista",
            color_discrete_sequence=px.colors.sequential.Purples_r,
        )
        st.plotly_chart(fig_proyectando, width='stretch')

    with c2:
        if df_filtrado["Recibido"].notna().any():
            df_mensual = (
                df_filtrado.dropna(subset=["Recibido"])
                .groupby(df_filtrado["Recibido"].dt.to_period("M"))
                .size()
                .reset_index(name="Cantidad")
            )
            df_mensual["Recibido"] = df_mensual["Recibido"].astype(str)
            fig_tendencia = px.line(
                df_mensual, x="Recibido", y="Cantidad", title="Expedientes recibidos por mes", markers=True,color_discrete_sequence=["#821EE0"]
            )
            st.plotly_chart(fig_tendencia, width='stretch')
    if df_filtrado.empty:
        st.info("No hay expedientes con esos filtros.")
        return
    cc1,cc2=st.columns(2)
    with cc1:
        st.plotly_chart(_barras(df_filtrado, "ActoControvertido", "Actos controvertidos"), width='stretch')
    with cc2:
        st.plotly_chart(_barras(df_filtrado, "Determinación", "Determinaciones"), width='stretch')
    revision = df_filtrado[df_filtrado["Tipo"] == "Revisión"]
    if not revision.empty:
        st.plotly_chart(_barras(revision, "Causa", "Causa del acuerdo impugnado (recurso de revisión)"),
                        width='stretch')
    por_definir = df_filtrado[(df_filtrado["ActoControvertido"] == cr.POR_DEFINIR)
                              | (df_filtrado["Determinación"] == cr.POR_DEFINIR)]
    if not por_definir.empty:
        st.caption(f"{len(por_definir)} expediente(s) en «{cr.POR_DEFINIR}»: lo capturado no alcanza para "
                   "ubicarlo en el catálogo. Se corrige al editar el expediente en Recursos.")


    st.divider()

    # ----------------------------
    # TABLA DETALLADA
    # ----------------------------
    st.subheader("Detalle de expedientes")
    st.dataframe(df_filtrado, width='stretch', hide_index=True)

    # Botón de descarga
    csv = df_filtrado.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "⬇️ Descargar CSV filtrado",
        data=csv,
        file_name="recursos_filtrados.csv",
        mime="text/csv",
    )