"""Módulo de Recursos, compartido por SUNIED v6 (oficina) y SUNIED Lite (remoto).

Los datos viven en MySQL (tablas Recursos, Recursos_Asignaciones, usuarios_avisos y
recursos_personas; ver sunied_v6/database/migracion_recursos_mysql.py).

Esta carpeta es IDÉNTICA en los dos proyectos: si se cambia en uno, copiarla al otro.
Lo que cambia entre apps se pasa con `configurar()` al iniciar:

    import modulo_recursos
    modulo_recursos.configurar(
        motor=get_connection_mysql,            # función que devuelve el engine de SQLAlchemy
        personas=lambda permiso: [...],        # nombres con ese permiso (asignar / proyectista)
        registrar=lambda mensaje: ...,         # bitácora de la app
        usuario=lambda: "Bere",                # persona que está usando el sistema
    )

Permisos: se leen de st.session_state["permisos"] (conjunto; "*" = todos), igual que en v6.
"""
from .config import configurar  # noqa: F401
