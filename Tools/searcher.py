"""Tools/searcher.py - Busqueda aproximada (Levenshtein) sobre las paginas indexadas.

Criterio de similitud: cada palabra de la consulta se compara contra las palabras de la
pagina con Levenshtein.ratio (0 a 1) y se toma la mejor coincidencia; el puntaje de la
pagina es el promedio. Si la frase completa aparece tal cual, suma un bonus.
Orden: puntaje descendente. Se descartan paginas por debajo de MIN_SCORE.
"""
import Levenshtein

from Tools import db
from Tools.textutils import normalize

MIN_SCORE = 0.8
PHRASE_BONUS = 0.2


def _score(q_words, q_norm, seg_norm, seg_words):
    mejores = []
    for qw in q_words:
        if qw in seg_words:
            mejores.append(1.0)
        else:
            mejores.append(max((Levenshtein.ratio(qw, w) for w in seg_words), default=0.0))
    puntaje = sum(mejores) / len(mejores)
    if puntaje >= MIN_SCORE and q_norm in seg_norm:
        puntaje += PHRASE_BONUS
    return puntaje


def _snippet(q_words, texto, ancho=25):
    """Fragmento del texto original alrededor de la primera palabra que coincide."""
    palabras = texto.split()
    for i, w in enumerate(palabras):
        wn = normalize(w)
        if wn and any(Levenshtein.ratio(q, wn) >= MIN_SCORE for q in q_words):
            ini = max(0, i - ancho)
            return ("... " if ini else "") + " ".join(palabras[ini:i + ancho * 2]) + " ..."
    return " ".join(palabras[:ancho * 2]) + " ..."


def search(consulta, limit=20):
    """Devuelve lista de dicts: doc_id, nombre, url, pagina, puntaje, fragmento."""
    q_norm = normalize(consulta)
    q_words = q_norm.split()
    if not q_words:
        return []
    resultados = []
    for s in db.get_all_segments():
        seg_norm = s["segment_normalized"]
        p = _score(q_words, q_norm, seg_norm, set(seg_norm.split()))
        if p >= MIN_SCORE:
            resultados.append((p, s))
    resultados.sort(key=lambda x: -x[0])
    return [{
        "doc_id": s["doc_id"], "nombre": s["link_text"], "url": s["url"],
        "pagina": s["page_num"], "puntaje": round(min(p, 1.0) * 100),
        "fragmento": _snippet(q_words, s["segment_og"]),
    } for p, s in resultados[:limit]]
