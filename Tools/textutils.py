"""Tools/textutils.py - Normalizacion de texto compartida (filtros ahora, buscador despues)."""
import re
import unicodedata


def normalize(texto):
    """Minusculas, sin acentos y con todo lo que no sea letra o numero convertido en espacio.
    'ACTA-13608_Feb.2006' -> 'acta 13608 feb 2006'."""
    texto = unicodedata.normalize("NFD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", texto.lower()).split())

STOPWORDS = {
    "a", "al", "algo", "ante", "antes", "como", "con", "contra", "cual", "cuando",
    "de", "del", "desde", "donde", "durante", "e", "el", "ella", "ellos", "en",
    "entre", "era", "es", "esa", "ese", "eso", "esta", "estas", "este", "esto",
    "estos", "fue", "ha", "han", "hasta", "hay", "la", "las", "le", "les", "lo",
    "los", "mas", "me", "mi", "muy", "ni", "no", "nos", "o", "otra", "otro", "para",
    "pero", "por", "porque", "que", "quien", "se", "sea", "si", "sin", "sobre",
    "son", "su", "sus", "tambien", "un", "una", "uno", "unos", "y", "ya",
}


def query_terms(text):
    """Palabras de la busqueda ya normalizadas y sin conectores.
    Si todas eran conectores (ej. "de la"), se devuelven tal cual para no buscar vacio."""
    palabras = normalize(text).split()
    utiles = [p for p in palabras if p not in STOPWORDS]
    return utiles or palabras