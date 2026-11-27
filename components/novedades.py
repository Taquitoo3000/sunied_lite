"""
Ventana de novedades que se muestra una vez por sesión al iniciar sesión.
Para anunciar una nueva actualización basta con editar FECHA y _contenido().
"""
import streamlit as st

FECHA = "Noviembre 2026"


@st.dialog("🆕 Novedades en SUNIED Lite", width="large")
def _ventana():
    st.caption(f"Actualización · {FECHA}")
    st.markdown("""
### 💡 Sugerencia automática de hechos violatorios

Al registrar una **➕ Nueva Queja**, el sistema ahora **sugiere los hechos violatorios**
que podrían aplicar, a partir de lo que se redacte en el **Resumen de los Hechos**.

**¿Cómo funciona?**
1. En la pestaña **📋 Información Básica**, redacte el *Resumen de los Hechos* como de costumbre.
2. Al terminar de escribir (haga clic fuera del cuadro), aparecerá un recuadro con
   **hasta 3 categorías sugeridas** y su nivel de confianza.
3. En la pestaña **🏛️ Autoridad Señalada**, las opciones relacionadas aparecerán
   **al inicio** de la lista *Hecho Denunciado*, marcadas con ⭐.

**Importante**
- Es solo una **sugerencia**: la decisión final sobre el hecho violatorio sigue siendo de la Subprocuraduría.
- Entre más claro y completo sea el resumen, mejores serán las sugerencias.
- Puede seleccionar cualquier otro hecho de la lista aunque no esté marcado.
""")
    if st.button("Entendido", type="primary", width="stretch"):
        st.rerun()


def mostrar_una_vez():
    """Abre la ventana la primera vez que se llama en la sesión."""
    if st.session_state.get("novedades_vistas"):
        return
    st.session_state.novedades_vistas = True
    _ventana()
