"""Lectura y escritura en MySQL con SQLAlchemy."""
import pandas as pd
from sqlalchemy import text

TABLA = "Recursos"
CAMPO_LLAVE = "id"


def leer(eng, sql: str, **params) -> pd.DataFrame:
    return pd.read_sql(text(sql), eng, params=params or None)


def transaccion(eng, operacion):
    """Ejecuta `operacion(con)` en una transacción: todo se guarda o nada."""
    with eng.begin() as con:
        return operacion(con)


def ejecutar(con, sql: str, **params):
    return con.execute(text(sql), params)


def _valor(v):
    try:
        if v is None or pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v.item() if hasattr(v, "item") else v


def insertar(con, tabla: str, datos: dict) -> int:
    """INSERT con los campos de `datos`; devuelve el id nuevo."""
    cols = list(datos)
    sql = (f"INSERT INTO `{tabla}` (" + ", ".join(f"`{c}`" for c in cols) + ") VALUES ("
           + ", ".join(f":p{i}" for i in range(len(cols))) + ")")
    r = con.execute(text(sql), {f"p{i}": _valor(datos[c]) for i, c in enumerate(cols)})
    return int(r.lastrowid)


def actualizar(con, tabla: str, llave: str, id_valor, datos: dict):
    """UPDATE de los campos de `datos` (None deja el campo en NULL)."""
    cols = list(datos)
    sql = (f"UPDATE `{tabla}` SET " + ", ".join(f"`{c}` = :p{i}" for i, c in enumerate(cols))
           + f" WHERE `{llave}` = :llave")
    params = {f"p{i}": _valor(datos[c]) for i, c in enumerate(cols)}
    params["llave"] = _valor(id_valor)
    con.execute(text(sql), params)
