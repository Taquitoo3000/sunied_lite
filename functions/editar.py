import re
import streamlit as st
from datetime import datetime

# Formato de expediente: 4 dígitos / año (4 dígitos), con zona opcional A-E. Ej: 0123/2026 o 0123/2026-A
PATRON_EXPEDIENTE = re.compile(r'^\d{4}/\d{4}(-[A-E])?$')
from database import cargar_catalogos, cargar_datos_queja, cargar_autoridades, log_event
from components import sugeridor
from sqlalchemy import text

def render(engine, catalogos, modo_edicion, expediente_editar=""):
    # Determinar título según modo
    if modo_edicion and expediente_editar:
        st.header(f"✏️ Editar Queja: {expediente_editar}")
        expediente_default = expediente_editar
        expediente_disabled = True  # No permitir cambiar número de expediente en edición
    else:
        st.header("➕ Registrar Nueva Queja")
        expediente_default = st.session_state.get('expediente_editar', '')
        expediente_disabled = bool(expediente_default)
    
    st.markdown("---")
    
    # Cargar datos existentes si estamos en modo edición
    catalogo_autoridades=cargar_autoridades(engine)
    datos_existente = None
    if modo_edicion and expediente_editar:
        datos_existente = cargar_datos_queja(engine, expediente_editar)
        if not datos_existente:
            st.error(f"No se encontró la queja con expediente {expediente_editar}")
            return
    
    # Formulario en pestañas para mejor organización
    tab1, tab2, tab3 = st.tabs(["📋 Información Básica", "🏛️ Autoridad Señalada", "👥 Personas Involucradas"])
    
    with tab1:  # Información Básica
        col1, col2 = st.columns(2)
        
        with col1:
            expediente = st.text_input(
                "Número de Expediente *",
                value=expediente_default,
                placeholder="Ej: 0123/2026 o 0123/2026-A",
                help="Formato: 4 dígitos / año, con zona opcional (A-E). Ej: 0123/2026 o 0123/2026-A",
                disabled=expediente_disabled,
                max_chars=11
            )
            expediente = expediente.strip().upper()
            # Validar formato solo cuando el usuario lo captura (no al editar expedientes existentes)
            expediente_formato_invalido = (
                not expediente_disabled
                and bool(expediente)
                and not PATRON_EXPEDIENTE.match(expediente)
            )
            if expediente_formato_invalido:
                st.error("Formato inválido. Use ####/#### con zona opcional A-E. Ej: 0123/2026 o 0123/2026-A")

            fecha_inicio_default = None
            if datos_existente:
                fecha_inicio_default = datos_existente['datos_basicos'][1]
            else:
                fecha_inicio_default = datetime.now().date()
            fecha_inicio = st.date_input(
                "Fecha de Inicio *",
                value=fecha_inicio_default,
                format="DD/MM/YYYY"
            )
            
            lugar_procedencia_default = None
            if datos_existente:
                lugar_procedencia_default = datos_existente['datos_basicos'][2]
            lugar_procedencia = st.selectbox(
                "Lugar de Procedencia *",
                placeholder="Lugar de procedencia de la queja",
                options=catalogos['procedencia'],
                index=catalogos['procedencia'].index(lugar_procedencia_default) if lugar_procedencia_default in catalogos['procedencia'] else None
            )
            
            ciudad_hechos_default = None
            if datos_existente:
                ciudad_hechos_default = datos_existente['datos_basicos'][10]
            ciudad_hechos = st.selectbox(
                "Ciudad de los Hechos *",
                placeholder="Ciudad donde ocurrieron los hechos",
                options=catalogos['ciudadhechos'],
                index=catalogos['ciudadhechos'].index(ciudad_hechos_default) if ciudad_hechos_default in catalogos['ciudadhechos'] else None,
            )
            
            personas_default = None
            if datos_existente:
                personas_default = datos_existente['datos_basicos'][4]
            personas = st.selectbox(
                "Individual o Colectivo *",
                placeholder="Número de personas quejosas",
                options=["Individual", "Colectivo"],
                index=0 if personas_default == "Individual" else (1 if personas_default == "Colectivo" else None)
            )
            
            subprocu_default = None
            if datos_existente:
                subprocu_default = datos_existente['datos_basicos'][5]
            subprocu = st.selectbox(
                "Subprocuraduría *",
                options=catalogos['sub'],
                index=catalogos['sub'].index(subprocu_default) if subprocu_default in catalogos['sub'] else None
            )
        
        with col2:
            recepcion_default = None
            if datos_existente:
                recepcion_default = datos_existente['datos_basicos'][3]
            recepcion = st.selectbox(
                "Recepción *",
                placeholder="Tipo de recepción",
                options=catalogos['recepcion'],
                index=catalogos['recepcion'].index(recepcion_default) if recepcion_default in catalogos['recepcion'] else None
            )
            
            organismo_default = None
            if datos_existente:
                organismo_default = datos_existente['datos_basicos'][9]
            organismo_emisor = st.selectbox(
                "Organismo Emisor",
                placeholder="Organismo que emite la queja",
                options=[""] + catalogos['organismoemisor'],
                index=([""] + catalogos['organismoemisor']).index(organismo_default) if organismo_default in catalogos['organismoemisor'] else None
            )
            
            resumen_default = datos_existente['motivo'] if datos_existente else ""
            resumen = st.text_area(
                "Resumen de los Hechos *",
                value=resumen_default,
                placeholder="Inicia queja por...",
                height=120
            )
            sugerencias_hecho = sugeridor.sugerir(resumen)
            sugeridor.mostrar(sugerencias_hecho)

            grupo_vulnerable_default = []
            if datos_existente:
                gv = datos_existente['datos_basicos'][7]
                if gv:
                    valores = [v.strip() for v in gv.split(',')]
                    catalogo_lower = {v.lower(): v for v in catalogos['grupovulnerable']}
                    grupo_vulnerable_default = [
                        catalogo_lower[v.lower()]
                        for v in valores
                        if v.lower() in catalogo_lower
                    ]
            grupo_vulnerable = st.multiselect(
                "Grupo Vulnerable",
                options=catalogos['grupovulnerable'],
                default=grupo_vulnerable_default
            )
            
            mujer_agraviada_default = bool(datos_existente['datos_basicos'][8]) if datos_existente else False
            mujer_agraviada = mujer_agraviada_default
            
            observaciones_default = datos_existente['datos_basicos'][6] if datos_existente else ""
            observaciones = st.text_area(
                "Observaciones",
                value=observaciones_default,
                placeholder="Observaciones adicionales sobre el caso (laboral, nota periodistica, tortura, etc.)",
                height=120,
                max_chars=250
            )
    
    with tab2:  # Autoridad Señalada
        st.markdown("### 🏛️ Autoridades y Hechos Denunciados")
        st.markdown("Puede agregar múltiples autoridades y hechos para este expediente.")
        
        # Inicializar
        if 'autoridades_lista' not in st.session_state:
            st.session_state.autoridades_lista = []
        
        # Cargar datos si estamos en modo edición
        if modo_edicion and datos_existente and datos_existente['autoridades']:
            if not st.session_state.get('autoridades_cargadas_' + expediente_editar, False):
                st.session_state.autoridades_lista = datos_existente['autoridades'].copy()
                st.session_state['autoridades_cargadas_' + expediente_editar] = True
        
        # Contenedor para las autoridades
        autoridades_container = st.container()
        
        with autoridades_container:
            # Mostrar autoridades existentes
            if st.session_state.autoridades_lista:
                st.markdown("**Autoridades agregadas:**")
                for i, auth in enumerate(st.session_state.autoridades_lista):
                    col1, col2, col3 = st.columns([3, 3, 1])
                    with col1:
                        st.markdown(f"**Autoridad:** {auth['autoridad']}")
                    with col2:
                        st.markdown(f"**Hecho:** {auth['hecho']}")
                    with col3:
                        if st.button("❌", key=f"eliminar_auth_2{i}"):
                            del st.session_state.autoridades_lista[i]
                            st.rerun()
            
            # Separador
            st.divider()
        
            col1, col2 = st.columns(2)
            with col1:
                opciones_hecho, hechos_sugeridos = sugeridor.ordenar_opciones(catalogos['hechos'], sugerencias_hecho)
                hecho = st.selectbox(
                    "Hecho Denunciado *",
                    options=opciones_hecho,
                    index=None,
                    placeholder="Seleccione tipo de hecho",
                    format_func=lambda h: f"⭐ {h}" if h in hechos_sugeridos else h,
                    help="⭐ = sugerido a partir del Resumen de los Hechos" if hechos_sugeridos else None
                )
                autoridad = st.text_input(
                    "Autoridad Señalada *",
                    placeholder="Nombre de la autoridad específica",
                    max_chars=255
                )
                ambito = st.selectbox(
                    "Ambito *",
                    options = catalogo_autoridades['Ambito'].unique().tolist(),
                    index=None,
                    placeholder="Seleccione el ambito"
                )
                municipio = st.selectbox(
                    "Municipio *",
                    options=catalogo_autoridades[catalogo_autoridades['Ambito'] == ambito]['Municipio'].unique().tolist(),
                    index=None,
                    placeholder="Seleccione el municipio"
                )
            
            with col2:
                dependencia = st.selectbox(
                    "Dependencia *",
                    options=catalogo_autoridades[catalogo_autoridades['Municipio'] == municipio]['Dependencia'].unique().tolist(),
                    index=None,
                    placeholder="Seleccione la dependencia"
                )
                alias_dependencia = st.selectbox(
                    "Alias de Dependencia *",
                    options=catalogo_autoridades[(catalogo_autoridades['Dependencia'] == dependencia) & (catalogo_autoridades['Municipio'] == municipio)]['AliasDependencia'].unique().tolist(),
                    index=None
                )
                direccion_municipal = st.selectbox(
                    "Dirección Municipal *",
                    placeholder="Dirección de la Dependencia",
                    options=catalogo_autoridades[catalogo_autoridades['AliasDependencia'] == alias_dependencia]['DireccionMunicipal'].unique().tolist(),
                    index=None
                )
                alias_auxiliar = st.selectbox(
                    "Alias Auxiliar",
                    options=catalogos['AliasDependenciaAuxiliar'],
                    index=None
                )

        col_add1, col_add2, col_add3 = st.columns([1, 2, 1])
        with col_add2:
            if st.button("➕ Agregar Autoridad", use_container_width=True):
                # Validar campos obligatorios
                if all([autoridad, municipio, dependencia, direccion_municipal, hecho, 
                        alias_dependencia]):
                    
                    nueva_entrada = {
                        'autoridad': autoridad,
                        'municipio': municipio,
                        'dependencia': dependencia,
                        'direccion_municipal': direccion_municipal,
                        'hecho': hecho,
                        'alias_dependencia': alias_dependencia,
                        'alias_auxiliar': alias_auxiliar
                    }
                    
                    st.session_state.autoridades_lista.append(nueva_entrada)
                    st.rerun()
                else:
                    st.error("Complete todos los campos obligatorios para agregar la autoridad")
        
    with tab3:  # Personas Involucradas
        # Inicializar lista en session_state
        if 'personas_lista' not in st.session_state:
            st.session_state.personas_lista = []
        
        # Cargar datos si estamos en modo edición
        if modo_edicion and datos_existente and datos_existente['personas']:
            if not st.session_state.get('personas_cargadas_' + expediente_editar, False):
                st.session_state.personas_lista = datos_existente['personas'].copy()
                st.session_state['personas_cargadas_' + expediente_editar] = True
        
        # Contenedor para las autoridades
        personas_container = st.container()
        
        with personas_container:
            # Mostrar autoridades existentes
            if st.session_state.personas_lista:
                st.markdown("**Personas agregadas:**")
                for i, per in enumerate(st.session_state.personas_lista):
                    col1, col2, col3 = st.columns([3, 3, 1])
                    with col1:
                        st.markdown(f"**Persona:** {per['nombre']}")
                    with col2:
                        st.markdown(f"**Quejoso/Agraviado:** {per['quejoso']}")
                    with col3:
                        if st.button("❌", key=f"eliminar_per_2{i}"):
                            del st.session_state.personas_lista[i]
                            st.rerun()
                    with st.expander("Ver detalles"):
                        for key, valor in per.items():
                            if key not in ['nombre', 'quejoso']:
                                st.markdown(f"**{key.replace('_', ' ').capitalize()}**: {valor}")
            
            # Separador
            st.divider()
            col1, col2 = st.columns(2)
            
            with col1:
                nombre = st.text_input(
                    "Nombre de la Persona Quejosa",
                    placeholder="Nombre completo de la persona Quejosa",
                    max_chars=255
                )
                quejoso = st.selectbox(
                    "Quejoso o Agraviado",
                    options=["Quejosa", "Agraviada"],
                    index=None,
                )
                sexo = st.selectbox(
                    "Sexo",
                    options=["Hombre", "Mujer", "Hombre OSIG", "Mujer OSIG", "No Binario", "Colectivo", "S/D"],
                    index=None,
                )
                edad_nivel = st.selectbox(
                    "Nivel de Edad",
                    options=["Adulta", "Menor"],
                    index=None,
                )
                edad = st.number_input(
                    "Edad",
                    min_value=0,
                    max_value=120,
                    step=1,
                    help="Edad en años completos"
                )
                fecha_nacimiento = st.text_input(
                    "Fecha de Nacimiento",
                    placeholder="DD/MM/YYYY",
                    value="",
                    help="Formato: DD/MM/YYYY (deje vacío si no determina)"
                )
                ocupacion = st.text_input(
                    "Ocupación",
                    placeholder="Ocupación de la persona quejosa",
                    max_chars=255
                )
                ocupacion_nivel = st.selectbox(
                    "Nivel de Ocupación",
                    options=["Estudiante", "Desempleado", "Trabajo Formal", "Trabajo Informal", "Otro"],
                    index=None,
                )
                sabe_leer = st.checkbox(
                    "Sabe leer y Escribir",
                    help="Marque si la persona sabe leer y escribir",
                    value=True
                )
                escolaridad = st.selectbox(
                    "Escolaridad",
                    options=catalogos['Escolaridad'],
                    index=None,
                )
                estado_civil = st.selectbox(
                    "Estado Civil",
                    options=["S/D","Soltera", "Casada", "Unión Libre", "Divorciada", "Viuda", "Finada"],
                    index=None,
                )
                calidad = st.selectbox(
                    "Calidad Penal",
                    options=["S/D","Víctima Directa", "Víctima Indirecta", "Testigo", "Defensor","Imputado","Procesado","Denunciante","Sentenciado"],
                    index=None,
                )
                curp = st.text_input(
                    "CURP",
                    placeholder="Clave Única de Registro de Población",
                    max_chars=18
                )
                nacionalidad = st.text_input(
                    "Nacionalidad",
                    placeholder="Nacionalidad de la persona quejosa",
                    max_chars=100
                )
            
            with col2:
                st.markdown("**Lugar de Nacimiento:**")
                n_pais = st.text_input(
                    "País",
                    placeholder="País donde nació la persona quejosa",
                    max_chars=100
                )
                n_estado = st.text_input(
                    "Estado",
                    placeholder="Estado donde nació la persona quejosa",
                    max_chars=100
                )
                n_municipio = st.text_input(
                    "Municipio",
                    placeholder="Municipio donde nació la persona quejosa",
                    max_chars=100
                )
                st.markdown("**Domicilio:**")
                domicilio = st.text_input(
                    "Calle",
                    placeholder="Calle del domicilio",
                    max_chars=255
                )
                numero_exterior = st.text_input(
                    "Número Exterior",
                    placeholder="Número exterior del domicilio",
                    max_chars=200
                )
                numero_interior = st.text_input(
                    "Número Interior",
                    placeholder="Número interior del domicilio",
                    max_chars=200
                )
                colonia = st.text_input(
                    "Colonia",
                    placeholder="Colonia del domicilio",
                    max_chars=255
                )
                codigo_postal = st.text_input(
                    "Código Postal",
                    placeholder="Código Postal del domicilio",
                    max_chars=10
                )
                localidad_domicilio = st.text_input(
                    "Localidad",
                    placeholder="Localidad del domicilio",
                    max_chars=255
                )
                municipio_domicilio = st.text_input(
                    "Municipio",
                    placeholder="Municipio del domicilio",
                    max_chars=255
                )
                estado_domicilio = st.text_input(
                    "Estado",
                    placeholder="Estado del domicilio",
                    max_chars=255
                )
                telefono = st.text_input(
                    "Teléfono",
                    placeholder="Teléfono de contacto",
                    max_chars=50
                )
 
        col_add1, col_add2, col_add3 = st.columns([1, 2, 1])
        with col_add2:
            if st.button("➕ Agregar Persona", use_container_width=True):
                # Validar campos obligatorios
                if all([nombre, quejoso]):
                    
                    nueva_persona = {
                        'nombre': nombre,
                        'quejoso': quejoso,
                        'sexo': sexo,
                        'edad_nivel': edad_nivel,
                        'edad': edad,
                        'fecha_nacimiento': fecha_nacimiento,
                        'ocupacion': ocupacion,
                        'ocupacion_nivel': ocupacion_nivel,
                        'sabe_leer': sabe_leer,
                        'escolaridad': escolaridad,
                        'estado_civil': estado_civil,
                        'calidad': calidad,
                        'curp': curp,
                        'nacionalidad': nacionalidad,
                        'n_pais': n_pais,
                        'n_estado': n_estado,
                        'n_municipio': n_municipio,
                        'domicilio': domicilio,
                        'numero_exterior': numero_exterior,
                        'numero_interior': numero_interior,
                        'colonia': colonia,
                        'codigo_postal': codigo_postal,
                        'localidad_domicilio': localidad_domicilio,
                        'municipio_domicilio': municipio_domicilio,
                        'estado_domicilio': estado_domicilio,
                        'telefono': telefono
                    }
                    
                    st.session_state.personas_lista.append(nueva_persona)
                    st.rerun()
                else:
                    st.error("Complete todos los campos obligatorios para agregar la persona")
    
    # Validación y botones (fuera de las pestañas)
    st.divider()
    st.markdown("### 📝 Validación y Envío")
    
    # Mostrar resumen de campos obligatorios
    campos_obligatorios = {
        "Expediente": expediente,
        "Fecha de Inicio": fecha_inicio,
        "Lugar de Procedencia": lugar_procedencia,
        "Ciudad de los Hechos": ciudad_hechos,
        "Personas": personas,
        "Subprocuraduría": subprocu,
        "Recepción": recepcion,
        "Resumen de Hechos": resumen,
    }
    
    faltantes = [campo for campo, valor in campos_obligatorios.items() if not valor]
    if expediente_formato_invalido:
        faltantes.append("Expediente con formato válido (####/#### o ####/####-A)")
    if not st.session_state.autoridades_lista:
        faltantes.append("Autoridad Señalada (Tab 2)")
    if not st.session_state.personas_lista:
        faltantes.append("Persona Involucrada (Tab 3)")
    
    # Botones de acción
    col_btn1, col_btn2, col_btn3 = st.columns(3)
    
    with col_btn1:
        if st.button("💾 Guardar Queja", type="primary", width='stretch', key="btn_guardar_completo"):
            if not faltantes:
                with st.spinner("Guardando..."):
                    try:
                        with engine.begin() as conn:
                            grupo_vulnerable_str = ', '.join(grupo_vulnerable) if grupo_vulnerable else None
                            if modo_edicion:    # MODO EDICIÓN: Primero eliminar registros existentes
                                conn.execute(text("DELETE FROM Quejas WHERE Expediente = :exp"), {'exp': expediente})
                                conn.execute(text("DELETE FROM Quejas_Motivos WHERE Expediente = :exp"), {'exp': expediente})
                                conn.execute(text("DELETE FROM Quejosos_Ampliado WHERE Expediente = :exp"), {'exp': expediente})
                                
                                # 4. Actualizar Expediente
                                conn.execute(text("""
                                    UPDATE Expediente 
                                    SET `Fecha de Inicio` = :fecha_inicio, LugarProcedencia = :lugar_procedencia, CiudadDeLosHechos = :ciudad_hechos, 
                                        Personas = :personas, Subprocu = :subprocu, Recepcion = :recepcion, `Organismo emisor` = :organismo_emisor, 
                                        GrupoVulnerable = :grupo_vulnerable, MujerAgraviada = :mujer_agraviada
                                    WHERE Expediente = :expediente
                                    """), {
                                        'fecha_inicio': fecha_inicio,
                                        'lugar_procedencia': lugar_procedencia,
                                        'ciudad_hechos': ciudad_hechos,
                                        'personas': personas,
                                        'subprocu': subprocu,
                                        'recepcion': recepcion,
                                        'organismo_emisor': organismo_emisor,
                                        'grupo_vulnerable': grupo_vulnerable_str,
                                        'mujer_agraviada': 1 if mujer_agraviada else 0,
                                        'expediente': expediente
                                    })
                            else:
                                # MODO NUEVO: Insertar en Expediente
                                conn.execute(text("""
                                    INSERT INTO Expediente 
                                    (Expediente, Conclusión, Alias_Conclusión, F_Conclusion, `Fecha de Inicio`, 
                                    LugarProcedencia, CiudadDeLosHechos, Personas, Subprocu, Recepcion, 
                                    `Organismo emisor`, GrupoVulnerable, MujerAgraviada)
                                    VALUES (:expediente, 'En trámite', 'En trámite', NULL, :fecha_inicio, :lugar_procedencia, :ciudad_hechos, :personas, :subprocu, :recepcion, :organismo_emisor, :grupo_vulnerable, :mujer_agraviada)
                                    """), {
                                        'expediente': expediente,
                                        'fecha_inicio': fecha_inicio,
                                        'lugar_procedencia': lugar_procedencia,
                                        'ciudad_hechos': ciudad_hechos,
                                        'personas': personas,
                                        'subprocu': subprocu,
                                        'recepcion': recepcion,
                                        'organismo_emisor': organismo_emisor if organismo_emisor else None,
                                        'grupo_vulnerable': grupo_vulnerable_str,
                                        'mujer_agraviada': 1 if mujer_agraviada else 0
                                    })
                            
                            # Insertar autoridades
                            for auth in st.session_state.autoridades_lista:
                                conn.execute(text("""
                                    INSERT INTO Quejas 
                                    (Expediente, FechaInicio, LugarProcedencia, Recepcion, Personas, Subprocu,
                                    Observaciones, GrupoVulnerable, MujerAgraviada,
                                    `Organismo emisor`, CiudadDeLosHechos, Autoridad, Hecho, 
                                    Dependencia, Municipio, DireccionMunicipal, AliasDependencia, 
                                    AliasDependenciaAuxiliar)
                                    VALUES (:expediente, :fecha_inicio, :lugar_procedencia, :recepcion, :personas, :subprocu,
                                    :observaciones, :grupo_vulnerable, :mujer_agraviada,
                                    :organismo_emisor, :ciudad_hechos, :autoridad, :hecho, 
                                    :dependencia, :municipio, :direccion_municipal, :alias_dependencia, :alias_auxiliar)
                                    """), {
                                        'expediente': expediente,
                                        'fecha_inicio': fecha_inicio,
                                        'lugar_procedencia': lugar_procedencia,
                                        'recepcion': recepcion,
                                        'personas': personas,
                                        'subprocu': subprocu,
                                        'observaciones': observaciones if observaciones else None,
                                        'grupo_vulnerable': grupo_vulnerable_str if grupo_vulnerable_str else None,
                                        'mujer_agraviada': 1 if mujer_agraviada else 0,
                                        'organismo_emisor': organismo_emisor if organismo_emisor else None,
                                        'ciudad_hechos': ciudad_hechos,
                                        'autoridad': auth['autoridad'],
                                        'hecho': auth['hecho'],
                                        'dependencia': auth['dependencia'],
                                        'municipio': auth['municipio'],
                                        'direccion_municipal': auth['direccion_municipal'],
                                        'alias_dependencia': auth['alias_dependencia'],
                                        'alias_auxiliar': auth['alias_auxiliar']
                                    })
                            
                            # Insertar motivo
                            if resumen and resumen.strip():
                                conn.execute(text("""
                                    INSERT INTO Quejas_Motivos (Expediente, Motivo)
                                    VALUES (:expediente, :motivo)
                                    """), {
                                    'expediente': expediente,
                                    'motivo': resumen.strip()
                                })
                            
                            # Insertar personas
                            if st.session_state.personas_lista:
                                for per in st.session_state.personas_lista:
                                    conn.execute(text("""
                                        INSERT INTO Quejosos_Ampliado 
                                        (Expediente, Nombre, `Quejoso/Agraviado`, Actividad, Sexo, 
                                        Edad, EdadNumero, CalidadPenal, Subprocu, 
                                        `Ocupación-Nivel`, Fecha_Nacimiento, 
                                        Nacionalidad, Curp, LugarNacimiento_Pais, LugarNacimiento_Entidad, 
                                        LugarNacimiento_Mucipio, `Sabe Leer`, 
                                        Escolaridad, Estado_Civil, Calle, Numero_ext, 
                                        Numero_int, CodigoPostal, Colonia, Domicilio_Localidad, 
                                        Domicilio_Municipio, Domicilio_Entidad, Telefono)
                                        VALUES (:expediente, :nombre, :quejoso, :ocupacion, :sexo, :edad, :edad_numero, :calidad_penal, :subprocu, :ocupacion_nivel, :fecha_nacimiento, :nacionalidad, :curp, :lugar_nacimiento_pais, :lugar_nacimiento_entidad, :lugar_nacimiento_municipio, :sabe_leer, :escolaridad, :estado_civil, :calle, :numero_exterior, :numero_interior, :codigo_postal, :colonia, :domicilio_localidad, :domicilio_municipio, :domicilio_entidad, :telefono)
                                    """), {
                                        'expediente': expediente,
                                        'nombre': per['nombre'],
                                        'quejoso': per['quejoso'],
                                        'ocupacion': per['ocupacion'] if per['ocupacion'] else None,
                                        'sexo': per['sexo'] if per['sexo'] else None,
                                        'edad': per['edad_nivel'] if per['edad_nivel'] else None,
                                        'edad_numero': str(per['edad']) if per['edad'] else None,
                                        'calidad_penal': per['calidad'] if per['calidad'] else None,
                                        'subprocu': subprocu if subprocu else None,
                                        'ocupacion_nivel': per['ocupacion_nivel'] if per['ocupacion_nivel'] else None,
                                        'fecha_nacimiento': per['fecha_nacimiento'] if per['fecha_nacimiento'] else None,
                                        'nacionalidad': per['nacionalidad'] if per['nacionalidad'] else None,
                                        'curp': per['curp'] if per['curp'] else None,
                                        'lugar_nacimiento_pais': per['n_pais'] if per['n_pais'] else None,
                                        'lugar_nacimiento_entidad': per['n_estado'] if per['n_estado'] else None,
                                        'lugar_nacimiento_municipio': per['n_municipio'] if per['n_municipio'] else None,
                                        'sabe_leer': per['sabe_leer'] if per['sabe_leer'] else 1,
                                        'escolaridad': per['escolaridad'] if per['escolaridad'] else None,
                                        'estado_civil': per['estado_civil'] if per['estado_civil'] else None,
                                        'calle': per['domicilio'] if per['domicilio'] else None,
                                        'numero_exterior': per['numero_exterior'] if per['numero_exterior'] else None,
                                        'numero_interior': per['numero_interior'] if per['numero_interior'] else None,
                                        'codigo_postal': per['codigo_postal'] if per['codigo_postal'] else None,
                                        'colonia': per['colonia'] if per['colonia'] else None,
                                        'domicilio_localidad': per['localidad_domicilio'] if per['localidad_domicilio'] else None,
                                        'domicilio_municipio': per['municipio_domicilio'] if per['municipio_domicilio'] else None,
                                        'domicilio_entidad': per['estado_domicilio'] if per['estado_domicilio'] else None,
                                        'telefono': per['telefono'] if per['telefono'] else None,
                                    })
                            
                            # Bitácora para el monitoreo de capturas (Secretaría General)
                            log_event(engine, st.session_state.get('session_id'), st.session_state.get('usuario'),
                                      {'subprocu': subprocu}, 'EDICION_QUEJA' if modo_edicion else 'CAPTURA_QUEJA', expediente)
                            st.success(f"✅ Expediente {expediente} {'actualizado' if modo_edicion else 'guardado'} exitosamente!")
                            st.balloons()
                            # Limpiar cache de catálogos
                            cargar_catalogos.clear()
                            
                            # Limpiar estado
                            if 'expediente_editar' in st.session_state:
                                del st.session_state.expediente_editar
                            
                            # Limpiar listas
                            st.session_state.autoridades_lista = []
                            st.session_state.personas_lista = []
                        
                    except Exception as e:
                        st.error(f"❌ Error al guardar: {str(e)[:300]}")
            else:
                st.error(f"Complete los campos obligatorios faltantes: {', '.join(faltantes)}")
    
    with col_btn2:
        if st.button("🔄 Limpiar Formulario", width='stretch', key="btn_limpiar_completo"):
            # Limpiar todas las listas y estados
            st.session_state.autoridades_lista = []
            st.session_state.personas_lista = []
            
            if 'expediente_editar' in st.session_state:
                del st.session_state.expediente_editar
            
            # Limpiar parámetros y recargar
            st.query_params.clear()
            st.rerun()