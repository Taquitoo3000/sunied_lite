"""Catálogo de recursos: valores permitidos por tipo y normalización de lo capturado a mano.

Modelo:
- Recurso de queja (CNDH): contra la omisión o inactividad durante el procedimiento.
- Recurso de revisión (PRODHEG): contra la no admisión o el sobreseimiento de la
  Subprocuraduría; lo resuelve la persona titular (Reglamento Interno, art. 70 fr. V-VI)
  y se registra la causa del acuerdo impugnado (art. 92-B).
- Recurso de impugnación (CNDH): contra recomendaciones, no recomendaciones, acuerdos de
  cumplimiento o la resolución de un recurso de revisión.

En la base el acto y la determinación son texto. Lo nuevo se guarda con el valor del
catálogo; lo histórico se normaliza al leerlo con las reglas de abajo. En revisión, la
causa va dentro del texto del acto ("No admisión por falta de materia").
"""
import re
import unicodedata

import pandas as pd

POR_DEFINIR = "Por definir"
PENDIENTE = "Pendiente"
SIN_DATO = "Sin dato"
SIN_ESPECIFICAR = "Sin especificar"

TIPOS = ["Queja", "Revisión", "Impugnación"]
NOMBRE_TIPO = {"Queja": "Recurso de queja (CNDH)", "Revisión": "Recurso de revisión (PRODHEG)",
               "Impugnación": "Recurso de impugnación (CNDH)"}

ACTOS = {
    "Queja": ["Omisión e inactividad"],
    "Revisión": ["No admisión", "No admisión parcial", "Sobreseimiento"],
    "Impugnación": ["Recomendación", "No recomendación", "Acuerdo de cumplimiento",
                    "Resolución de recurso de revisión", "No aceptación de la recomendación"],
}
CAUSAS = ["Falta de materia", "Extemporaneidad", "Incompetencia", "Desistimiento",
          "Falta de interés", "Solución durante el trámite"]
DETERMINACIONES = {
    "Queja": ["Desechado", "No admitido", "Apercibimiento", "Atracción"],
    "Revisión": ["Confirma", "Modifica", "Revoca", "Desechado"],
    "Impugnación": ["Desechado", "No admitido", "Improcedente", "Confirmado", "Revocado", "Atracción"],
}


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def limpio(v) -> str:
    """Mayúsculas, sin acentos, espacios simples. '' si está vacío."""
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    s = unicodedata.normalize("NFKD", str(v).replace("ò", "ó"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.upper().split())


def tipo_canonico(tipo) -> str | None:
    """'REVISION', 'revisión ' -> 'Revisión'. None si no es un tipo conocido."""
    k = limpio(tipo)
    return next((t for t in TIPOS if limpio(t) == k), None)


def _tiene(s, *pal):
    return any(p in s for p in pal)


def componer_acto(acto, causa=None) -> str | None:
    """Texto a guardar: en revisión la causa va pegada ('No admisión por falta de materia')."""
    if not acto:
        return None
    if causa and causa != SIN_ESPECIFICAR:
        return f"{acto} por {causa[0].lower()}{causa[1:]}"
    return acto


# ---------------------------------------------------------------------------
# reglas de normalización
# ---------------------------------------------------------------------------
def _causa(s):
    if "MATERIA" in s:
        return "Falta de materia"
    if "EXTEMPORAN" in s:
        return "Extemporaneidad"
    if "INCOMPETENCIA" in s:
        return "Incompetencia"
    if "DESISTIMIENTO" in s:
        return "Desistimiento"
    if "INTERES" in s:
        return "Falta de interés"
    if "SOLUCION" in s:
        return "Solución durante el trámite"
    return SIN_ESPECIFICAR


def _acto_queja(s):
    return "Omisión e inactividad" if s else POR_DEFINIR


def _acto_revision(s):
    if not s or _tiene(s, "RECURSO DE REVISION"):
        return POR_DEFINIR
    if _tiene(s, "PARCIAL", "ADMISION Y NO", "NO ADMISION Y ADMISION"):
        return "No admisión parcial"
    if _tiene(s, "SOBRESEIMIENTO", "SOLUCION AL TRAMITE"):
        return "Sobreseimiento"
    if _tiene(s, "NO ADMISION", "INCOMPETENCIA", "CALIFICACION"):
        return "No admisión"
    return POR_DEFINIR


def _acto_impugnacion(s):
    if not s:
        return POR_DEFINIR
    if _tiene(s, "SOLICITA NUEVAMENTE", "RECORDATORIO"):
        return "No recomendación"
    if _tiene(s, "REVISION", "AL RR", "RR DE", "REC. REV", "RECURSO DE REV", "CONFIRMACION DE LA NO",
              "CONFIRMACION AL ACUERDO", "CONFIRMACION DEL ACUERDO"):
        return "Resolución de recurso de revisión"
    if _tiene(s, "CUMPLI"):
        return "Acuerdo de cumplimiento"
    if _tiene(s, "NO ACEPTACION", "NEGATIVA DE ACEPTACION"):
        return "No aceptación de la recomendación"
    if _tiene(s, "NO RECOM", "RNR", "NO RECOMED") or re.search(r"\bNR\b", s):
        return "No recomendación"
    if _tiene(s, "RECOMENDACION", "RESOLUTIVO", "INSUFISIENCIA"):
        return "Recomendación"
    return POR_DEFINIR


def _det_queja(s):
    if _tiene(s, "DESECH", "SIN MATERIA"):
        return "Desechado"
    if _tiene(s, "NO ADMITID"):
        return "No admitido"
    if _tiene(s, "APERCIB"):
        return "Apercibimiento"
    if _tiene(s, "ATRA"):
        return "Atracción"
    return POR_DEFINIR


def _det_revision(s):
    if _tiene(s, "MODIFICA"):
        return "Modifica"
    if _tiene(s, "REVOCA"):
        return "Revoca"
    if _tiene(s, "CONFIRMA"):
        return "Confirma"
    if _tiene(s, "DESECHA"):
        return "Desechado"
    return POR_DEFINIR


def _det_impugnacion(s):
    if _tiene(s, "NO ADMITID"):
        return "No admitido"
    if _tiene(s, "DESECH"):
        return "Desechado"
    if s == "IMPROCEDENTE":
        return "Improcedente"
    if _tiene(s, "SUFICIENCIA", "INFUNDADO", "POR CUMPLIDA", "CONFIRM", "CONFIIRM"):
        return "Confirmado"
    if _tiene(s, "REVOC"):
        return "Revocado"
    if _tiene(s, "ATRA"):
        return "Atracción"
    return POR_DEFINIR


_REGLAS_ACTO = {"Queja": _acto_queja, "Revisión": _acto_revision, "Impugnación": _acto_impugnacion}
_REGLAS_DET = {"Queja": _det_queja, "Revisión": _det_revision, "Impugnación": _det_impugnacion}


def normalizar_acto(tipo, texto) -> tuple[str, str | None]:
    """(acto del catálogo, causa). La causa solo aplica a revisión; si no, None."""
    t = tipo_canonico(tipo)
    s = limpio(texto)
    if t is None:
        return POR_DEFINIR, None
    # Valor exacto del catálogo (lo que guarda el formulario nuevo)
    for a in ACTOS[t]:
        if s == limpio(a):
            return a, (SIN_ESPECIFICAR if t == "Revisión" else None)
    acto = _REGLAS_ACTO[t](s)
    if t != "Revisión":
        return acto, None
    return acto, (POR_DEFINIR if acto == POR_DEFINIR else _causa(s))


def normalizar_determinacion(tipo, texto, estatus=None) -> str:
    t = tipo_canonico(tipo)
    s = limpio(texto)
    if not s:
        return SIN_DATO if "CONCLU" in limpio(estatus) else PENDIENTE
    if t is None:
        return POR_DEFINIR
    for d in DETERMINACIONES[t]:
        if s == limpio(d):
            return d
    return _REGLAS_DET[t](s)


def etiqueta_acto(tipo, texto) -> str:
    """Para mostrar en tablas: el acto del catálogo (con causa en revisión) o
    'Por definir' si lo capturado no alcanza."""
    acto, causa = normalizar_acto(tipo, texto)
    if acto == POR_DEFINIR:
        return POR_DEFINIR
    return componer_acto(acto, causa)


def normalizar_df(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega las columnas 'Acto', 'Causa' y 'Determinación normalizada' (no toca las originales)."""
    df = df.copy()
    if df.empty:
        df["Acto"] = df["Causa"] = df["Determinación normalizada"] = pd.Series(dtype=object)
        return df
    actos = [normalizar_acto(t, a) for t, a in zip(df["Tipo"], df["ActoControvertido"])]
    df["Acto"] = [a for a, _ in actos]
    df["Causa"] = [c for _, c in actos]
    estatus = df["Estatus"] if "Estatus" in df.columns else [None] * len(df)
    df["Determinación normalizada"] = [normalizar_determinacion(t, d, e) for t, d, e in
                                       zip(df["Tipo"], df["Determinación"], estatus)]
    return df
