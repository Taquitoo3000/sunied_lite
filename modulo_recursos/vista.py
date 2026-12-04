"""Pantallas de Recursos: menú, buscar, registrar, editar, por asignar y mis asignados.

`conn` en este módulo es el engine de MySQL (SQLAlchemy).
"""
import unicodedata
from datetime import date, datetime

import pandas as pd
import streamlit as st

from . import catalogo as cr
from . import config as cfg
from . import dashboard as dashboard_recursos
from . import flujo
from .config import has_perm, registrar, require_perm
from .datos import CAMPO_LLAVE, TABLA, actualizar, ejecutar, insertar, leer, transaccion
ESTATUS_BASE = flujo.ESTATUS            # catálogo fijo: PENDIENTE ... CONCLUIDO

PLAZO_DIAS_ALERTA = 7              # "por vencer" = faltan este número de días o menos
USAR_TERMINO_COMO_PLAZO = True     # False si "Termino" es la fecha de conclusión


def _norm(v) -> str:
    """Mayúsculas, sin acentos y sin espacios repetidos, para comparar nombres."""
    s = unicodedata.normalize("NFKD", _txt(v))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.upper().split())


def _concluido(estatus) -> bool:
    return "CONCLU" in _norm(estatus)


def _pendientes_de(df, objetivo: str):
    """Filas asignadas a `objetivo` (nombre normalizado) y aún no concluidas."""
    if "Proyectando" not in df.columns:
        return df.iloc[0:0]
    mios = df["Proyectando"].map(_norm) == objetivo
    return df[mios & ~df["Estatus"].map(_concluido)]


def _situacion(dias) -> str:
    if pd.isna(dias):
        return "⚪ Sin término"
    if dias < 0:
        return "🔴 Vencido"
    if dias <= PLAZO_DIAS_ALERTA:
        return "🟠 Por vencer"
    return "🟢 En plazo"

# ----------------------------
# DATOS
# ----------------------------
@st.cache_data(ttl=120, show_spinner=False)
def _leer_tabla(_conn, tabla):
    return leer(_conn, f"SELECT * FROM `{tabla}`")


def _limpiar_cache():
    """Tras guardar, que esta vista y el dashboard de recursos vean el cambio de inmediato."""
    _leer_tabla.clear()
    dashboard_recursos.cargar_data.clear()


def cargar_data(conn, tabla=TABLA):
    try:
        return _leer_tabla(conn, tabla)
    except Exception as e:
        st.error("Error al cargar datos. Consulta con Isael")
        print(f"Error al cargar datos: {e}")
        st.stop()


def cargar_opciones(df, columna):
    if columna not in df.columns:
        return []
    return sorted(df[columna].dropna().astype(str).unique().tolist())


def _con_normalizados(df):
    """Columnas para mostrar en tablas: acto y determinación según el catálogo."""
    if df.empty:
        return df.assign(Acto=None, Determinación_=None)
    estatus = df["Estatus"] if "Estatus" in df.columns else [None] * len(df)
    return df.assign(
        Acto=[cr.etiqueta_acto(t, a) for t, a in zip(df["Tipo"], df["ActoControvertido"])],
        Determinación_=[cr.normalizar_determinacion(t, d, e)
                        for t, d, e in zip(df["Tipo"], df["Determinación"], estatus)])


COL_NORMALIZADAS = {
    "Acto": st.column_config.TextColumn("Acto controvertido"),
    "Determinación_": st.column_config.TextColumn("Determinación"),
}


def _campos_catalogo(tipo, acto_guardado, det_guardada, estatus_guardado, k):
    """Selectores de acto, causa (solo revisión) y determinación con el catálogo del tipo.
    Preselecciona lo guardado ya normalizado; si no se puede, queda en blanco y se
    muestra lo que estaba capturado para que se elija a mano.
    Devuelve (texto del acto a guardar, determinación a guardar)."""
    actos = cr.ACTOS.get(tipo, [])
    dets = cr.DETERMINACIONES.get(tipo, [])
    acto_n, causa_n = cr.normalizar_acto(tipo, acto_guardado)
    det_n = cr.normalizar_determinacion(tipo, det_guardada, estatus_guardado)

    acto = st.selectbox("Acto controvertido *", actos, key=k + "acto", placeholder="Seleccione...",
                        index=actos.index(acto_n) if acto_n in actos else None)
    causa = None
    if tipo == "Revisión":
        causas = cr.CAUSAS + [cr.SIN_ESPECIFICAR]
        causa = st.selectbox("Causa del acuerdo impugnado", causas, key=k + "causa",
                             placeholder="Seleccione...",
                             index=causas.index(causa_n) if causa_n in causas else None)
    det = st.selectbox("Determinación", dets, key=k + "det", placeholder="Pendiente (aún no se resuelve)",
                       index=dets.index(det_n) if det_n in dets else None)

    previos = []
    if _txt(acto_guardado).strip() and acto_n == cr.POR_DEFINIR:
        previos.append(f"acto «{_txt(acto_guardado).strip()}»")
    if _txt(det_guardada).strip() and det_n == cr.POR_DEFINIR:
        previos.append(f"determinación «{_txt(det_guardada).strip()}»")
    if previos:
        st.caption("Capturado antes, sin equivalente en el catálogo: " + "; ".join(previos)
                   + ". Elige el valor que corresponda.")

    # Lo que no se tocó se guarda tal cual estaba: no se reescriben capturas viejas
    # solo por abrir y guardar el expediente.
    acto_txt = cr.componer_acto(acto, causa)
    if acto_n != cr.POR_DEFINIR and (acto, causa) == (acto_n, causa_n if tipo == "Revisión" else None):
        acto_txt = _txt(acto_guardado).strip() or acto_txt
    if det_n in dets and det == det_n:
        det = _txt(det_guardada).strip() or det
    return acto_txt, det


def _nota_captura_anterior(fila, acto_nuevo, det_nueva, observaciones):
    """Si al guardar se reemplaza un texto capturado a mano por el del catálogo, se deja
    el texto anterior en Observaciones para no perder información (p. ej. fechas)."""
    partes = []
    for etiqueta, anterior, nuevo in (("Acto", fila.get("ActoControvertido"), acto_nuevo),
                                      ("Determinación", fila.get("Determinación"), det_nueva)):
        anterior = " ".join(_txt(anterior).split())
        if anterior and cr.limpio(anterior) != cr.limpio(nuevo):
            partes.append(f"{etiqueta}: {anterior}")
    if not partes:
        return observaciones
    nota = "[Captura anterior] " + "; ".join(partes)
    if nota in (observaciones or ""):
        return observaciones
    return f"{observaciones}\n{nota}" if observaciones else nota


def _txt(v) -> str:
    return "" if v is None or pd.isna(v) else str(v)


def parse_fecha(valor):
    if valor is None:
        return None
    try:
        if pd.isna(valor):      # pd.NaT se comporta como datetime: descartarlo primero
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(valor, str) and valor.strip() == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        conv = pd.to_datetime(valor)
        return None if pd.isna(conv) else conv.date()
    except Exception:
        return None


def indice_seguro(lista, valor):
    valor = "" if valor is None else str(valor)
    return lista.index(valor) if valor in lista else 0


def _opts(lista, actual, vacio=True):
    """Opciones + el valor guardado si no está en la lista. Con opción vacía para no
    rellenar en silencio un campo que está en blanco."""
    actual = _txt(actual)
    extra = [actual] if actual and actual not in lista else []
    return ([""] if vacio else []) + list(lista) + extra


# ----------------------------
# NAVEGACIÓN INTERNA
# ----------------------------
def _ir(vista, origen=None, edit_id=None):
    s = st.session_state
    s.rc_vista, s.rc_origen, s.rc_edit_id = vista, origen, edit_id
    st.rerun()


def _volver():
    _ir(st.session_state.get("rc_origen"))      # None = menú, "buscar" = resultados


def _tarjeta(col, key, icono, titulo, desc):
    with col:
        with st.container(border=True, height="stretch", vertical_alignment="distribute"):
            st.markdown(f"### {icono}")
            st.markdown(f"**{titulo}**")
            st.caption(desc)
            return st.button("Elegir", type="primary", key=key, width="stretch")


def _encabezado(titulo):
    c1, c2 = st.columns([5, 1], vertical_alignment="center")
    c1.markdown(f"### {titulo}")
    origen = st.session_state.get("rc_origen")
    etiqueta = {"buscar": "↩️ Resultados", "mis": "↩️ Mis asignados",
                "asignar": "↩️ Por asignar"}.get(origen, "↩️ Menú")
    if c2.button(etiqueta, width="stretch", key="rc_volver"):
        _volver()
    st.markdown("---")


# ----------------------------
# MENÚ
# ----------------------------
def _menu(conn):
    st.header("Recursos", icon=":material/description:")
    st.caption("Registra y consulta los recursos de revisión.")
    if cfg.avisos_en_menu():        # en Lite no hay Inicio: los avisos van aquí
        from . import avisos
        avisos.render(conn, lambda vista, id_recurso=None: st.session_state.update(
            rc_ir=(vista, id_recurso)))
        if "rc_ir" in st.session_state:
            al_entrar(False)
    st.markdown("##### ¿Qué quieres hacer?")
    tarjetas = []
    if has_perm(flujo.PERMISO_ASIGNAR) and flujo.disponible(conn):
        n = flujo.contar_sin_asignar(conn)
        tarjetas.append(("asignar", ":material/assignment_ind:", "Por asignar",
                         f"{n} recurso(s) sin proyectista." if n else "Todos tienen proyectista."))
    if has_perm("recursos.asignados"):
        n = len(_pendientes_de(cargar_data(conn), _norm(cfg.usuario())))
        tarjetas.append(("mis", ":material/flag:", "Mis asignados",
                         f"Tienes {n} expediente(s) pendiente(s)." if n else "No tienes pendientes."))
    tarjetas.append(("buscar", ":material/search:", "Buscar recurso",
                     "Consulta, edita o elimina expedientes registrados."))
    if has_perm("recursos.crear"):
        tarjetas.append(("nuevo", ":material/add:", "Registrar nuevo",
                         "Captura un nuevo expediente de recurso."))

    cols = st.columns(len(tarjetas))
    for col, (clave, icono, titulo, desc) in zip(cols, tarjetas):
        if _tarjeta(col, f"rc_menu_{clave}", icono, titulo, desc):
            _ir(clave)


# ----------------------------
# BUSCAR
# ----------------------------
def _vista_buscar(conn):
    s = st.session_state
    _encabezado("🔍 Buscar recurso")

    df = cargar_data(conn)
    tipos = ["Todos"] + cr.TIPOS
    crit = s.rc_busq

    # Sin formulario: la tabla muestra todos y se va filtrando al escribir o elegir.
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    texto = c1.text_input("Buscar", value=crit["exp"], key="rc_busq_texto",
                          placeholder="Expediente, Exp. CNDH, ACMTE o quejoso (ej. 0123/2025)")
    tipo = c2.selectbox("Tipo de recurso", tipos, key="rc_busq_tipo",
                        index=tipos.index(crit["tipo"]) if crit["tipo"] in tipos else 0,
                        format_func=lambda t: cr.NOMBRE_TIPO.get(t, "Todos los tipos"))
    s.rc_busq = crit = {"exp": texto.strip(), "tipo": tipo}   # se conserva al volver de editar

    filtrado = df
    if crit["tipo"] != "Todos":
        filtrado = filtrado[filtrado["Tipo"].map(cr.tipo_canonico) == crit["tipo"]]
    if crit["exp"]:
        buscado = _norm(crit["exp"])
        campos = [c for c in ("Expediente", "ExpCNDH", "ACMTE", "Quejoso") if c in filtrado.columns]
        coincide = filtrado[campos].apply(
            lambda col: col.map(lambda v: buscado in _norm(v))).any(axis=1)
        filtrado = filtrado[coincide]
    if "Recibido" in filtrado.columns:          # lo más reciente primero
        filtrado = filtrado.assign(Recibido=pd.to_datetime(filtrado["Recibido"], errors="coerce")) \
                           .sort_values(["Recibido", CAMPO_LLAVE], ascending=False, na_position="last")
    filtrado = filtrado.reset_index(drop=True)

    if filtrado.empty:
        st.warning("No se encontraron expedientes con esos criterios.")
        return

    total = len(df) if crit["tipo"] == "Todos" else int((df["Tipo"].map(cr.tipo_canonico) == crit["tipo"]).sum())
    st.caption(f"📊 Mostrando {len(filtrado)} de {total} expediente(s)"
               + ("" if crit["exp"] else ". Escribe arriba para buscar uno en particular."))
    filtrado = _con_normalizados(filtrado)
    cols = [c for c in [CAMPO_LLAVE, "Tipo", "Expediente", "Quejoso", "Acto", "Determinación_", "Estatus",
                        "Proyectando", "Recibido"] if c in filtrado.columns]
    # La clave cambia con los filtros para que una fila seleccionada no apunte a otra al filtrar
    evento = st.dataframe(filtrado[cols], hide_index=True, width="stretch",
                          column_config={**COL_NORMALIZADAS,
                                         "Recibido": st.column_config.DateColumn("Recibido", format="DD/MM/YYYY")},
                          on_select="rerun", selection_mode="single-row",
                          key=f"rc_tabla_{crit['tipo']}_{crit['exp']}")

    filas = evento.selection.rows
    if not filas:
        st.caption("Selecciona una fila para ver las acciones disponibles.")
        return

    fila = filtrado.iloc[filas[0]]
    st.markdown(f"**Seleccionado:** {_txt(fila.get('Expediente'))} — "
                f"{_txt(fila.get('Quejoso')) or 's/n'} ({_txt(fila.get('Tipo'))})")
    if has_perm("recursos.editar"):
        id_valor = fila[CAMPO_LLAVE]
        id_valor = id_valor.item() if hasattr(id_valor, "item") else id_valor
        if st.button("✏️ Editar este expediente", type="primary", key="rc_ir_editar"):
            _ir("editar", origen="buscar", edit_id=id_valor)


# ----------------------------
# NUEVO
# ----------------------------
def _vista_nuevo(conn):
    require_perm("recursos.crear")
    _encabezado("➕ Registrar nuevo expediente")

    df = cargar_data(conn)
    tipos = cr.TIPOS

    # Con el flujo activo, quien captura (Marco) no asigna: el recurso queda PENDIENTE y sin
    # proyectista, y Bere lo asigna en «Por asignar». Quien puede asignar sí ve el campo.
    con_flujo = flujo.disponible(conn)
    puede_asignar = has_perm(flujo.PERMISO_ASIGNAR) or not con_flujo
    if con_flujo and not puede_asignar:
        st.caption("El recurso queda **PENDIENTE** y sin proyectista; quien asigna recibirá el aviso.")

    # Fuera del formulario, para que las opciones cambien al elegir el tipo
    tipo = st.selectbox("Tipo de recurso *", tipos, key="rc_alta_tipo", format_func=cr.NOMBRE_TIPO.get)
    sub = df[df["Tipo"] == tipo]
    estatus_op = ESTATUS_BASE
    proyectando_op = flujo.proyectistas() if con_flujo else cargar_opciones(sub, "Proyectando")

    # Sin clear_on_submit: si falta un dato o falla el guardado, lo capturado se conserva.
    # Tras guardar bien, cambiar el sufijo de las claves deja el formulario en blanco.
    k = f"rc_alta_{st.session_state.get('rc_alta_n', 0)}_"
    with st.form("rc_form_alta"):
        c1, c2, c3 = st.columns(3)
        with c1:
            expediente = st.text_input("Expediente *", key=k + "exp")
            acmte = st.text_input("ACMTE", key=k + "acmte")
            exp_cndh = st.text_input("Exp. CNDH", key=k + "cndh")
            quejoso = st.text_input("Quejoso", key=k + "quejoso")
        with c2:
            acto, determinacion = _campos_catalogo(tipo, None, None, None, f"{k}{tipo}_")
            proyectando, estatus = None, flujo.ESTATUS_INICIAL
            if puede_asignar:
                proyectando = st.selectbox("Proyectando", proyectando_op, index=None,
                                           placeholder="Sin asignar", key=k + "proy")
                estatus = st.selectbox("Estatus", estatus_op, key=k + "estatus")
        with c3:
            recibido = st.date_input("Recibido *", value=date.today(), key=k + "rec")
            termino = st.date_input("Término", value=None, key=k + "ter")
            notificado = st.date_input("Notificado", value=None, key=k + "not")
        observaciones = st.text_area("Observaciones", key=k + "obs")
        enviado = st.form_submit_button("💾 Guardar nuevo registro", type="primary")

    if not enviado:
        return
    if not expediente.strip() or recibido is None or not acto:
        st.error("⚠️ 'Expediente', 'Acto controvertido' y 'Recibido' son obligatorios.")
        return
    if termino is None:
        st.warning("Sin fecha de término no habrá alertas de vencimiento para este recurso.")

    usuario = cfg.usuario()
    datos = {
        "Tipo": tipo, "Expediente": expediente.strip(),
        "ACMTE": acmte or None, "ExpCNDH": exp_cndh or None, "Quejoso": quejoso or None,
        "ActoControvertido": acto, "Recibido": recibido, "Termino": termino,
        "Estatus": estatus, "Determinación": determinacion,
        "Notificado": notificado, "Observaciones": observaciones or None,
    }
    if con_flujo:
        datos |= {"CapturadoPor": usuario, "FechaCaptura": datetime.now()}
    elif proyectando:
        datos["Proyectando"] = proyectando
    datos = {k: v for k, v in datos.items() if v not in (None, "", "None")}

    def escribir(cur):
        nuevo_id = insertar(cur, TABLA, datos)
        if con_flujo and proyectando:       # quien asigna lo capturó ya con proyectista
            flujo.asignar(cur, nuevo_id, proyectando, usuario)

    try:
        transaccion(conn, escribir)
    except Exception as e:
        st.error(f"❌ Error al guardar el registro: {e}")
        return
    registrar(f"Recurso registrado: {expediente}")
    _limpiar_cache()
    st.session_state.rc_alta_n = st.session_state.get("rc_alta_n", 0) + 1
    st.session_state.rc_ok = f"✅ Expediente '{expediente.strip()}' registrado correctamente."
    st.rerun()


# ----------------------------
# EDITAR
# ----------------------------
def _vista_editar(conn):
    require_perm("recursos.editar")
    s = st.session_state
    id_valor = s.rc_edit_id

    # Se lee el registro fresco de la BD (no del caché) para no pisar cambios de otro usuario
    try:
        fila_df = leer(conn, f"SELECT * FROM `{TABLA}` WHERE `{CAMPO_LLAVE}` = :i", i=id_valor)
    except Exception as e:
        _encabezado("✏️ Editar expediente")
        st.error(f"No se pudo leer el registro: {e}")
        return
    if fila_df.empty:
        _encabezado("✏️ Editar expediente")
        st.error("Ese registro ya no existe (puede que haya sido eliminado).")
        return

    fila = fila_df.iloc[0]
    _encabezado(f"✏️ Editando expediente: {_txt(fila.get('Expediente'))}")

    # Flujo: quien asigna cambia el proyectista; un proyectista solo edita lo suyo.
    con_flujo = flujo.disponible(conn)
    yo = cfg.usuario()
    puede_asignar = has_perm(flujo.PERMISO_ASIGNAR) or not con_flujo
    asignado_a = _txt(fila.get("Proyectando")).strip()
    ajeno = (con_flujo and has_perm(flujo.PERMISO_PROYECTISTA) and not has_perm(flujo.PERMISO_ASIGNAR)
             and _norm(asignado_a) != _norm(yo))
    if con_flujo:
        try:          # abrir el recurso cuenta como leer sus avisos
            transaccion(conn, lambda cur: flujo.marcar_leidos_de_recurso(cur, yo, id_valor))
        except Exception:
            pass
    if ajeno:
        st.info(f"Este recurso lo atiende **{asignado_a or 'nadie (sin asignar)'}**; solo puedes consultarlo.")
    if con_flujo and _txt(fila.get("AsignadoPor")) and pd.notna(fila.get("FechaAsignacion")):
        st.caption(f"Asignado por {_txt(fila.get('AsignadoPor'))} el "
                   f"{pd.Timestamp(fila.get('FechaAsignacion')).strftime('%d/%m/%Y')}.")

    df = cargar_data(conn)
    estatus_op = _opts(ESTATUS_BASE, fila.get("Estatus"), vacio=not _txt(fila.get("Estatus")))
    proyectando_op = _opts(flujo.proyectistas() if con_flujo else cargar_opciones(df, "Proyectando"),
                           fila.get("Proyectando"))

    k = f"rc_e_{id_valor}_"
    # Fuera del formulario: el acto y la determinación dependen del tipo
    tipo_guardado = cr.tipo_canonico(fila.get("Tipo"))
    tipo = st.selectbox("Tipo de recurso *", cr.TIPOS, key=k + "tipo", format_func=cr.NOMBRE_TIPO.get,
                        index=cr.TIPOS.index(tipo_guardado) if tipo_guardado else None,
                        placeholder="Seleccione...", disabled=ajeno)
    if tipo is None:
        st.warning(f"El tipo guardado («{_txt(fila.get('Tipo'))}») no es del catálogo; elige uno.")
        return
    with st.form(f"rc_form_editar_{id_valor}"):
        c1, c2, c3 = st.columns(3)
        with c1:
            expediente = st.text_input("Expediente *", value=_txt(fila.get("Expediente")), key=k + "exp")
            acmte = st.text_input("ACMTE", value=_txt(fila.get("ACMTE")), key=k + "acmte")
            exp_cndh = st.text_input("Exp. CNDH", value=_txt(fila.get("ExpCNDH")), key=k + "cndh")
            quejoso = st.text_input("Quejoso", value=_txt(fila.get("Quejoso")), key=k + "quejoso")
        with c2:
            acto, determinacion = _campos_catalogo(tipo, fila.get("ActoControvertido"), fila.get("Determinación"),
                                                   fila.get("Estatus"), f"{k}{tipo}_")
            proyectando = st.selectbox("Proyectando", proyectando_op,
                                       index=indice_seguro(proyectando_op, fila.get("Proyectando")), key=k + "proy",
                                       disabled=not puede_asignar,
                                       help=None if puede_asignar else "Solo quien asigna puede cambiarlo.")
            estatus = st.selectbox("Estatus", estatus_op,
                                   index=indice_seguro(estatus_op, fila.get("Estatus")), key=k + "estatus")
        with c3:
            recibido = st.date_input("Recibido", value=parse_fecha(fila.get("Recibido")), key=k + "rec")
            termino = st.date_input("Término", value=parse_fecha(fila.get("Termino")), key=k + "ter")
            notificado = st.date_input("Notificado", value=parse_fecha(fila.get("Notificado")), key=k + "not")
        observaciones = st.text_area("Observaciones", value=_txt(fila.get("Observaciones")), key=k + "obs")

        g1, g2, _ = st.columns([1, 1, 2])
        guardar = g1.form_submit_button("💾 Guardar cambios", type="primary", disabled=ajeno)
        cancelar = g2.form_submit_button("❌ Cancelar")

    if cancelar:
        _volver()

    if guardar:
        if not expediente.strip() or not tipo or not acto:
            st.error("⚠️ 'Tipo', 'Expediente' y 'Acto controvertido' son obligatorios.")
        else:
            observaciones = _nota_captura_anterior(fila, acto, determinacion, observaciones)
            datos = {
                "Tipo": tipo, "Expediente": expediente.strip(),
                "ACMTE": acmte or None, "ExpCNDH": exp_cndh or None, "Quejoso": quejoso or None,
                "ActoControvertido": acto or None, "Recibido": recibido, "Termino": termino,
                "Estatus": estatus or None,
                "Determinación": determinacion or None, "Notificado": notificado,
                "Observaciones": observaciones or None,
            }
            cambia_proy = puede_asignar and _norm(proyectando) != _norm(asignado_a)
            if not con_flujo:
                datos["Proyectando"] = proyectando or None
            elif cambia_proy and not proyectando:      # le quitaron el proyectista: vuelve a «Por asignar»
                datos |= {"Proyectando": None, "AsignadoPor": None, "FechaAsignacion": None}
            if con_flujo and flujo.concluido(estatus) != flujo.concluido(fila.get("Estatus")):
                # para medir cuánto tardó: se fija al concluir y se borra si se reabre
                datos["FechaConcluido"] = datetime.now() if flujo.concluido(estatus) else None

            def escribir(cur):
                actualizar(cur, TABLA, CAMPO_LLAVE, id_valor, datos)
                if con_flujo and cambia_proy and proyectando:
                    flujo.asignar(cur, id_valor, proyectando, yo)
                if con_flujo:
                    flujo.al_cambiar_estatus(cur, id_valor, expediente.strip(),
                                             _txt(fila.get("Estatus")), estatus, yo)

            try:
                transaccion(conn, escribir)
            except Exception as e:
                st.error(f"❌ Error al actualizar el registro: {e}")
            else:
                registrar(f"Recurso actualizado: {expediente}")
                _limpiar_cache()
                s.rc_ok = f"✅ Expediente '{expediente.strip()}' actualizado correctamente."
                _volver()

    # Eliminar: aparte del formulario, con su propio permiso y confirmación
    if has_perm("recursos.eliminar"):
        with st.expander("🗑️ Eliminar este expediente"):
            st.warning("Esta acción no se puede deshacer.")
            ok = st.checkbox("Confirmo que quiero eliminarlo", key=k + "conf")
            if st.button("Eliminar definitivamente", key=k + "del", disabled=not ok):
                def borrar(cur):
                    if con_flujo:
                        flujo.borrar_rastro(cur, id_valor)
                    ejecutar(cur, f"DELETE FROM `{TABLA}` WHERE `{CAMPO_LLAVE}` = :i", i=id_valor)

                try:
                    transaccion(conn, borrar)
                except Exception as e:
                    st.error(f"❌ Error al eliminar: {e}")
                else:
                    registrar(f"Recurso eliminado: {_txt(fila.get('Expediente'))}")
                    _limpiar_cache()
                    s.rc_ok = "🗑️ Expediente eliminado."
                    _volver()

#----------------------------
#       Por asignar (Bere)
#----------------------------
def _vista_asignar(conn):
    require_perm(flujo.PERMISO_ASIGNAR)
    s = st.session_state
    _encabezado("🧑‍💼 Recursos por asignar")
    if msg := s.pop("rc_asig_ok", None):
        st.success(msg)

    pendientes = flujo.sin_asignar(conn)
    nombres = flujo.proyectistas()
    if not nombres:
        st.error("No hay proyectistas: dale el permiso «recursos.proyectista» a quien corresponda en Permisos.")
        return

    st.markdown("##### Carga actual")
    st.dataframe(flujo.carga(conn, nombres), hide_index=True, width="stretch")

    if pendientes.empty:
        st.success("🎉 Todos los recursos tienen proyectista.")
        return

    st.markdown(f"##### {len(pendientes)} recurso(s) sin proyectista")
    st.caption("Elige el proyectista en cada fila y presiona **ENVIAR**. Cada quien recibe su aviso en Inicio. "
               "Las filas que dejes en blanco se quedan aquí.")
    tabla = pendientes.assign(Proyectista=None)
    tabla["ActoControvertido"] = [cr.etiqueta_acto(t, a) for t, a in zip(tabla["Tipo"], tabla["ActoControvertido"])]
    for c in ("Recibido", "Termino", "FechaCaptura"):
        tabla[c] = pd.to_datetime(tabla[c], errors="coerce")
    editada = st.data_editor(
        tabla, key=f"rc_asig_{s.get('rc_asig_n', 0)}", hide_index=True, width="stretch",
        column_order=["Proyectista", "Tipo", "Expediente", "Quejoso", "ActoControvertido", "Recibido",
                      "Termino", "CapturadoPor"],
        disabled=[c for c in tabla.columns if c != "Proyectista"],
        column_config={
            "Proyectista": st.column_config.SelectboxColumn("Proyectista", options=nombres, width="small"),
            "ActoControvertido": st.column_config.TextColumn("Acto controvertido"),
            "Recibido": st.column_config.DateColumn("Recibido", format="DD/MM/YYYY"),
            "Termino": st.column_config.DateColumn("Término", format="DD/MM/YYYY"),
            "CapturadoPor": st.column_config.TextColumn("Capturó"),
        })

    elegidas = {int(r.id): r.Proyectista for r in editada.itertuples() if isinstance(r.Proyectista, str)
                and r.Proyectista}
    if elegidas:
        por_persona = pd.Series(list(elegidas.values())).value_counts()
        st.caption("Se enviarán: " + ", ".join(f"{n} a {p}" for p, n in por_persona.items()) + ".")
    if st.button(f"📨 ENVIAR ({len(elegidas)})", type="primary", disabled=not elegidas, key="rc_asig_enviar"):
        try:
            hechas = transaccion(conn, lambda cur: flujo.enviar(cur, elegidas, cfg.usuario()))
        except Exception as e:
            st.error(f"❌ No se envió nada: {str(e)[:300]}")
            return
        registrar("Recursos asignados: " + ", ".join(f"{h['expediente']}→{h['proyectista']}" for h in hechas)[:900])
        _limpiar_cache()
        s.rc_asig_n = s.get("rc_asig_n", 0) + 1
        s.rc_asig_ok = f"✅ Enviado: {len(hechas)} recurso(s) asignado(s); cada proyectista ya tiene su aviso."
        st.rerun()


#----------------------------
#       Vista de asignados
#----------------------------
def _vista_mis(conn):
    require_perm("recursos.asignados")
    s = st.session_state

    c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="center")
    c1.markdown("### 📌 Mis asignados")
    if c2.button("🔄 Actualizar", width="stretch", key="rc_mis_refrescar"):
        _limpiar_cache()
        st.rerun()
    if c3.button("↩️ Menú", width="stretch", key="rc_mis_menu"):
        _ir(None)
    st.markdown("---")

    df = cargar_data(conn)
    if "Proyectando" not in df.columns:
        st.error("La tabla no tiene la columna 'Proyectando'.")
        return

    # ¿De quién son los asignados? Por defecto, del usuario; quien tenga
    # recursos.ver_todos (o '*') puede elegir a otra persona.
    yo = _norm(cfg.usuario())
    if has_perm("recursos.ver_todos"):
        etiquetas = {}
        for p in df["Proyectando"].dropna().astype(str):
            if p.strip():
                etiquetas.setdefault(_norm(p), p.strip())
        claves = sorted(etiquetas, key=lambda k: etiquetas[k])
        objetivo = st.selectbox("Persona", claves, format_func=etiquetas.get,
                                index=claves.index(yo) if yo in claves else None,
                                placeholder="Elige una persona...", key="rc_mis_persona")
        if objetivo is None:
            st.info("Elige una persona para ver sus expedientes asignados.")
            return
        nombre = etiquetas[objetivo]
    else:
        objetivo, nombre = yo, _txt(cfg.usuario())

    total_asignados = (df["Proyectando"].map(_norm) == objetivo).sum()
    mios = _pendientes_de(df, objetivo).copy()

    if total_asignados == 0:
        st.info(f"No hay expedientes con *Proyectando* = **{nombre}**. "
                "Si esperabas ver algunos, el nombre en el sistema debe coincidir con "
                "el de la columna Proyectando.")
        return
    if mios.empty:
        st.success(f"🎉 {nombre} no tiene expedientes pendientes "
                   f"({total_asignados} asignado(s) en total, todos concluidos).")
        return

    for c in ("Recibido", "Termino"):
        if c in mios.columns:
            mios[c] = pd.to_datetime(mios[c], errors="coerce")
    if flujo.disponible(conn):          # 🆕 = asignado y aún sin abrir (aviso sin leer)
        nuevos = flujo.recursos_con_aviso(conn, nombre)
        mios["Nuevo"] = mios[CAMPO_LLAVE].map(lambda i: "🆕" if int(i) in nuevos else "")
        if nuevos & set(mios[CAMPO_LLAVE].astype(int)):
            st.info(f"Tienes {len(nuevos & set(mios[CAMPO_LLAVE].astype(int)))} recurso(s) nuevo(s) "
                    "marcado(s) con 🆕. Al abrirlos se quitan de tus avisos.")

    con_plazo = USAR_TERMINO_COMO_PLAZO and "Termino" in mios.columns
    if con_plazo:
        hoy = pd.Timestamp.today().normalize()
        mios["Días"] = (mios["Termino"].dt.normalize() - hoy).dt.days
        mios["Situación"] = mios["Días"].map(_situacion)
        mios = mios.sort_values("Días", na_position="last")

    # ----- Indicadores -----
    if con_plazo:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Pendientes", len(mios))
        m2.metric("🔴 Vencidos", int((mios["Días"] < 0).sum()))
        m3.metric(f"🟠 Vencen en {PLAZO_DIAS_ALERTA} días",
                  int(mios["Días"].between(0, PLAZO_DIAS_ALERTA).sum()))
        m4.metric("Concluidos", int(total_asignados - len(mios)))
    else:
        m1, m2 = st.columns(2)
        m1.metric("Pendientes", len(mios))
        m2.metric("Concluidos", int(total_asignados - len(mios)))

    # ----- Filtros -----
    f1, f2 = st.columns([2, 1])
    if con_plazo:
        with f1:
            filtro = st.segmented_control(
                "Situación", ["Todos", "🔴 Vencido", "🟠 Por vencer", "🟢 En plazo", "⚪ Sin término"],
                default="Todos", key="rc_mis_filtro") or "Todos"
        if filtro != "Todos":
            mios = mios[mios["Situación"] == filtro]
    with f2:
        tipos = ["Todos"] + sorted(mios["Tipo"].dropna().astype(str).unique().tolist())
        tipo = st.selectbox("Tipo de recurso", tipos, key="rc_mis_tipo")
    if tipo != "Todos":
        mios = mios[mios["Tipo"] == tipo]

    mios = mios.reset_index(drop=True)      # para que la selección apunte a la fila correcta
    if mios.empty:
        st.info("No hay expedientes con ese filtro.")
        return

    mios = _con_normalizados(mios)
    columnas = [c for c in ["Nuevo", CAMPO_LLAVE, "Tipo", "Expediente", "Quejoso", "Acto", "Estatus",
                            "Recibido", "Termino", "Días", "Situación"] if c in mios.columns]
    evento = st.dataframe(
        mios[columnas], hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-row", key="rc_tabla_mis",
        column_config={
            **COL_NORMALIZADAS,
            "Recibido": st.column_config.DateColumn("Recibido", format="DD/MM/YYYY"),
            "Termino": st.column_config.DateColumn("Término", format="DD/MM/YYYY"),
            "Días": st.column_config.NumberColumn("Días restantes", format="%d"),
        })

    filas = evento.selection.rows
    if not filas:
        st.caption("Selecciona una fila para ver las acciones disponibles.")
        return
    fila = mios.iloc[filas[0]]
    st.markdown(f"**Seleccionado:** {_txt(fila.get('Expediente'))} — "
                f"{_txt(fila.get('Quejoso')) or 's/n'} ({_txt(fila.get('Tipo'))})")
    if has_perm("recursos.editar"):
        id_valor = fila[CAMPO_LLAVE]
        id_valor = id_valor.item() if hasattr(id_valor, "item") else id_valor
        if st.button("✏️ Editar este expediente", type="primary", key="rc_mis_editar"):
            _ir("editar", origen="mis", edit_id=id_valor)
    else:
        st.caption("Tu usuario no tiene permiso para editar expedientes.")

# ----------------------------
# PUNTO DE ENTRADA
# ----------------------------
def al_entrar(recien_llegado: bool):
    """Llamar desde la página de Recursos de cada app, antes de render().
    Al llegar por el menú empieza en el menú; si viene de un aviso, abre esa vista/recurso."""
    s = st.session_state
    if recien_llegado:
        s.rc_vista = None
        s.rc_origen = None
        s.rc_edit_id = None
        s.rc_busq = {"exp": "", "tipo": "Todos"}
    if destino := s.pop("rc_ir", None):
        vista, id_recurso = destino
        s.rc_vista = vista
        s.rc_edit_id = id_recurso
        s.rc_origen = "mis" if vista == "editar" else None


def render(conn=None):
    """Página de Recursos. `conn`: engine de MySQL (si no se da, el de configurar())."""
    require_perm("recursos.ver")
    conn = conn if conn is not None else cfg.motor()
    s = st.session_state
    s.setdefault("rc_vista", None)
    s.setdefault("rc_origen", None)
    s.setdefault("rc_edit_id", None)
    s.setdefault("rc_busq", {"exp": "", "tipo": "Todos"})

    # Defensa: si el permiso cambió, no dejar entrar a algo no permitido
    if s.rc_vista == "nuevo" and not has_perm("recursos.crear"):
        s.rc_vista = None
    if s.rc_vista == "editar" and (not has_perm("recursos.editar") or s.rc_edit_id is None):
        s.rc_vista = "buscar"
    if s.rc_vista == "mis" and not has_perm("recursos.asignados"):
        s.rc_vista = None
    if s.rc_vista == "asignar" and not (has_perm(flujo.PERMISO_ASIGNAR) and flujo.disponible(conn)):
        s.rc_vista = None

    if msg := s.pop("rc_ok", None):
        st.success(msg)

    vista = s.rc_vista
    if vista is None:
        _menu(conn)
    elif vista == "mis":
        _vista_mis(conn)
    elif vista == "asignar":
        _vista_asignar(conn)
    elif vista == "buscar":
        _vista_buscar(conn)
    elif vista == "nuevo":
        _vista_nuevo(conn)
    elif vista == "editar":
        _vista_editar(conn)