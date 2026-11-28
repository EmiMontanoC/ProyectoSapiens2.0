"""
Tools/threadedScrapper.py - Crawler que recorre un sitio y localiza PDFs.

PROPOSITO
    Dada una URL inicial, sigue los enlaces (incluidas las paginas intermedias)
    hasta encontrar documentos PDF. Devuelve un diccionario
        { url_del_pdf: texto_del_enlace }
    donde el texto del enlace es el nombre con el que el acta aparece publicada.

    Control de que paginas se siguen (solo se siguen enlaces del mismo dominio):
      * follow_pattern: expresion regular que se prueba contra "texto del enlace + URL".
                        Sirve cuando las paginas de actas no cuelgan de una misma ruta.
      * path_prefix   : rutas permitidas. Si no se da ni follow_pattern ni path_prefix,
                        se usa la ruta de la URL inicial (ej. /actas/).
      * max_depth     : saltos de enlace permitidos desde la URL inicial.
      * max_pages     : maximo de paginas HTML a visitar.
      * Nunca visita dos veces la misma URL, asi que no hay ciclos.

    Cortesia con el sitio:
      * delay: pausa minima GLOBAL entre solicitudes (aunque haya varios hilos).

    Limpieza de resultados:
      * Los PDFs que aparecen en la mayoria de las paginas visitadas (menús laterales,
        avisos fijos) se descartan: no son contenido propio de cada pagina.
        Se controla con boilerplate_ratio (1.1 lo desactiva).

    Los errores de conexion o enlaces rotos se reportan y el recorrido continua.
"""
import os
import queue
import re
import threading
import time
from urllib.parse import unquote, urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, SoupStrainer

HEADERS = {"User-Agent": "Mozilla/5.0 (proyecto escolar UNISON)"}

# Extensiones que sabemos que no son paginas: ni se piden
SKIP_EXT = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico", ".zip", ".rar",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".mp3", ".mp4", ".avi",
    ".css", ".js",
)
# Partes de URL que nunca vale la pena visitar
SKIP_PARTS = ("wp-login", "wp-admin", "xmlrpc", "/feed")

# Etiquetas donde puede aparecer un enlace o un PDF incrustado
_TAGS = ["a", "iframe", "embed", "object"]

MIN_PAGES_FOR_FILTER = 5  # con menos paginas no se puede saber que es "fijo"


class _RateLimiter:
    """Garantiza una pausa minima entre solicitudes, sin importar cuantos hilos haya."""

    def __init__(self, delay):
        self.delay = delay
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self):
        with self._lock:
            now = time.monotonic()
            espera = max(0.0, self._next - now)
            self._next = max(now, self._next) + self.delay
        if espera:
            time.sleep(espera)


def _host(url):
    return urlparse(url).netloc.lower().removeprefix("www.")


def _is_pdf_url(url):
    # Se mira solo la ruta, asi "archivo.PDF?v=2" tambien cuenta
    return urlparse(url).path.lower().endswith(".pdf")


def _good_text(texto):
    """True si el texto tiene al menos una letra o numero (descarta '.' o vacio)."""
    return bool(texto and re.search(r"\w", texto))


def _link_text(a):
    """Texto visible del enlace; si esta vacio usa title o el alt de una imagen."""
    texto = a.get_text(" ", strip=True)
    if not _good_text(texto):
        texto = a.get("title", "")
    if not _good_text(texto):
        img = a.find("img", alt=True)
        texto = img["alt"] if img else ""
    return " ".join(texto.split())


def _extract_links(content, base_url):
    """
    Lista de (url_absoluta, texto, tipo). tipo = "a" para enlaces normales y
    "embed" para iframe/embed/object (solo se usan para detectar PDFs incrustados).
    """
    soup = BeautifulSoup(content, "html.parser", parse_only=SoupStrainer(_TAGS))
    enlaces = []
    for tag in soup.find_all(_TAGS):
        if tag.name == "a":
            raw = tag.get("href")
        elif tag.name == "object":
            raw = tag.get("data")
        else:
            raw = tag.get("src")
        if not raw:
            continue
        url = urldefrag(urljoin(base_url, raw.strip()))[0]
        if urlparse(url).scheme not in ("http", "https"):
            continue
        if tag.name == "a":
            enlaces.append((url, _link_text(tag), "a"))
        else:
            enlaces.append((url, " ".join((tag.get("title") or "").split()), "embed"))
    return enlaces


def _fetch(url, session, limiter):
    """
    Pide la URL. Devuelve (tipo, dato):
      ("html", bytes) | ("pdf", None) | ("other", None) | ("error", mensaje)
    Se revisa el Content-Type antes de leer el cuerpo, asi no se bajan archivos pesados.
    """
    limiter.wait()
    try:
        with session.get(url, timeout=15, stream=True) as resp:
            resp.raise_for_status()
            ctype = resp.headers.get("Content-Type", "").lower()
            if "application/pdf" in ctype:
                return "pdf", None
            if "text/html" not in ctype:
                return "other", None
            return "html", resp.content
    except requests.RequestException as e:
        return "error", str(e)


def webCrawl(initial_url, max_pages=100, max_depth=3, workers=3, delay=1.0,
             path_prefix=None, follow_pattern=None, boilerplate_ratio=0.5,
             verbose=True):
    """
    Recorre el sitio en anchura (BFS) con varios hilos y devuelve
    { url_del_pdf: texto_del_enlace }.
    """
    regex = re.compile(follow_pattern, re.IGNORECASE) if follow_pattern else None
    if path_prefix is None and regex is None:
        path_prefix = urlparse(initial_url).path or "/"
    if path_prefix is None:
        prefixes = []
    elif isinstance(path_prefix, str):
        prefixes = [path_prefix]
    else:
        prefixes = list(path_prefix)
    host = _host(initial_url)

    def in_scope(url, texto):
        p = urlparse(url)
        if _host(url) != host or p.path.lower().endswith(SKIP_EXT):
            return False
        if any(parte in url.lower() for parte in SKIP_PARTS):
            return False
        if regex and regex.search(f"{texto} {url}"):
            return True
        return any(p.path.startswith(pref) for pref in prefixes)

    pdfs = {}             # url -> texto del enlace
    pdf_sources = {}      # url -> paginas donde aparecio
    scheduled = {initial_url}   # paginas ya programadas (evita ciclos y repetidos)
    stats = {"pages_ok": 0}
    lock = threading.Lock()
    limiter = _RateLimiter(delay)
    tasks = queue.Queue()
    tasks.put((initial_url, 0, "", ""))

    def add_pdf(url, texto, source):
        # Debe llamarse con el lock tomado. Conserva el primer texto util.
        if url not in pdfs or (not _good_text(pdfs[url]) and _good_text(texto)):
            pdfs[url] = texto
        pdf_sources.setdefault(url, set()).add(source)

    def log(msg):
        if verbose:
            print(msg, flush=True)

    with requests.Session() as session:
        session.headers.update(HEADERS)

        def worker():
            while True:
                url, depth, texto, parent = tasks.get()
                try:
                    tipo, dato = _fetch(url, session, limiter)
                    if tipo == "error":
                        log(f"[ERROR ] {url} -> {dato}")
                    elif tipo == "pdf":
                        with lock:
                            add_pdf(url, texto, parent)
                        log(f"[PDF   ] {texto!r} -> {url}")
                    elif tipo == "html":
                        with lock:
                            stats["pages_ok"] += 1
                        log(f"[PAGINA] (nivel {depth}) {url}")
                        for link, ltext, kind in _extract_links(dato, url):
                            with lock:
                                if _is_pdf_url(link):
                                    add_pdf(link, ltext, url)
                                    continue
                                # Solo los enlaces normales llevan a otras paginas,
                                # y solo si aun hay profundidad disponible
                                if kind != "a" or depth >= max_depth:
                                    continue
                                if link in scheduled or len(scheduled) >= max_pages:
                                    continue
                                if not in_scope(link, ltext):
                                    continue
                                scheduled.add(link)
                            tasks.put((link, depth + 1, ltext, url))
                except Exception as e:  # un fallo inesperado no debe matar el hilo
                    log(f"[ERROR ] {url} -> {type(e).__name__}: {e}")
                finally:
                    tasks.task_done()

        for _ in range(workers):
            threading.Thread(target=worker, daemon=True).start()
        tasks.join()

    # Descartar PDFs "fijos" (aparecen en casi todas las paginas: menus, avisos)
    descartados = 0
    pages_ok = stats["pages_ok"]
    if pages_ok >= MIN_PAGES_FOR_FILTER:
        for u in list(pdfs):
            if len(pdf_sources[u]) / pages_ok >= boilerplate_ratio:
                del pdfs[u]
                descartados += 1

    # Si un enlace no tenia texto util, usar el nombre del archivo
    for u, t in pdfs.items():
        if not _good_text(t):
            pdfs[u] = os.path.splitext(os.path.basename(unquote(urlparse(u).path)))[0]

    log(f"\nPaginas visitadas: {pages_ok} | PDFs encontrados: {len(pdfs)}"
        f" | PDFs fijos descartados: {descartados}")
    return dict(sorted(pdfs.items()))
