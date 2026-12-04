"""Bloque «Para ti»: avisos personales de Recursos (asignaciones, pendientes por asignar, plazos).

En v6 se muestra en Inicio; en Lite, arriba del menú de Recursos.
`ir_a(vista, id_recurso=None)` es cómo la app abre Recursos en esa vista.
"""
import pandas as pd
import streamlit as st

from . import config as cfg
from . import flujo
from .config import has_perm
from .datos import transaccion

ESTILOS = {
    "info":    (st.info,    ":material/info:"),
    "aviso":   (st.warning, ":material/warning:"),
    "urgente": (st.error,   ":material/priority_high:"),
    "ok":      (st.success, ":material/check_circle:"),
}
MAX_VISIBLES = 4


def _marcar(eng, ids):
    try:
        transaccion(eng, lambda con: flujo.marcar_leidos(con, ids))
    except Exception:
        pass                                   # que un aviso no se marque no debe impedir abrirlo


def _aviso(eng, a, ir_a):
    funcion, icono = ESTILOS.get(str(a.Tipo).lower(), ESTILOS["info"])
    fecha = pd.to_datetime(a.Fecha).strftime("%d/%m/%Y %H:%M")
    col_msg, col_abrir, col_leido = st.columns([10, 2, 1], vertical_alignment="center")
    with col_msg:
        funcion(f"**{a.Titulo}**  \n{a.Mensaje}  \n:gray[{fecha}]", icon=icono)
    if pd.notna(a.IdRecurso) and col_abrir.button("Abrir", key=f"aviso_abrir_{a.Id}", width="stretch",
                                                   type="primary"):
        _marcar(eng, [a.Id])
        ir_a("editar", int(a.IdRecurso))
        st.rerun()
    if col_leido.button("", key=f"aviso_leido_{a.Id}", icon=":material/done:", help="Marcar como leído",
                        type="tertiary"):
        _marcar(eng, [a.Id])
        st.rerun()


def render(eng, ir_a):
    if not flujo.disponible(eng):
        return
    yo = cfg.usuario()
    try:
        avisos = flujo.avisos_de(eng, yo)
        n_sin = flujo.contar_sin_asignar(eng) if has_perm(flujo.PERMISO_ASIGNAR) else 0
        vencidos, por_vencer = (flujo.plazos_de(eng, yo) if has_perm(flujo.PERMISO_PROYECTISTA) else (0, 0))
    except Exception as e:
        st.caption(f"No se pudieron cargar tus avisos ({e}).")
        return
    if avisos.empty and not (n_sin or vencidos or por_vencer):
        return

    st.markdown("##### Para ti")
    if n_sin:
        c1, c2 = st.columns([10, 3], vertical_alignment="center")
        c1.warning(f"**{n_sin} recurso(s) sin proyectista.** Asígnalos y presiona ENVIAR.",
                   icon=":material/assignment_ind:")
        if c2.button("Asignar ahora", type="primary", key="aviso_asignar", width="stretch"):
            ir_a("asignar")
            st.rerun()
    if vencidos or por_vencer:
        partes = ([f"**{vencidos} vencido(s)**"] if vencidos else []) + \
                 ([f"**{por_vencer}** vence(n) en {flujo.DIAS_POR_VENCER} días o menos"] if por_vencer else [])
        c1, c2 = st.columns([10, 3], vertical_alignment="center")
        (c1.error if vencidos else c1.warning)("Tus recursos: " + " y ".join(partes) + ".",
                                               icon=":material/schedule:")
        if c2.button("Ver mis asignados", key="aviso_mis", width="stretch"):
            ir_a("mis")
            st.rerun()
    filas = list(avisos.itertuples())
    for a in filas[:MAX_VISIBLES]:
        _aviso(eng, a, ir_a)
    if len(filas) > MAX_VISIBLES:
        with st.expander(f"Ver {len(filas) - MAX_VISIBLES} aviso(s) más"):
            for a in filas[MAX_VISIBLES:]:
                _aviso(eng, a, ir_a)
        if st.button("Marcar todos como leídos", key="aviso_todos", type="tertiary"):
            _marcar(eng, list(avisos["Id"]))
            st.rerun()
    st.write("")
