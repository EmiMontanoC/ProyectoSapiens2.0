"""Tools/textutils.py - Normalizacion de texto compartida (filtros ahora, buscador despues)."""
import re
import unicodedata


def normalize(texto):
    """Minusculas, sin acentos y con todo lo que no sea letra o numero convertido en espacio.
    'ACTA-13608_Feb.2006' -> 'acta 13608 feb 2006'."""
    texto = unicodedata.normalize("NFD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", texto.lower()).split())
