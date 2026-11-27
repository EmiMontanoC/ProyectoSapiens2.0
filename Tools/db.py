import os
import sqlite3


def _db_connect():
    db_path = os.path.join(os.path.dirname(__file__), 'Database\\Sapiens.db')
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row  # Enable accessing columns by name
    conn.execute('PRAGMA foreign_keys = ON;')  # Enable foreign key support
    return conn
def db_start():
    conn = _db_connect()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );
        
        CREATE TABLE IF NOT EXISTS doc_data(
            doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_hash TEXT NOT NULL UNIQUE,
            file_hash TEXT NOT NULL UNIQUE,
            file_path TEXT NOT NULL,
            file_name TEXT NOT NULL,
            is_downloaded BOOLEAN NOT NULL DEFAULT 0,
            is_segmentend BOOLEAN NOT NULL DEFAULT 0
        );
        
        CREATE TABLE IF NOT EXISTS doc_index(
            doc_id INTEGER NOT NULL FOREIGN KEY REFERENCES doc_data(doc_id),
            page_num INTEGER NOT NULL,
            segment_normalized TEXT NOT NULL,
            segment_og TEXT NOT NULL,
            PRIMARY KEY (doc_id, page_num)
        );
        
        CREATE TABLE IF NOT EXISTS cached_urls(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL UNIQUE
        );
    ''')
    conn.commit()
    conn.close()


def db_insert_user(username, password_hash):
    conn = _db_connect()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, password_hash))
    conn.commit()
    conn.close()

