import hashlib
import os
import sqlite3
from contextlib import contextmanager

# La base vive en <raiz del proyecto>/Database/Sapiens.db (coincide con el .gitignore)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_DIR = os.path.join(BASE_DIR, "Database")
DB_PATH = os.path.join(DB_DIR, "Sapiens.db")
DEFAULT_URL = "https://fi-ing.unison.mx/actas/"
# SQLite (builds viejos) limita a 999 variables por consulta
_CHUNK = 900


def hash_text(texto):
    """SHA-256 de un texto (se usa para url_hash)."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _db_connect():
    os.makedirs(DB_DIR, exist_ok=True)  # sqlite no crea carpetas por si solo
    conn = sqlite3.connect(DB_PATH, timeout=30)  # espera si otro proceso escribe
    conn.row_factory = sqlite3.Row  # permite acceder a columnas por nombre
    conn.execute("PRAGMA foreign_keys = ON;")  # activa llaves foraneas
    conn.execute("PRAGMA journal_mode = WAL;")  # lectores y escritor no se bloquean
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


def _check_schema(conn):
    """Falla con un mensaje claro si la base es de una version vieja del esquema."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(doc_index)")]
    if cols and "f_id" not in cols:
        raise RuntimeError(
            "Sapiens.db tiene un esquema viejo (doc_index sin f_id). "
            "Borra Database/Sapiens.db y vuelve a correr el proceso."
        )


def db_start():
    """Crea las tablas si no existen. Es seguro llamarla en cada arranque."""
    with _conn() as conn:
        _check_schema(conn)

        # Si cached_urls no existe todavia, la base es nueva
        es_nueva = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cached_urls'"
        ).fetchone() is None

        conn.executescript("""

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
                f_id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id INTEGER NOT NULL REFERENCES doc_data(doc_id) ON DELETE CASCADE,
                page_num INTEGER NOT NULL,
                segment_normalized TEXT NOT NULL,
                segment_og TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reversed_index (
                key_word TEXT NOT NULL,
                f_id INTEGER NOT NULL REFERENCES doc_index(f_id) ON DELETE CASCADE,
                PRIMARY KEY (key_word, f_id)
            );

            -- Sin estos indices, cada DELETE/cascade recorre la tabla completa
            CREATE INDEX IF NOT EXISTS idx_rindex_fid ON reversed_index(f_id);
            CREATE INDEX IF NOT EXISTS idx_docindex_doc ON doc_index(doc_id);
            CREATE INDEX IF NOT EXISTS idx_docdata_hash ON doc_data(file_hash);
        """
        )

        if es_nueva:  # solo la primera vez, para que remove-url no se deshaga solo
            conn.execute("INSERT OR IGNORE INTO cached_urls (url) VALUES (?)", (DEFAULT_URL,))

# ----------------------------------------------------------- indice invertido
def add_rindex_entries(pairs):
    """Inserta muchas entradas de golpe. pairs: iterable de (key_word, f_id)."""
    with _conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO reversed_index (key_word, f_id) VALUES (?, ?)",
            pairs,
        )


def add_rindex_entry(key_word, f_id):
    """Agrega una sola entrada (preferir add_rindex_entries para volumen)."""
    add_rindex_entries([(key_word, f_id)])


def rindex_match_f(query):
    """Devuelve la lista de f_id (enteros) para una palabra clave."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT f_id FROM reversed_index WHERE key_word = ?",
            (query,),
        ).fetchall()
        return [row["f_id"] for row in rows]


def rindex_vocab():
    """Devuelve la lista de todas las palabras indexadas (para el buscador)."""
    with _conn() as conn:
        return [r["key_word"] for r in conn.execute("SELECT DISTINCT key_word FROM reversed_index")]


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
    url = url.strip()  # misma normalizacion que add_source_url
    with _conn() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO doc_data (url, url_hash, link_text) VALUES (?, ?, ?)",
            (url, hash_text(url), (link_text or "").strip()),
        )
        return cur.rowcount == 1


def get_pending_downloads(retry_errors=True):
    """
    Documentos registrados que aun no se han descargado.
    Con retry_errors=False se omiten los que ya fallaron (enlaces muertos).
    """
    sql = "SELECT * FROM doc_data WHERE is_downloaded = 0"
    if not retry_errors:
        sql += " AND download_error IS NULL"
    with _conn() as conn:
        return conn.execute(sql).fetchall()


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


def _clear_doc_index(conn, doc_id):
    """Borra las palabras clave (reversed_index) Y los fragmentos (doc_index) de un documento."""
    conn.execute(
        "DELETE FROM reversed_index WHERE f_id IN (SELECT f_id FROM doc_index WHERE doc_id = ?)",
        (doc_id,),
    )
    conn.execute("DELETE FROM doc_index WHERE doc_id = ?", (doc_id,))


def reset_download(doc_id):
    """Si el archivo ya no esta en disco, lo marca para volver a descargarlo."""
    with _conn() as conn:
        _clear_doc_index(conn, doc_id)  # fragmentos + palabras clave
        conn.execute(
            """UPDATE doc_data
               SET is_downloaded = 0, is_indexed = 0,
                   file_path = NULL, file_name = NULL, file_hash = NULL,
                   download_error = NULL, extract_error = NULL
               WHERE doc_id = ?""",
            (doc_id,),
        )


# ------------------------------------------------------------------- indice
def save_pages(doc_id, pages, tokenize=str.split):
    """
    Guarda el texto de un documento Y construye su indice invertido en la
    misma transaccion, asi is_indexed=1 siempre significa "ya se puede buscar".

    pages:    lista de (page_num, texto_normalizado, texto_original)
    tokenize: como separar el texto en palabras. Por defecto str.split (separa por
              espacios); debe ser igual a como se separa en el buscador.
    """
    with _conn() as conn:
        _clear_doc_index(conn, doc_id)  # borra fragmentos + palabras clave viejas
        rindex = []
        for n, norm, og in pages:
            cur = conn.execute(
                "INSERT INTO doc_index (doc_id, page_num, segment_normalized, segment_og) "
                "VALUES (?, ?, ?, ?)",
                (doc_id, n, norm, og),
            )
            f_id = cur.lastrowid
            rindex.extend((w, f_id) for w in set(tokenize(norm)))
        conn.executemany(
            "INSERT OR IGNORE INTO reversed_index (key_word, f_id) VALUES (?, ?)", rindex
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
            """SELECT i.f_id, d.doc_id, d.link_text, d.url, i.page_num,
                      i.segment_normalized, i.segment_og
               FROM doc_index i JOIN doc_data d ON d.doc_id = i.doc_id"""
        ).fetchall()


def get_all_fragments():
    """(f_id, segment_normalized) de todos los fragmentos."""
    with _conn() as conn:
        return conn.execute(
            "SELECT i.f_id, i.segment_normalized FROM doc_index AS i"
        ).fetchall()


def get_fragment(f_id):
    """Texto normalizado de un fragmento (o None)."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT i.segment_normalized FROM doc_index AS i WHERE i.f_id = ?", (f_id,)
        ).fetchone()
        return row["segment_normalized"] if row else None


def get_fragments_by_ids(f_ids):
    """Datos para mostrar resultados. No conserva el orden."""
    f_ids = list(f_ids)
    if not f_ids:
        return []
    marks = ",".join("?" * len(f_ids))
    with _conn() as conn:
        return conn.execute(
            f"""SELECT i.f_id, d.doc_id, d.link_text, d.url, i.page_num, i.segment_og
                FROM doc_index i JOIN doc_data d ON d.doc_id = i.doc_id
                WHERE i.f_id IN ({marks})""",
            f_ids,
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