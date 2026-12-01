"""Monitoreo de capturas de las Subprocuradurías (solo Secretaría General).

Combina dos fuentes:
  - La base de expedientes: qué se capturó, cuándo y qué tan completo.
  - La bitácora `acceso_logs`: quién entra a la plataforma y qué guarda
    (los eventos CAPTURA_QUEJA / EDICION_QUEJA se registran desde SUNIED Lite v2.0).
"""
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from components.usuarios import ZONAS, zona_de

PATRON_EXPEDIENTE = r'^\d{4}/\d{4}(-[A-E])?$'

INCIDENCIAS = {
    "formato":   "Formato de expediente inválido",
    "zona":      "Zona del expediente ≠ Subprocuraduría",
    "duplicado": "Posible duplicado",
    "futura":    "Fecha de inicio futura",
    "anio":      "Año de la fecha ≠ año del expediente",
    "autoridad": "Sin autoridad señalada",
    "persona":   "Sin persona quejosa/agraviada",
    "resumen":   "Sin resumen de hechos",
}


# ─────────────────────────────────────────────
# Carga de datos
# ─────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def cargar_expedientes(_conn, anio_desde):
    query = f"""
        select
            e.Expediente, e.SubProcu as Subprocu, e.`Fecha de Inicio` as FechaInicio,
            e.F_Conclusion, e.Conclusión as Estatus,
            coalesce(q.n, 0) as n_autoridades,
            coalesce(p.n, 0) as n_personas,
            coalesce(m.n, 0) as n_resumen
        from Expediente as e
            left join (select Expediente, count(*) as n from Quejas
                       where Autoridad is not null group by Expediente) as q on q.Expediente = e.Expediente
            left join (select Expediente, count(*) as n from Quejosos_Ampliado
                       group by Expediente) as p on p.Expediente = e.Expediente
            left join (select Expediente, count(*) as n from Quejas_Motivos
                       where Motivo is not null and trim(Motivo) <> '' group by Expediente) as m
                   on m.Expediente = e.Expediente
        where year(e.`Fecha de Inicio`) >= {int(anio_desde)}
           or e.Expediente regexp '/({int(anio_desde)}|{int(anio_desde) + 1})'
    """
    df = pd.read_sql(query, _conn)
    df["FechaInicio"] = pd.to_datetime(df["FechaInicio"], errors="coerce")
    df["F_Conclusion"] = pd.to_datetime(df["F_Conclusion"], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def cargar_bitacora(_conn, dias=120):
    query = f"""
        select ip as Usuario, evento as Evento, pagina as Pagina, timestamp as Fecha
        from acceso_logs
        where timestamp >= now() - interval {int(dias)} day
    """
    df = pd.read_sql(query, _conn)
    df["Fecha"] = pd.to_datetime(df["Fecha"], errors="coerce")
    df["Subprocu"] = df["Usuario"].map(zona_de)
    return df


# ─────────────────────────────────────────────
# Reglas de calidad
# ─────────────────────────────────────────────
def analizar(df):
    """Agrega número, año, zona e incidencias de captura a cada expediente."""
    df = df.copy()
    exp = df["Expediente"].fillna("").str.strip()
    partes = exp.str.extract(r'^0*(\d+)\s*/\s*(\d{4})\s*(?:-\s*([A-Za-z]))?')
    df["Numero"] = pd.to_numeric(partes[0], errors="coerce")
    df["AnioExp"] = pd.to_numeric(partes[1], errors="coerce")
    df["ZonaExp"] = partes[2].str.upper()
    df["Anio"] = df["AnioExp"].fillna(df["FechaInicio"].dt.year)
    letra_sub = df["Subprocu"].fillna("").str[0]

    hoy = pd.Timestamp.now().normalize()
    zona_efectiva = df["ZonaExp"].fillna(letra_sub)
    llave = df["Numero"].astype("Int64").astype(str) + "/" + df["Anio"].astype("Int64").astype(str) + "-" + zona_efectiva

    reglas = {
        "formato":   ~exp.str.match(PATRON_EXPEDIENTE),
        "zona":      df["ZonaExp"].notna() & (df["ZonaExp"] != letra_sub),
        "duplicado": df["Numero"].notna() & llave.duplicated(keep=False),
        "futura":    df["FechaInicio"] > hoy,
        "anio":      df["AnioExp"].notna() & df["FechaInicio"].notna()
                     & (df["AnioExp"] != df["FechaInicio"].dt.year),
        "autoridad": df["n_autoridades"] == 0,
        "persona":   df["n_personas"] == 0,
        "resumen":   df["n_resumen"] == 0,
    }
    for clave, mask in reglas.items():
        df[f"inc_{clave}"] = mask.fillna(False).astype(bool)
    cols = [f"inc_{c}" for c in INCIDENCIAS]
    df["n_incidencias"] = df[cols].sum(axis=1)
    df["Incidencias"] = df[cols].apply(
        lambda r: " · ".join(INCIDENCIAS[c[4:]] for c in cols if r[c]), axis=1)
    return df


def _rangos(numeros):
    """[1,2,3,7,9,10] -> '1–3, 7, 9–10'"""
    numeros = sorted(numeros)
    if not numeros:
        return ""
    tramos, ini, prev = [], numeros[0], numeros[0]
    for n in numeros[1:]:
        if n == prev + 1:
            prev = n
            continue
        tramos.append(f"{ini:04d}" if ini == prev else f"{ini:04d}–{prev:04d}")
        ini = prev = n
    tramos.append(f"{ini:04d}" if ini == prev else f"{ini:04d}–{prev:04d}")
    return ", ".join(tramos)


# ─────────────────────────────────────────────
# Vista
# ─────────────────────────────────────────────
def render(conn, contenedor_filtros):
    anio_actual = datetime.now().year
    with st.spinner("Cargando capturas..."):
        df = analizar(cargar_expedientes(conn, anio_actual - 1))
        bit = cargar_bitacora(conn)

    with contenedor_filtros:
        st.header("⚙️ Filtros")
        anios = sorted({int(a) for a in df["Anio"].dropna() if anio_actual - 1 <= a <= anio_actual}, reverse=True)
        anio = st.selectbox("Año del expediente", anios or [anio_actual], key="mon_anio")
        subs = st.multiselect("Subprocuraduría", ZONAS, default=ZONAS, key="mon_subs")

    hoy = pd.Timestamp.now().normalize()
    df_a = df[(df["Anio"] == anio) & df["Subprocu"].isin(subs)]
    bit_f = bit[bit["Subprocu"].isin(subs)]

    # ── KPIs ─────────────────────────────────
    ult7 = df_a["FechaInicio"].between(hoy - pd.Timedelta(days=6), hoy)
    con_inc = int((df_a["n_incidencias"] > 0).sum())
    numeros_anio = df[(df["Anio"] == anio)]["Numero"].dropna().astype(int)
    faltantes = sorted(set(range(1, numeros_anio.max() + 1)) - set(numeros_anio)) if len(numeros_anio) else []

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Quejas capturadas {anio}", f"{len(df_a):,}", border=True)
    k2.metric("Inicio en los últimos 7 días", int(ult7.sum()), border=True)
    k3.metric("Con incidencias de captura", f"{con_inc:,}",
              f"{con_inc / len(df_a) * 100:.1f}% del total" if len(df_a) else None,
              delta_color="off", border=True)
    k4.metric("Folios faltantes", f"{len(faltantes):,}",
              help="Números del consecutivo del año que no aparecen en la base (todas las zonas).",
              border=True)

    # ── Resumen por Subprocuraduría ──────────
    st.subheader("Resumen por Subprocuraduría", anchor=False)
    hace30 = hoy - pd.Timedelta(days=29)
    resumen = []
    for sub in subs:
        d = df_a[df_a["Subprocu"] == sub]
        b = bit_f[bit_f["Subprocu"] == sub]
        ultima = d.loc[d["FechaInicio"] <= hoy, "FechaInicio"].max()
        resumen.append({
            "Subprocuraduría": sub,
            "Capturadas": len(d),
            "Últimos 7 días": int(d["FechaInicio"].between(hoy - pd.Timedelta(days=6), hoy).sum()),
            "Últimos 30 días": int(d["FechaInicio"].between(hace30, hoy).sum()),
            "Última fecha de inicio": ultima,
            "Días sin capturar": (hoy - ultima).days if pd.notna(ultima) else None,
            "En trámite": int(d["F_Conclusion"].isna().sum()),
            "% completas": (d["n_incidencias"] == 0).mean() * 100 if len(d) else None,
            "Con incidencias": int((d["n_incidencias"] > 0).sum()),
            "Sesiones (30 días)": int(((b["Evento"] == "NEW_SESSION") & (b["Fecha"] >= hace30)).sum()),
            "Último acceso": b["Fecha"].max(),
        })
    st.dataframe(
        pd.DataFrame(resumen), hide_index=True, width='stretch',
        column_config={
            "Última fecha de inicio": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm"),
            "% completas": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
            "Días sin capturar": st.column_config.NumberColumn(
                help="Días desde la fecha de inicio más reciente capturada."),
        },
    )

    tab_t, tab_c, tab_f, tab_a = st.tabs([
        "📈 Capturas en el tiempo", "🧹 Calidad de captura", "🔢 Folios faltantes", "👤 Actividad en la plataforma"])

    # ── Capturas en el tiempo ────────────────
    with tab_t:
        semanas = st.slider("Semanas a mostrar", 4, 52, 12, key="mon_semanas")
        desde = hoy - pd.Timedelta(weeks=semanas)
        serie = df_a[df_a["FechaInicio"].between(desde, hoy)].copy()
        if serie.empty:
            st.info("Sin capturas en el periodo.")
        else:
            serie["Semana"] = serie["FechaInicio"].dt.to_period("W-SUN").dt.start_time
            serie = serie.groupby(["Semana", "Subprocu"]).size().reset_index(name="Quejas")
            fig = px.bar(serie, x="Semana", y="Quejas", color="Subprocu", barmode="group",
                         category_orders={"Subprocu": ZONAS},
                         title="Quejas por semana de inicio")
            fig.update_layout(legend_title="", xaxis_title="", yaxis_title="", margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig, width='stretch')

    # ── Calidad de captura ───────────────────
    with tab_c:
        filas = []
        for clave, nombre in INCIDENCIAS.items():
            for sub, n in df_a.groupby("Subprocu")[f"inc_{clave}"].sum().items():
                if n:
                    filas.append({"Incidencia": nombre, "Subprocuraduría": sub, "Expedientes": int(n)})
        if not filas:
            st.success("Sin incidencias de captura en el periodo. 🎉")
        else:
            fig = px.bar(pd.DataFrame(filas), y="Incidencia", x="Expedientes", color="Subprocuraduría",
                         orientation="h", category_orders={"Subprocuraduría": ZONAS},
                         title="Incidencias por tipo")
            fig.update_layout(legend_title="", yaxis_title="", xaxis_title="", margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig, width='stretch')

            tipos = st.multiselect("Filtrar por incidencia", list(INCIDENCIAS.values()), key="mon_tipos")
            detalle = df_a[df_a["n_incidencias"] > 0]
            if tipos:
                claves = [c for c, n in INCIDENCIAS.items() if n in tipos]
                detalle = detalle[detalle[[f"inc_{c}" for c in claves]].any(axis=1)]
            detalle = detalle.sort_values(["Subprocu", "FechaInicio"], ascending=[True, False])
            cols = ["Expediente", "Subprocu", "FechaInicio", "Estatus", "Incidencias"]
            st.dataframe(detalle[cols], hide_index=True, width='stretch', height=380,
                         column_config={"Subprocu": "Subprocuraduría",
                                        "FechaInicio": st.column_config.DateColumn("Fecha de inicio", format="DD/MM/YYYY")})
            st.download_button("Descargar incidencias (CSV)", icon=":material/download:",
                               data=detalle[cols].to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"incidencias_captura_{anio}.csv", mime="text/csv")
        with st.expander("¿Qué revisa cada incidencia?", icon=":material/help:"):
            st.markdown("""
            - **Formato inválido**: el número no sigue `0123/2026` o `0123/2026-A` (espacios, minúsculas, puntos, dígitos de más).
            - **Zona ≠ Subprocuraduría**: la letra del expediente no coincide con la Subprocuraduría registrada.
            - **Posible duplicado**: el mismo número y año aparece más de una vez para la misma zona (p. ej. `0664/2026` y `0664/2026-B`).
            - **Fecha futura / año distinto**: la fecha de inicio es posterior a hoy o no corresponde al año del expediente.
            - **Sin autoridad / persona / resumen**: la queja se guardó sin esa información.
            """)

    # ── Folios faltantes ─────────────────────
    with tab_f:
        st.caption("La numeración de expedientes es un consecutivo único para todas las zonas. "
                   "Un folio faltante puede ser una queja que aún no se captura o un número que no se usó.")
        if not faltantes:
            st.success(f"No hay folios faltantes en {anio}.")
        else:
            c1, c2 = st.columns(2)
            c1.metric("Último folio capturado", f"{int(numeros_anio.max()):04d}/{anio}")
            c2.metric("Folios faltantes", f"{len(faltantes):,}")
            st.text_area("Folios faltantes", _rangos(faltantes), height=150, disabled=True,
                         label_visibility="collapsed")

    # ── Actividad en la plataforma ───────────
    with tab_a:
        st.caption("Basado en la bitácora de accesos de los últimos 120 días. Las capturas y ediciones "
                   "guardadas se registran a partir de SUNIED Lite v2.0.")
        if bit_f.empty:
            st.info("Sin actividad registrada.")
        else:
            act = bit_f.copy()
            act["Semana"] = act["Fecha"].dt.to_period("W-SUN").dt.start_time
            ses = act[act["Evento"] == "NEW_SESSION"].groupby(["Semana", "Usuario"]).size().reset_index(name="Sesiones")
            fig = px.line(ses, x="Semana", y="Sesiones", color="Usuario", markers=True,
                          title="Sesiones por semana")
            fig.update_layout(legend_title="", xaxis_title="", yaxis_title="", margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig, width='stretch')

            ult30 = act[act["Fecha"] >= hace30]
            tabla = ult30.groupby("Usuario").agg(
                Sesiones=("Evento", lambda e: int((e == "NEW_SESSION").sum())),
                # Versiones anteriores guardaban " Nueva Queja" (con espacio por el emoji del menú)
                Visitas_captura=("Pagina", lambda p: int((p.fillna("").str.strip() == "Nueva Queja").sum())),
                Quejas_guardadas=("Evento", lambda e: int((e == "CAPTURA_QUEJA").sum())),
                Ediciones=("Evento", lambda e: int((e == "EDICION_QUEJA").sum())),
            ).reset_index()
            tabla = tabla.merge(act.groupby("Usuario")["Fecha"].max().rename("Último acceso").reset_index(),
                                on="Usuario", how="right").fillna(0)
            st.markdown("**Últimos 30 días**")
            st.dataframe(tabla.sort_values("Usuario"), hide_index=True, width='stretch',
                         column_config={
                             "Visitas_captura": "Visitas a Nueva Queja",
                             "Quejas_guardadas": "Quejas guardadas",
                             "Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm"),
                         })
