
import hashlib
import os
import sqlite3
from contextlib import contextmanager

# La base vive en <raiz del proyecto>/Database/Sapiens.db (coincide con el .gitignore)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_DIR = os.path.join(BASE_DIR, "Database")
DB_PATH = os.path.join(DB_DIR, "Sapiens.db")


def hash_text(texto):
    """SHA-256 de un texto (se usa para url_hash)."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _db_connect():
    os.makedirs(DB_DIR, exist_ok=True)  # sqlite no crea carpetas por si solo
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # permite acceder a columnas por nombre
    conn.execute("PRAGMA foreign_keys = ON;")  # activa llaves foraneas
    return conn


@contextmanager
def _conn():
    """Abre la conexion, hace commit si todo sale bien y siempre la cierra."""
    conn = _db_connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def db_start():
    """Crea las tablas si no existen. Es seguro llamarla en cada arranque."""
    with _conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cached_urls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS doc_data (
                doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,                 -- URL original del PDF
                url_hash TEXT NOT NULL UNIQUE,     -- evita registrar dos veces la misma URL
                link_text TEXT,                    -- texto del enlace = nombre del acta
                file_path TEXT,                    -- ubicacion local (NULL hasta descargar)
                file_name TEXT,
                file_hash TEXT,                    -- hash del contenido (NULL hasta descargar)
                is_downloaded INTEGER NOT NULL DEFAULT 0,
                is_indexed INTEGER NOT NULL DEFAULT 0,
                download_error TEXT,               -- por que fallo la descarga
                extract_error TEXT                 -- por que no se pudo extraer texto
            );

            CREATE TABLE IF NOT EXISTS doc_index (
                doc_id INTEGER NOT NULL REFERENCES doc_data(doc_id) ON DELETE CASCADE,
                page_num INTEGER NOT NULL,
                segment_normalized TEXT NOT NULL,
                segment_og TEXT NOT NULL,
                PRIMARY KEY (doc_id, page_num)
            );
        """)


# ----------------------------------------------------------------- usuarios
def db_insert_user(username, password_hash):
    with _conn() as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, password_hash),
        )


# --------------------------------------------------------------------- URLs
def add_source_url(url):
    """Registra una URL a escanear. Devuelve True si era nueva."""
    with _conn() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO cached_urls (url) VALUES (?)", (url.strip(),))
        return cur.rowcount == 1


def list_source_urls():
    with _conn() as conn:
        return [r["url"] for r in conn.execute("SELECT url FROM cached_urls ORDER BY id")]


# ---------------------------------------------------------------- documentos
def register_document(url, link_text):
    """
    Registra un PDF encontrado por el crawler. Si la URL ya estaba registrada
    no hace nada (asi no hay duplicados al repetir el proceso).
    Devuelve True si era nuevo.
    """
    with _conn() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO doc_data (url, url_hash, link_text) VALUES (?, ?, ?)",
            (url, hash_text(url), (link_text or "").strip()),
        )
        return cur.rowcount == 1


def get_pending_downloads():
    """Documentos registrados que aun no se han descargado."""
    with _conn() as conn:
        return conn.execute("SELECT * FROM doc_data WHERE is_downloaded = 0").fetchall()


def mark_downloaded(doc_id, file_path, file_hash):
    with _conn() as conn:
        conn.execute(
            """UPDATE doc_data
               SET file_path = ?, file_name = ?, file_hash = ?,
                   is_downloaded = 1, download_error = NULL
               WHERE doc_id = ?""",
            (file_path, os.path.basename(file_path), file_hash, doc_id),
        )


def mark_download_error(doc_id, mensaje):
    with _conn() as conn:
        conn.execute("UPDATE doc_data SET download_error = ? WHERE doc_id = ?", (mensaje, doc_id))


def get_pending_index():
    """Documentos descargados que aun no se indexan (y no fallaron al extraer)."""
    with _conn() as conn:
        return conn.execute(
            "SELECT * FROM doc_data WHERE is_downloaded = 1 AND is_indexed = 0 AND extract_error IS NULL"
        ).fetchall()


def get_files_to_verify():
    """Documentos marcados como descargados, para comprobar que el archivo siga existiendo."""
    with _conn() as conn:
        return conn.execute("SELECT doc_id, file_path FROM doc_data WHERE is_downloaded = 1").fetchall()


def reset_download(doc_id):
    """Si el archivo ya no esta en disco, lo marca para volver a descargarlo."""
    with _conn() as conn:
        conn.execute(
            "UPDATE doc_data SET is_downloaded = 0, is_indexed = 0, file_path = NULL, file_hash = NULL "
            "WHERE doc_id = ?",
            (doc_id,),
        )
        conn.execute("DELETE FROM doc_index WHERE doc_id = ?", (doc_id,))


# ------------------------------------------------------------------- indice
def save_pages(doc_id, pages):
    """
    Guarda el texto de un documento. `pages` es una lista de
    (page_num, texto_normalizado, texto_original). Marca el documento como indexado.
    """
    with _conn() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO doc_index (doc_id, page_num, segment_normalized, segment_og) "
            "VALUES (?, ?, ?, ?)",
            [(doc_id, n, norm, og) for n, norm, og in pages],
        )
        conn.execute(
            "UPDATE doc_data SET is_indexed = 1, extract_error = NULL WHERE doc_id = ?", (doc_id,)
        )


def mark_extract_error(doc_id, mensaje):
    """Para reportar los PDFs de los que no se pudo extraer texto."""
    with _conn() as conn:
        conn.execute("UPDATE doc_data SET extract_error = ? WHERE doc_id = ?", (mensaje, doc_id))


def get_extract_errors():
    with _conn() as conn:
        return conn.execute(
            "SELECT doc_id, link_text, url, extract_error FROM doc_data WHERE extract_error IS NOT NULL"
        ).fetchall()


def get_all_segments():
    """Todos los fragmentos indexados con los datos que necesita el buscador."""
    with _conn() as conn:
        return conn.execute(
            """SELECT d.doc_id, d.link_text, d.url, i.page_num,
                      i.segment_normalized, i.segment_og
               FROM doc_index i JOIN doc_data d ON d.doc_id = i.doc_id"""
        ).fetchall()


def find_path_by_hash(file_hash):
    """Ruta local de un archivo ya descargado con ese mismo contenido (o None)."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT file_path FROM doc_data WHERE file_hash = ? AND is_downloaded = 1 LIMIT 1",
            (file_hash,),
        ).fetchone()
        return row["file_path"] if row else None


def get_status_counts():
    """Resumen para el comando `status`."""
    with _conn() as conn:
        r = conn.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(is_downloaded), 0) AS descargados,
                      COALESCE(SUM(is_indexed), 0) AS indexados,
                      COALESCE(SUM(download_error IS NOT NULL AND is_downloaded = 0), 0) AS con_error_descarga,
                      COALESCE(SUM(extract_error IS NOT NULL), 0) AS con_error_extraccion
               FROM doc_data"""
        ).fetchone()
        return dict(r)


def get_all_documents():
    """Todas las fichas registradas (para filtrar por nombre antes de descargar)."""
    with _conn() as conn:
        return conn.execute(
            "SELECT doc_id, url, link_text, file_path, is_downloaded, download_error "
            "FROM doc_data ORDER BY doc_id"
        ).fetchall()
