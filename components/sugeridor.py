"""
Sugeridor de hechos violatorios a partir del resumen de la queja.

Modelo entrenado en machine_learning/prediccion_hecho/entrenar_sugeridor.py
(TF-IDF + regresión logística one-vs-rest; objetivo: Catalogo_Hechos.Inegi).
Para actualizarlo: reentrenar allá y copiar sugeridor.joblib a components/models/.
"""
import re
import unicodedata
from pathlib import Path

import joblib
import streamlit as st

RUTA_MODELO = Path(__file__).parent / "models" / "sugeridor_hechos.joblib"
PROB_MINIMA = 0.15      # sugerencias por debajo de esto no se muestran
MIN_PALABRAS = 4


@st.cache_resource(show_spinner=False)
def _cargar():
    try:
        return joblib.load(RUTA_MODELO)
    except Exception:
        return None


def normalizar(t: str) -> str:
    # Debe ser IDÉNTICA a normalizar() de entrenar_sugeridor.py
    t = str(t or "").lower()
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"\b\d{1,5}/\d{4}(-[a-z])?\b", " ", t)
    t = re.sub(r"inicia(da)? (la )?queja( de oficio)?", " ", t)
    t = re.sub(r"\bmesa [ivx]+\b|\bpor escrito\b|\bhechos\s*:", " ", t)
    t = re.sub(r"\d+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def sugerir(resumen: str):
    """Regresa [(categoria_inegi, probabilidad), ...] ordenado de mayor a menor."""
    d = _cargar()
    texto = normalizar(resumen)
    if d is None or len(texto.split()) < MIN_PALABRAS:
        return []
    try:
        probs = d["modelo"].predict_proba([texto])[0]
    except Exception:
        return []
    orden = probs.argsort()[::-1][: d.get("top_k", 3)]
    return [(d["clases"][i], float(probs[i])) for i in orden if probs[i] >= PROB_MINIMA]


def categoria_de(hecho: str):
    """Categoría INEGI de un 'Hecho' del catálogo de captura (o None)."""
    d = _cargar()
    if d is None or not hecho:
        return None
    return d["mapa_hecho_inegi"].get(str(hecho).strip().lower())


def ordenar_opciones(opciones, sugerencias, por_categoria=2):
    """
    Pone primero los 'Hecho' cuya categoría INEGI fue sugerida: por orden de sugerencia y,
    dentro de cada categoría, los más usados. Solo los `por_categoria` más usados se marcan.
    Regresa (opciones_ordenadas, set_de_opciones_marcadas).
    """
    d = _cargar()
    if not sugerencias or d is None:
        return list(opciones), set()
    frec = d.get("frecuencia_hecho", {})
    rango = {cat: i for i, (cat, _) in enumerate(sugerencias)}
    candidatas = [o for o in opciones if categoria_de(o) in rango]
    candidatas.sort(key=lambda o: (rango[categoria_de(o)], -frec.get(str(o).strip().lower(), 0), o))
    marcadas, usadas = [], {}
    for o in candidatas:
        cat = categoria_de(o)
        if usadas.get(cat, 0) < por_categoria:
            marcadas.append(o)
            usadas[cat] = usadas.get(cat, 0) + 1
    resto = [o for o in opciones if o not in set(marcadas)]
    return marcadas + resto, set(marcadas)


def mostrar(sugerencias):
    """Cuadro con las sugerencias debajo del resumen."""
    if not sugerencias:
        return
    lineas = "\n".join(f"- **{cat}** · {p:.0%}" for cat, p in sugerencias)
    st.info(
        "💡 **Hechos violatorios sugeridos** a partir del resumen "
        "(aparecen marcados con ⭐ en *Hecho Denunciado*, pestaña Autoridad Señalada):\n\n" + lineas
    )
