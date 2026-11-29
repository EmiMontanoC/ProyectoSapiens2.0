"""
Tools/indexer.py - Extrae el texto de los PDFs descargados y lo guarda en la base.

Por cada PDF descargado que aun no este indexado:
    1. Abre el archivo con pypdf y extrae el texto pagina por pagina.
    2. Guarda en doc_index una fila por pagina con:
         segment_og         texto original (para mostrarlo en los resultados)
         segment_normalized texto normalizado (minusculas, sin acentos; para comparar)
    3. Marca el documento como indexado.

Garantias:
    * Solo procesa documentos nuevos: repetir el comando no duplica ni reprocesa.
    * Un PDF danado, protegido o escaneado (sin texto) NO detiene el proceso:
      se guarda el motivo en extract_error y se reporta al final.
    * Las paginas sin texto se omiten; el numero de pagina que se guarda es el real.
    * Una vez indexado, el buscador solo lee la base: no necesita volver a abrir los PDFs.
"""
import os

from pypdf import PdfReader

from Tools import db
from Tools.downloader import _abs
from Tools.textutils import normalize
from collections import defaultdict

MIN_CHARS = 20  # un documento con menos texto que esto en total se considera "sin texto"


def extract_pages(ruta):
    """Devuelve [(numero_de_pagina, texto)] solo de las paginas que tienen texto."""
    reader = PdfReader(ruta)
    if reader.is_encrypted:
        # Muchos PDFs "protegidos" solo tienen contrasena de propietario (se abren con "")
        if not reader.decrypt(""):
            raise ValueError("PDF protegido con contrasena")
    paginas = []
    for num, pagina in enumerate(reader.pages, 1):
        try:
            texto = pagina.extract_text() or ""
        except Exception:  # una pagina rara no debe tirar todo el documento
            texto = ""
        texto = " ".join(texto.split())
        if texto:
            paginas.append((num, texto))
    return paginas


def index_pending(limit=None):
    """Indexa los documentos descargados pendientes. Devuelve (indexados, con_error)."""
    pendientes = db.get_pending_index()
    if not pendientes:
        print("No hay documentos pendientes de indexar.")
        return 0, 0
    if limit:
        pendientes = pendientes[:limit]

    print(f"Documentos por indexar: {len(pendientes)}")
    ok = errores = faltantes = 0
    for i, doc in enumerate(pendientes, 1):
        etiqueta = f"[{i}/{len(pendientes)}] {doc['link_text']}"
        ruta = _abs(doc["file_path"] or "")
        if not os.path.isfile(ruta):
            # No es un error de extraccion: se avisa y se reintenta cuando el archivo vuelva
            faltantes += 1
            print(f"{etiqueta}: omitido, el archivo no esta en disco (corre `download` otra vez)")
            continue
        try:
            paginas = extract_pages(ruta)
            if sum(len(t) for _, t in paginas) < MIN_CHARS:
                raise ValueError("sin texto extraible (posible PDF escaneado; requiere OCR)")
            db.save_pages(doc["doc_id"], [(n, normalize(t), t) for n, t in paginas])
            ok += 1
            print(f"{etiqueta}: OK ({len(paginas)} paginas con texto)")
        except Exception as e:
            errores += 1
            db.mark_extract_error(doc["doc_id"], f"{type(e).__name__}: {e}")
            print(f"{etiqueta}: ERROR -> {e}")

    print(f"\nIndexados: {ok} | Con error: {errores} | Omitidos por archivo faltante: {faltantes}")
    return ok, errores


def report_errors():
    """Lista los PDFs de los que no se pudo extraer texto."""
    filas = db.get_extract_errors()
    if not filas:
        print("Ningun PDF con error de extraccion.")
        return
    print(f"PDFs sin texto extraible ({len(filas)}):")
    for f in filas:
        print(f"  {f['doc_id']:>5}  {f['link_text']}  ->  {f['extract_error']}")


def reindex_all():
    """Borra todos los fragmentos indexados y vuelve a indexar todo."""
    with db._conn() as conn:
            conn.execute("DELETE FROM reversed_index")
            conn.execute("DELETE FROM doc_index")
            conn.execute("UPDATE doc_data SET is_indexed = 0, extract_error = NULL")
    print("Se borraron todos los fragmentos indexados. Reindexando...")
    index_pending()
    

def reindex_missing():
    """Borra los fragmentos de los PDFs que ya no estan en disco y vuelve a indexar los que faltan."""
    for doc_id, ruta in db.get_files_to_verify():
        if not os.path.isfile(_abs(ruta)):
            db.reset_download(doc_id)
    print("Se borraron los fragmentos de los PDFs faltantes. Corre `download` y luego `index`.")
    index_pending()
    
    
def rindex_all():
    """Borra el indice invertido y lo reconstruye desde cero."""
    fragmentos = db.get_all_fragments()
    if not fragmentos:
        print("No hay fragmentos indexados. Corre primero `index`.")
        return
    with db._conn() as conn:
        conn.execute("DELETE FROM reversed_index")
    pares = [(palabra, f_id)
             for f_id, segmento in fragmentos
             for palabra in set(segmento.split())]
    db.add_rindex_entries(pares)
    print(f"Indice invertido reconstruido: {len(pares)} entradas.")


    
    
    
        