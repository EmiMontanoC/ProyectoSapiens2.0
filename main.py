"""
main.py - Interfaz web (Flask) del buscador de actas.

Rutas:
    /          lista de documentos indexados            (templates/index.html)
    /search    buscador: parametros GET "q" y "range"   (templates/search.html)

Se ejecuta desde la raiz del proyecto (donde estan sapiens.py y la carpeta Tools):
    python main.py
"""
from flask import Flask, render_template, request

from Tools import db
# Se importa con otro nombre para no chocar con la funcion de ruta `search` de abajo.
# Cambia "search" por el nombre real de tu archivo del buscador en Tools/.
from Tools import search as buscador

app = Flask(__name__)  # busca templates/ y static/ junto a este archivo

RANGE_OPTIONS = (10, 25, 50, 75, 100)  # valores permitidos de "range" = maximo de documentos
DEFAULT_RANGE = 10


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


def _to_template_results(resultados):
    """Convierte la salida de search.search al formato que espera search.html."""
    salida = []
    for r in resultados:
        salida.append({
            "name": r["doc_name"],
            "url": r["doc_url"],
            "paragraphs": [
                {
                    "text": f["text"],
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
        results = _to_template_results(found)

    return render_template("search.html", query=query,
                           range_value=range_value, results=results)


if __name__ == "__main__":
    db.db_start()  # crea las tablas si es la primera vez
    app.run(debug=True)