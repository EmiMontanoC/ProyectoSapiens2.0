"""
main.py - Interfaz web (Flask) del buscador de actas.

Rutas:
    /          lista de documentos indexados            (templates/index.html)
    /search    buscador: parametros GET "q" y "range"   (templates/search.html)

Se ejecuta desde la raiz del proyecto (donde estan sapiens.py y la carpeta Tools):
    python main.py
"""
import re

import Levenshtein as lev
from flask import Flask, render_template, request
from markupsafe import Markup, escape

from Tools import db
# Se importa con otro nombre para no chocar con la funcion de ruta `search` de abajo.
# Cambia "search" por el nombre real de tu archivo del buscador en Tools/.
from Tools import search as buscador
from Tools.textutils import normalize, query_terms

app = Flask(__name__)  # busca templates/ y static/ junto a este archivo
db.db_start()  # crea las tablas si es la primera vez

RANGE_OPTIONS = (10, 25, 50, 75, 100)  # valores permitidos de "range" = maximo de documentos
DEFAULT_RANGE = 10

WORD_RE = re.compile(r"\w+")
HIGHLIGHT_THRESHOLD = 0.80  # misma similitud minima que usa el buscador para palabras
SNIPPET_CHARS = 600         # largo maximo del texto que se muestra por fragmento


def _indexed_documents():
    """Documentos que ya tienen texto indexado, con el formato que espera index.html."""
    with db._conn() as conn:
        rows = conn.execute(
            """SELECT d.doc_id, d.link_text, d.url, MAX(i.page_num) AS pages
               FROM doc_data d JOIN doc_index i ON i.doc_id = d.doc_id
               GROUP BY d.doc_id
               ORDER BY d.link_text"""
        ).fetchall()
    return [
        {"name": r["link_text"] or r["url"], "page_count": r["pages"], "url": r["url"]}
        for r in rows
    ]


def _highlight(text, query_words):
    """
    Devuelve el texto (recortado a ~SNIPPET_CHARS) con <mark> en las palabras
    parecidas a las de la busqueda. Todo se escapa, asi que es seguro mostrarlo como HTML.
    """
    cache = {}  # palabra normalizada -> si coincide (evita repetir calculos)

    def coincide(palabra):
        if palabra not in cache:
            cache[palabra] = any(
                abs(len(palabra) - len(q)) <= 2 and lev.ratio(palabra, q) >= HIGHLIGHT_THRESHOLD
                for q in query_words
            )
        return cache[palabra]

    spans = []
    for m in WORD_RE.finditer(text):
        palabra = normalize(m.group())
        if palabra and coincide(palabra):
            spans.append((m.start(), m.end()))

    # Ventana de texto: si es larga, se centra cerca de la primera coincidencia
    start, end = 0, len(text)
    if len(text) > SNIPPET_CHARS:
        primera = spans[0][0] if spans else 0
        start = max(0, primera - SNIPPET_CHARS // 4)
        end = min(len(text), start + SNIPPET_CHARS)

    partes = []
    if start > 0:
        partes.append(Markup("… "))
    pos = start
    for s, e in spans:
        if s < start or e > end:
            continue
        partes.append(escape(text[pos:s]))
        partes.append(Markup("<mark>") + escape(text[s:e]) + Markup("</mark>"))
        pos = e
    partes.append(escape(text[pos:end]))
    if end < len(text):
        partes.append(Markup(" …"))
    return Markup("").join(partes)


def _to_template_results(resultados, query_words):
    """Convierte la salida de search.search al formato que espera search.html."""
    salida = []
    for r in resultados:
        salida.append({
            "name": r["doc_name"],
            "url": r["doc_url"],
            "overall_score": f"{r['overall_score'] * 100:.0f}%",
            "paragraphs": [
                {
                    "text": _highlight(f["text"], query_words),
                    "score": f"{f['score'] * 100:.0f}%",
                    "page": f["page_num"],
                    "page_url": f"{r['doc_url']}#page={f['page_num']}",
                }
                for f in r["fragments"]
            ],
        })
    return salida


@app.route("/")
def index():
    return render_template("index.html", documents=_indexed_documents())


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    try:
        range_value = int(request.args.get("range", DEFAULT_RANGE))
    except ValueError:
        range_value = DEFAULT_RANGE
    if range_value not in RANGE_OPTIONS:
        range_value = DEFAULT_RANGE

    results = []
    if query:
        found = buscador.search(query, top_n=range_value)
        results = _to_template_results(found, query_terms(query))

    return render_template("search.html", query=query,
                           range_value=range_value, results=results)


if __name__ == "__main__":
    app.run(debug=True)