"""Buscador web (Flask). Uso: python app.py  ->  http://127.0.0.1:5000"""
from flask import Flask, render_template_string, request

from Tools import db
from Tools.searcher import search

app = Flask(__name__)

PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Buscador de actas - Facultad Interdisciplinaria de Ingeniería</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@300;400;500;600&display=swap" rel="stylesheet">
<style>
  :root { --azul: #0f4c8a; }
  body { font-family: 'Montserrat', sans-serif; color: #333; }
  .topbar { background: #f5f5f5; font-size: .7rem; text-transform: uppercase; padding: .55rem 0; }
  .topbar a { color: #222; text-decoration: none; margin-right: 1rem; font-weight: 500; }
  .marca h1 { font-size: 1.6rem; font-weight: 500; margin: 0; color: #111; }
  .marca p { font-size: 1.05rem; margin: 0; color: #555; }
  .escudo { width: 66px; height: 66px; border-radius: 50%; border: 4px solid var(--azul);
            background: #f2c230; color: var(--azul); display: flex; align-items: center;
            justify-content: center; font-weight: 600; font-size: .8rem; }
  .menu { font-size: .72rem; text-transform: uppercase; text-align: right; color: #333; }
  .menu span { margin-left: 1rem; }
  .banner { background: #444; color: #fff; text-align: center; padding: 2.2rem 1rem;
            text-transform: uppercase; font-weight: 600; font-size: 1.1rem; }
  h2.seccion { color: var(--azul); font-weight: 400; text-transform: uppercase; font-size: 1.7rem;
               border-bottom: 1px solid #ccc; padding-bottom: .4rem; margin: 2rem 0 1.2rem; }
  .btn-azul { background: var(--azul); color: #fff; border-radius: 0; }
  .btn-azul:hover { background: #0a3868; color: #fff; }
  .form-control { border-radius: 0; }
  .tarjeta { background: #fff; border: 1px solid #ddd; border-left: 6px solid var(--azul);
             padding: 1rem 1.2rem; margin-bottom: 1rem; }
  .tarjeta a { color: var(--azul); font-weight: 600; text-decoration: none; }
  .tarjeta a:hover { text-decoration: underline; }
  .badge-pag { background: #777; } .badge-pt { background: var(--azul); }
  footer { background: #f5f5f5; font-size: .75rem; text-align: center; padding: 1.2rem; margin-top: 3rem; color: #666; }
</style></head><body>
<div class="topbar"><div class="container">
  <a href="https://fi-ing.unison.mx/">Inicio</a><a href="https://www.unison.mx/">Unison</a>
  <a href="https://fi-ing.unison.mx/actas/">Actas</a><a href="https://fi-ing.unison.mx/">Contacto</a>
</div></div>
<div class="container py-3"><div class="row align-items-center">
  <div class="col-auto"><div class="escudo">FII</div></div>
  <div class="col marca"><h1>Facultad Interdisciplinaria de Ingeniería</h1><p>Universidad de Sonora</p></div>
  <div class="col-lg-6 menu d-none d-lg-block">
    <span>Facultad</span><span>Oferta educativa</span><span>Alumnos</span><span>Servicios</span><span>Departamentos</span>
  </div>
</div></div>
<div class="banner">Buscador de actas</div>
<div class="container">
  <h2 class="seccion">Buscar en las actas</h2>
  <form class="input-group mb-3" method="get">
    <input class="form-control form-control-lg" name="q" value="{{ q }}" placeholder="Escribe tu búsqueda" autofocus>
    <button class="btn btn-azul px-4">Buscar</button>
  </form>
  {% if q %}<p class="text-muted">{{ resultados|length }} resultado(s) para "{{ q }}"</p>{% endif %}
  {% for r in resultados %}
  <div class="tarjeta">
    <a href="{{ r.url }}" target="_blank">{{ r.nombre }}</a>
    <span class="badge badge-pag">pág. {{ r.pagina }}</span>
    <span class="badge badge-pt">{{ r.puntaje }}%</span>
    <p class="mb-0 mt-2">{{ r.fragmento }}</p>
  </div>
  {% endfor %}
</div>
<footer>Proyecto Sapiens 2.0 · Facultad Interdisciplinaria de Ingeniería · Universidad de Sonora</footer>
</body></html>"""


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    return render_template_string(PAGINA, q=q, resultados=search(q) if q else [])


if __name__ == "__main__":
    db.db_start()
    app.run(debug=True)
