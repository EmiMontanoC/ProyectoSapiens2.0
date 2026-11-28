"""
Tools/downloader.py - Conecta el crawler con la base de datos y descarga los PDFs.

Flujo:
    scan_sources()      URLs guardadas -> webCrawl -> registra cada PDF en doc_data
    verify_files()      si un archivo "descargado" ya no esta en disco, se marca pendiente
    download_pending()  descarga solo los PDFs que aun no estan en disco

Garantias:
    * Repetir el proceso no duplica registros (URL unica) ni descarga lo ya descargado.
    * Dos documentos distintos con el mismo nombre de archivo no se sobrescriben
      (el segundo se guarda como nombre_2.pdf, nombre_3.pdf, ...).
    * Si dos URLs entregan exactamente el mismo contenido, se reutiliza el archivo.
    * Un fallo de red o un archivo que no es PDF se guarda como error y se continua.
"""
import hashlib
import os
import re
import time
from urllib.parse import unquote, urlparse

import requests

from Tools import db
from Tools.textutils import normalize
from Tools.threadedScrapper import HEADERS, webCrawl

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(BASE_DIR, "Documents")

# Patron por defecto para seguir paginas de actas en el sitio de la facultad
DEFAULT_FOLLOW = r"\bactas?\b|acuerdos[- ]de[- ]sesion|historial[- ]de[- ]acuerdos"


# ------------------------------------------------------------------- escaneo
def scan_sources(follow=DEFAULT_FOLLOW, depth=2, max_pages=100, delay=1.0, verbose=True):
    """
    Recorre cada URL guardada y registra en la base los PDFs que encuentre.
    Devuelve (pdfs_encontrados, pdfs_nuevos).
    """
    urls = db.list_source_urls()
    if not urls:
        print("No hay URLs guardadas. Agrega una con:  python sapiens.py add-url <URL>")
        return 0, 0

    encontrados = nuevos = 0
    for url in urls:
        print(f"\n>>> Escaneando {url}")
        try:
            # Se permite el patron --follow Y la ruta de la URL inicial,
            # asi una URL nueva de otro sitio tambien se recorre razonablemente.
            pdfs = webCrawl(url, max_pages=max_pages, max_depth=depth, delay=delay,
                            path_prefix=[urlparse(url).path or "/"],
                            follow_pattern=follow, verbose=verbose)
        except Exception as e:  # un sitio caido no debe detener los demas
            print(f"[ERROR ] no se pudo escanear {url}: {type(e).__name__}: {e}")
            continue
        for pdf_url, texto in pdfs.items():
            encontrados += 1
            if db.register_document(pdf_url, texto):
                nuevos += 1
    print(f"\nPDFs encontrados: {encontrados} | nuevos en la base: {nuevos}")
    return encontrados, nuevos


# ------------------------------------------------------------- verificacion
def verify_files():
    """Marca como pendientes los documentos cuyo archivo ya no existe en disco."""
    faltantes = 0
    for row in db.get_files_to_verify():
        if not row["file_path"] or not os.path.isfile(_abs(row["file_path"])):
            db.reset_download(row["doc_id"])
            faltantes += 1
    if faltantes:
        print(f"Archivos faltantes en disco (se descargaran de nuevo): {faltantes}")
    return faltantes


# ----------------------------------------------------------------- seleccion
def select_documents(filtro=None, ids=None):
    """
    Elige fichas YA registradas, sin descargar nada.
      filtro: texto; deben aparecer TODAS sus palabras en el nombre del acta o del archivo
              (sin importar mayusculas ni acentos). Ej: "acta 140", "2006 mayo".
      ids:    lista de doc_id exactos.
    """
    docs = db.get_all_documents()
    if ids:
        docs = [d for d in docs if d["doc_id"] in set(ids)]
    if filtro:
        palabras = normalize(filtro).split()
        def coincide(d):
            nombre_archivo = os.path.basename(unquote(urlparse(d["url"]).path))
            texto = normalize(f"{d['link_text']} {nombre_archivo}")
            return all(p in texto for p in palabras)
        docs = [d for d in docs if coincide(d)]
    return docs


# ----------------------------------------------------------------- descarga
def _abs(path):
    """Las rutas se guardan relativas al proyecto para que funcionen en cualquier PC.
    Acepta tanto 'Documents/a.pdf' como 'Documents\\a.pdf' (bases creadas en Windows)."""
    path = path.replace("\\", "/")
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, *path.split("/"))


def _safe_filename(url):
    nombre = os.path.basename(unquote(urlparse(url).path)) or "documento.pdf"
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nombre).strip(" .")
    if not nombre.lower().endswith(".pdf"):
        nombre += ".pdf"
    return nombre


def _unique_path(carpeta, nombre):
    """Si ya existe un archivo con ese nombre, agrega _2, _3... en vez de sobrescribir."""
    base, ext = os.path.splitext(nombre)
    ruta = os.path.join(carpeta, nombre)
    n = 2
    while os.path.exists(ruta):
        ruta = os.path.join(carpeta, f"{base}_{n}{ext}")
        n += 1
    return ruta


def _download_one(url, session, carpeta):
    """
    Descarga una URL a un archivo temporal, valida que sea PDF y lo coloca con nombre unico.
    Devuelve (ruta_relativa, sha256). Lanza una excepcion con mensaje claro si falla.
    """
    tmp = os.path.join(carpeta, f".descarga_{os.getpid()}.part")
    sha = hashlib.sha256()
    primer = b""
    try:
        with session.get(url, timeout=30, stream=True) as resp:
            resp.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in resp.iter_content(65536):
                    if not primer:
                        primer = chunk[:5]
                    sha.update(chunk)
                    f.write(chunk)
        if not primer.startswith(b"%PDF"):
            raise ValueError("el archivo descargado no es un PDF valido")

        hash_hex = sha.hexdigest()
        existente = db.find_path_by_hash(hash_hex)
        if existente and os.path.isfile(_abs(existente)):
            os.remove(tmp)  # mismo contenido que otro documento: se reutiliza
            return existente, hash_hex

        destino = _unique_path(carpeta, _safe_filename(url))
        os.replace(tmp, destino)
        return os.path.relpath(destino, BASE_DIR).replace(os.sep, "/"), hash_hex
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def download_pending(delay=1.0, carpeta=DOCS_DIR, limit=None, docs=None):
    """Descarga solo los documentos pendientes (maximo `limit` si se indica).
    Si se pasa `docs` (fichas elegidas con select_documents) se limita a esas.
    Devuelve (descargados, fallidos)."""
    os.makedirs(carpeta, exist_ok=True)
    if docs is None:
        pendientes = db.get_pending_downloads()
    else:
        pendientes = [d for d in docs if not d["is_downloaded"]]
    if not pendientes:
        print("No hay documentos pendientes de descarga.")
        return 0, 0
    if limit:
        pendientes = pendientes[:limit]

    print(f"Documentos por descargar: {len(pendientes)}")
    ok = fallos = 0
    with requests.Session() as session:
        session.headers.update(HEADERS)
        for i, doc in enumerate(pendientes, 1):
            try:
                ruta, hash_hex = _download_one(doc["url"], session, carpeta)
                db.mark_downloaded(doc["doc_id"], ruta, hash_hex)
                ok += 1
                print(f"[{i}/{len(pendientes)}] OK    {doc['link_text']} -> {ruta}")
            except Exception as e:  # red, 404, no-PDF, disco... se registra y se sigue
                fallos += 1
                db.mark_download_error(doc["doc_id"], f"{type(e).__name__}: {e}")
                print(f"[{i}/{len(pendientes)}] ERROR {doc['link_text']} -> {e}")
            time.sleep(delay)  # pausa razonable entre descargas
    print(f"\nDescargados: {ok} | Fallidos: {fallos}")
    return ok, fallos
