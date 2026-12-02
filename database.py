import streamlit as st
from datetime import datetime
import pandas as pd
from sqlalchemy import create_engine, text
import json
    
@st.cache_resource
def get_connection_mysql():
    try:
        engine = create_engine(
            f"mysql+pymysql://{st.secrets['DB_USER']}:{st.secrets['DB_PASS']}"
            f"@{st.secrets['DB_SERVER']}:{st.secrets.get('DB_PORT', 3306)}"
            f"/{st.secrets['DB_NAME']}?charset=utf8mb4",
            # La red cierra conexiones inactivas ("MySQL server has gone away"):
            pool_pre_ping=True,      # probar la conexión antes de usarla y reabrirla si murió
            pool_recycle=280,        # no reutilizar conexiones de más de ~5 minutos
            # Con varias Subprocuradurías a la vez no agotar el pool, y que una
            # conexión colgada falle rápido en vez de bloquear a los demás
            pool_size=10,
            max_overflow=20,
            pool_timeout=20,
            connect_args={"connect_timeout": 10, "read_timeout": 120, "write_timeout": 120},
        )
        return engine
    except KeyError as e:
        st.error(f"Falta variable en secrets: {e}")
        return None
    except Exception as e:
        st.error(f"Error inesperado: {str(e)[:200]}")
        return None

@st.cache_data(ttl=600)  # Cache por 10 minutos
def cargar_catalogos(_engine):
    catalogos = {}
    
    def leer(query, col):
        return pd.read_sql(query, _engine)[col].tolist()
 
    # Si algo falla se lanza el error: st.cache_data no guarda excepciones
    catalogos['municipios']                  = leer("SELECT DISTINCT Municipio FROM Quejas WHERE Municipio IS NOT NULL ORDER BY Municipio", 'Municipio')
    catalogos['procedencia']                 = leer("SELECT DISTINCT LugarProcedencia FROM Quejas WHERE LugarProcedencia IS NOT NULL ORDER BY LugarProcedencia", 'LugarProcedencia')
    catalogos['ciudadhechos']                = leer("SELECT DISTINCT CiudadDeLosHechos FROM Quejas WHERE CiudadDeLosHechos IS NOT NULL ORDER BY CiudadDeLosHechos", 'CiudadDeLosHechos')
    catalogos['recepcion']                   = ['App móvil','Correo Postal','Email','Escrita','FAX','Oficiosa','Personal','SIPRODHEG','Telefónica','Unidad móvil','Videoconferencia','Visita','Whatsapp','Otro']
    catalogos['hechos']                      = leer("SELECT DISTINCT Hecho FROM Quejas WHERE Hecho IS NOT NULL AND YEAR(FechaInicio)>2023 ORDER BY Hecho", 'Hecho')
    catalogos['hechosNR']                    = leer("SELECT DISTINCT Hecho FROM NoRecomendaciones WHERE Hecho IS NOT NULL AND YEAR(Fecha_NR)>2024 ORDER BY Hecho", 'Hecho')
    catalogos['hechosR']                     = leer("SELECT DISTINCT Causa FROM Recomendaciones WHERE Causa IS NOT NULL AND YEAR(FechaRecom)>2024 ORDER BY Causa", 'Causa')
    catalogos['sub']                         = ['A (ZONA A)', 'B (ZONA B)', 'C (ZONA C)', 'D (ZONA D)', 'E (ZONA E)']
    catalogos['dependencias']                = leer("SELECT DISTINCT Dependencia FROM Quejas WHERE Dependencia IS NOT NULL ORDER BY Dependencia", 'Dependencia')
    catalogos['dependenciasNR']              = leer("SELECT DISTINCT Dependencia FROM NoRecomendaciones WHERE Dependencia IS NOT NULL AND YEAR(Fecha_NR)>2024 ORDER BY Dependencia", 'Dependencia')
    catalogos['autoridadR']                  = leer("SELECT DISTINCT Autoridad FROM Recomendaciones WHERE Autoridad IS NOT NULL AND YEAR(FechaRecom)>2024 ORDER BY Autoridad", 'Autoridad')
    catalogos['grupovulnerable']             = leer("SELECT DISTINCT Grupo FROM Catalogo_Interseccionalidad WHERE Grupo IS NOT NULL ORDER BY Grupo", 'Grupo')
    catalogos['organismoemisor']             = leer("SELECT DISTINCT Organismo FROM Catalogo_Organismo_Emisor WHERE Organismo IS NOT NULL ORDER BY Organismo", 'Organismo')
    catalogos['DireccionMunicipal']          = leer("SELECT DISTINCT DireccionMunicipal FROM Quejas WHERE DireccionMunicipal IS NOT NULL ORDER BY DireccionMunicipal", 'DireccionMunicipal')
    catalogos['AliasDependencia']            = leer("SELECT DISTINCT AliasDependencia FROM Quejas WHERE AliasDependencia IS NOT NULL ORDER BY AliasDependencia", 'AliasDependencia')
    catalogos['TipoDependencia']             = ['Autónomo', 'Poder del Estado']
    catalogos['AliasDependenciaAuxiliar']    = ['Seguridad Penitenciaria', 'Personal Administrativo', 'Personal Operativo', 'Personal Sustancial']
    catalogos['Escolaridad']                 = leer("SELECT DISTINCT Escolaridad FROM Quejosos_Ampliado WHERE Escolaridad IS NOT NULL ORDER BY Escolaridad", 'Escolaridad')
    catalogos['Status']                      = leer("SELECT DISTINCT Conclusión FROM Expediente WHERE Conclusión IS NOT NULL ORDER BY Conclusión", 'Conclusión')
    catalogos['Alias_Status']                = leer("SELECT DISTINCT Alias_Conclusión FROM Expediente WHERE Alias_Conclusión IS NOT NULL ORDER BY Alias_Conclusión", 'Alias_Conclusión')
    catalogos['TipoViolencia']               = leer("SELECT DISTINCT `Tipo De Violencia` FROM Expediente WHERE `Tipo De Violencia` IS NOT NULL ORDER BY `Tipo De Violencia`", 'Tipo De Violencia')
    catalogos['AmbitoViolencia']             = leer("SELECT DISTINCT AmbitoModalidadViolencia FROM Expediente WHERE AmbitoModalidadViolencia IS NOT NULL ORDER BY AmbitoModalidadViolencia", 'AmbitoModalidadViolencia')
 

    return catalogos


def obtener_catalogos(engine):
    """Catálogos para los formularios. Si la base no responde no se guarda nada
    en caché (antes quedaban vacíos 10 minutos); se avisa y se ofrece reintentar."""
    try:
        return cargar_catalogos(engine)
    except Exception as e:
        print(f"Error cargando catálogos: {e}")
        st.error("No se pudo conectar con la base de datos para cargar los catálogos. "
                 "Espere unos segundos y presione **Reintentar**.", icon=":material/cloud_off:")
        if st.button("Reintentar", icon=":material/refresh:", type="primary"):
            st.rerun()
        st.stop()

def cargar_autoridades(_engine):
    autoridades = pd.read_sql("SELECT DISTINCT * FROM Catalogo_Autoridades", _engine)
    return autoridades

def cargar_datos_queja(engine, expediente):
    with engine.connect() as conn:
        # Datos basicos
        result = conn.execute(text("""
            SELECT DISTINCT 
                e.Expediente, q.FechaInicio, q.LugarProcedencia, e.Recepcion, 
                e.Personas, e.Subprocu, q.Observaciones, e.GrupoVulnerable, 
                e.MujerAgraviada, e.`Organismo emisor`, q.CiudadDeLosHechos
            FROM Expediente as e
                    left join Quejas as q on q.Expediente=e.Expediente
            WHERE e.Expediente = :expediente
            group by e.Expediente, q.FechaInicio, q.LugarProcedencia, e.Recepcion, 
                e.Personas, e.Subprocu, q.Observaciones, e.GrupoVulnerable, 
                e.MujerAgraviada, e.`Organismo emisor`, q.CiudadDeLosHechos
        """), {'expediente': expediente})
        datos_basicos = result.fetchone()
        if not datos_basicos:
            return None
        
        # Cargar motivo/resumen
        result = conn.execute(text("""
            SELECT Motivo 
            FROM Quejas_Motivos 
            WHERE Expediente = :expediente
        """), {'expediente': expediente})
        motivo_row = result.fetchone()
        motivo = motivo_row[0] if motivo_row else ""
        
        # Cargar autoridades
        result =    conn.execute(text("""
            SELECT DISTINCT 
                Autoridad, Municipio, Dependencia, DireccionMunicipal, 
                Hecho, AliasDependencia, AliasDependenciaAuxiliar
            FROM Quejas 
            WHERE Expediente = :expediente AND Autoridad IS NOT NULL
        """), {'expediente': expediente})
        autoridades = [
            {
                'autoridad':          row[0],
                'municipio':          row[1],
                'dependencia':        row[2],
                'direccion_municipal':row[3],
                'hecho':              row[4],
                'alias_dependencia':  row[5],
                'alias_auxiliar': row[6]
            }
            for row in result.fetchall()
        ]
        
        # Cargar personas
        result = conn.execute(text("""
            SELECT 
                Nombre, `Quejoso/Agraviado`, Actividad, Sexo, 
                Edad, EdadNumero, CalidadPenal, Subprocu, 
                `Ocupación-Nivel`, Victima_Tipo, Fecha_Nacimiento, 
                Nacionalidad, Curp, LugarNacimiento_Pais, LugarNacimiento_Entidad, 
                LugarNacimiento_Mucipio, LugarNacimiento_Poblacion, `Sabe Leer`, 
                Escolaridad, Estado_Civil, Calle, Numero_ext, 
                Numero_int, CodigoPostal, Colonia, Domicilio_Localidad, 
                Domicilio_Municipio, Domicilio_Entidad, Telefono
            FROM Quejosos_Ampliado 
            WHERE Expediente = :expediente
        """), {'expediente': expediente})
        
        personas = [
            {
                'nombre': row[0],
                'quejoso': row[1],
                'ocupacion': row[2],
                'sexo': row[3],
                'edad_nivel': row[4],
                'edad':  row[5],
                'calidad': row[6],
                'ocupacion_nivel': row[9],
                'fecha_nacimiento': row[10],
                'nacionalidad': row[11],
                'curp': row[12],
                'n_pais': row[13],
                'n_estado': row[14],
                'n_municipio': row[15],
                'sabe_leer': bool(row[17]),
                'escolaridad': row[18],
                'estado_civil': row[19],
                'domicilio': row[20],
                'numero_exterior': row[21],
                'numero_interior': row[22],
                'codigo_postal': row[23],
                'colonia': row[24],
                'localidad_domicilio': row[25],
                'municipio_domicilio': row[26],
                'estado_domicilio': row[27],
                'telefono': row[28]
            }
            for row in result.fetchall()
        ]

        return {
            'datos_basicos': datos_basicos,
            'motivo': motivo,
            'autoridades': autoridades,
            'personas': personas
        }

def log_event(conn, session_id, ip, session_state, evento, pagina=None):
    try:
        state_dict = dict(session_state)
        state_str  = json.dumps(state_dict, ensure_ascii=False, default=str)
        with conn.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO acceso_logs (session_id, ip, session_state, evento, pagina)
                    VALUES (:session_id, :ip, :session_state, :evento, :pagina)
                """),
                {
                    "session_id": session_id,
                    "ip": ip,
                    "session_state": state_str[:65535],
                    "evento": evento,
                    "pagina": pagina
                }
            )
    except Exception as e:
        print(f"Error guardando log: {e}")