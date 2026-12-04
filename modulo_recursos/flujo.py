"""Flujo de recursos: avisos personales, asignación de proyectista y envío.

  Seguimiento captura (sin proyectista, estatus PENDIENTE)
  -> quien asigna ve «X recursos sin proyectista», asigna en «Por asignar» y presiona ENVIAR
  -> cada proyectista recibe el aviso «Nuevo recurso asignado» y da seguimiento
  -> si un recurso pasa a EN REVISIÓN o FIRMA se avisa a quien asigna.

Los avisos van al NOMBRE de la persona (una persona puede usar varias computadoras).
Las funciones que escriben reciben `con`, la conexión de una transacción (datos.transaccion).
"""
import unicodedata
from datetime import date, datetime

import pandas as pd
import streamlit as st

from . import config as cfg
from .datos import ejecutar, leer

ESTATUS = ["PENDIENTE", "PROYECTANDO", "EN REVISIÓN", "FIRMA", "CONCLUIDO"]
PERMISO_ASIGNAR = "recursos.asignar"
PERMISO_PROYECTISTA = "recursos.proyectista"
ESTATUS_INICIAL = "PENDIENTE"
ESTATUS_AVISAN = {"EN REVISIÓN": "Recurso listo para revisión",      # avisan a quien asigna
                  "FIRMA": "Recurso listo para firma"}
DIAS_POR_VENCER = 7
_TABLAS = {"usuarios_avisos", "recursos_asignaciones"}


def _norm(v) -> str:
    s = unicodedata.normalize("NFKD", "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).upper().split())


def concluido(estatus) -> bool:
    return "CONCLU" in _norm(estatus)


def _fecha(v):
    if v is None or (not isinstance(v, (date, datetime)) and pd.isna(v)):
        return None
    return pd.Timestamp(v).strftime("%d/%m/%Y")


# ---------- Disponibilidad ----------
def disponible(eng) -> bool:
    """True si MySQL ya tiene las tablas del flujo (se corrió la migración)."""
    s = st.session_state
    if s.get("_rc_flujo_ok"):
        return True
    try:
        tablas = {t.lower() for t in leer(eng, "SHOW TABLES").iloc[:, 0]}
    except Exception:
        return False
    ok = _TABLAS <= tablas
    if ok:
        s._rc_flujo_ok = True
    return ok


# ---------- Personas ----------
def personas_con(permiso: str) -> list[str]:
    return sorted({str(n).strip() for n in cfg.personas(permiso) if n}, key=_norm)


def proyectistas() -> list[str]:
    return personas_con(PERMISO_PROYECTISTA)


def guardar_personas(eng, permiso: str, nombres):
    """Deja en recursos_personas la lista vigente (la usa SUNIED Lite, que no ve Access).
    Solo escribe si cambió."""
    nombres = sorted({str(n).strip() for n in nombres if n})
    actuales = sorted(leer(eng, "SELECT Nombre FROM recursos_personas WHERE Permiso = :p", p=permiso)["Nombre"])
    if actuales == nombres:
        return

    def escribir(con):
        ejecutar(con, "DELETE FROM recursos_personas WHERE Permiso = :p", p=permiso)
        for n in nombres:
            ejecutar(con, "INSERT INTO recursos_personas (Permiso, Nombre) VALUES (:p, :n)", p=permiso, n=n)
    with eng.begin() as con:
        escribir(con)


# ---------- Avisos ----------
def avisar(con, para, titulo, mensaje, id_recurso=None, tipo="info"):
    ejecutar(con, "INSERT INTO usuarios_avisos (Para, Tipo, Titulo, Mensaje, IdRecurso, Fecha, Leido) "
                  "VALUES (:para, :tipo, :titulo, :mensaje, :id, :fecha, 0)",
             para=str(para)[:100], tipo=tipo, titulo=str(titulo)[:255], mensaje=str(mensaje)[:255],
             id=id_recurso, fecha=datetime.now())


def avisos_de(eng, nombre) -> pd.DataFrame:
    return leer(eng, "SELECT Id, Tipo, Titulo, Mensaje, IdRecurso, Fecha FROM usuarios_avisos "
                     "WHERE Para = :n AND Leido = 0 ORDER BY Fecha DESC, Id DESC", n=nombre)


def marcar_leidos(con, ids):
    for i in ids:
        ejecutar(con, "UPDATE usuarios_avisos SET Leido = 1, FechaLeido = :f WHERE Id = :i",
                 f=datetime.now(), i=int(i))


def marcar_leidos_de_recurso(con, nombre, id_recurso):
    ejecutar(con, "UPDATE usuarios_avisos SET Leido = 1, FechaLeido = :f "
                  "WHERE Para = :n AND IdRecurso = :i AND Leido = 0",
             f=datetime.now(), n=nombre, i=int(id_recurso))


def recursos_con_aviso(eng, nombre) -> set:
    """Ids de recursos con aviso sin leer para esa persona (para marcar «nuevo»)."""
    df = leer(eng, "SELECT DISTINCT IdRecurso FROM usuarios_avisos WHERE Para = :n AND Leido = 0 "
                   "AND IdRecurso IS NOT NULL", n=nombre)
    return {int(x) for x in df["IdRecurso"]}


# ---------- Consultas ----------
def sin_asignar(eng) -> pd.DataFrame:
    df = leer(eng, "SELECT id, Tipo, Expediente, Quejoso, ActoControvertido, Recibido, Termino, Estatus, "
                   "CapturadoPor, FechaCaptura FROM Recursos "
                   "WHERE (Proyectando IS NULL OR Proyectando = '') ORDER BY Recibido, id")
    return df[~df["Estatus"].map(concluido)].reset_index(drop=True)


def contar_sin_asignar(eng) -> int:
    return len(sin_asignar(eng))


def carga(eng, nombres) -> pd.DataFrame:
    """Pendientes, vencidos y por vencer de cada proyectista."""
    df = leer(eng, "SELECT Proyectando, Estatus, Termino FROM Recursos WHERE Proyectando IS NOT NULL")
    df = df[~df["Estatus"].map(concluido)]
    hoy = pd.Timestamp.today().normalize()
    dias = (pd.to_datetime(df["Termino"], errors="coerce") - hoy).dt.days
    df = df.assign(_p=df["Proyectando"].map(_norm), _d=dias)
    filas = []
    for n in nombres:
        m = df[df["_p"] == _norm(n)]
        filas.append({"Proyectista": n, "Pendientes": len(m), "Vencidos": int((m["_d"] < 0).sum()),
                      f"Vencen en {DIAS_POR_VENCER} días": int(m["_d"].between(0, DIAS_POR_VENCER).sum())})
    return pd.DataFrame(filas, columns=["Proyectista", "Pendientes", "Vencidos", f"Vencen en {DIAS_POR_VENCER} días"])


def plazos_de(eng, nombre) -> tuple[int, int]:
    """(vencidos, por vencer) de los pendientes de esa persona."""
    c = carga(eng, [nombre]).iloc[0]
    return int(c["Vencidos"]), int(c[f"Vencen en {DIAS_POR_VENCER} días"])


# ---------- Asignar ----------
def asignar(con, id_recurso, proyectista, quien) -> dict | None:
    """Asigna (o reasigna) un recurso: actualiza Recursos, guarda el historial y avisa.
    Devuelve None si ya estaba asignado a esa persona."""
    fila = ejecutar(con, "SELECT Expediente, Tipo, Termino, Proyectando FROM Recursos WHERE id = :i",
                    i=int(id_recurso)).fetchone()
    if fila is None:
        raise ValueError(f"El recurso {id_recurso} ya no existe.")
    expediente, tipo, termino, anterior = fila
    anterior = (anterior or "").strip() or None
    if anterior and _norm(anterior) == _norm(proyectista):
        return None
    ahora = datetime.now()
    ejecutar(con, "UPDATE Recursos SET Proyectando = :p, AsignadoPor = :q, FechaAsignacion = :f WHERE id = :i",
             p=proyectista, q=quien, f=ahora, i=int(id_recurso))
    ejecutar(con, "INSERT INTO Recursos_Asignaciones (IdRecurso, Proyectista, Anterior, AsignadoPor, Fecha) "
                  "VALUES (:i, :p, :a, :q, :f)", i=int(id_recurso), p=proyectista, a=anterior, q=quien, f=ahora)
    plazo = f" Término: {_fecha(termino)}." if _fecha(termino) else ""
    avisar(con, proyectista, "Nuevo recurso asignado",
           f"{tipo or 'Recurso'} {expediente}. Te lo asignó {quien}.{plazo}", int(id_recurso), "info")
    if anterior:
        avisar(con, anterior, "Recurso reasignado",
               f"{tipo or 'Recurso'} {expediente} ahora lo atiende {proyectista}.", int(id_recurso), "aviso")
    return {"id": int(id_recurso), "expediente": expediente, "proyectista": proyectista, "anterior": anterior}


def enviar(con, asignaciones: dict, quien) -> list[dict]:
    """{id_recurso: proyectista} -> asigna todos en la transacción del llamador."""
    hechas = []
    for id_recurso, proyectista in asignaciones.items():
        r = asignar(con, id_recurso, proyectista, quien)
        if r:
            hechas.append(r)
    return hechas


def al_cambiar_estatus(con, id_recurso, expediente, anterior, nuevo, quien):
    """Si el recurso pasa a EN REVISIÓN o FIRMA, avisa a quienes asignan (menos a quien lo cambió)."""
    if nuevo not in ESTATUS_AVISAN or _norm(nuevo) == _norm(anterior):
        return
    for persona in personas_con(PERMISO_ASIGNAR):
        if _norm(persona) != _norm(quien):
            avisar(con, persona, ESTATUS_AVISAN[nuevo],
                   f"{quien} pasó el expediente {expediente} a {nuevo}.", int(id_recurso), "aviso")


def borrar_rastro(con, id_recurso):
    """Antes de eliminar un recurso: su historial y sus avisos."""
    ejecutar(con, "DELETE FROM Recursos_Asignaciones WHERE IdRecurso = :i", i=int(id_recurso))
    ejecutar(con, "DELETE FROM usuarios_avisos WHERE IdRecurso = :i", i=int(id_recurso))
