"""
Prueba rapida de Tools/db.py. Usa una base TEMPORAL, asi que no toca
tu Database/Sapiens.db real. Ejecuta:  python probar_db.py
"""
import os
import tempfile

from Tools import db

# Apuntar la base a una carpeta temporal solo para esta prueba
tmp = tempfile.mkdtemp()
db.DB_DIR = tmp
db.DB_PATH = os.path.join(tmp, "prueba.db")

db.db_start()
print("1) Tablas creadas en:", db.DB_PATH)

print("2) URL nueva:", db.add_source_url("https://fi-ing.unison.mx/actas/"))
print("   Misma URL otra vez:", db.add_source_url("https://fi-ing.unison.mx/actas/"), "(False = no se duplico)")
print("   URLs guardadas:", db.list_source_urls())

print("3) Documento nuevo:", db.register_document("https://ejemplo.mx/acta1.pdf", "Acta 1"))
print("   Mismo documento otra vez:", db.register_document("https://ejemplo.mx/acta1.pdf", "Acta 1"), "(False = no se duplico)")
print("   Pendientes de descarga:", [r["link_text"] for r in db.get_pending_downloads()])

doc_id = db.get_pending_downloads()[0]["doc_id"]
db.mark_downloaded(doc_id, os.path.join("Documents", "acta1.pdf"), "hash-de-ejemplo")
print("4) Tras descargar, pendientes:", len(db.get_pending_downloads()))

db.save_pages(doc_id, [(1, "acta de consejo tecnico", "Acta de Consejo Técnico")])
print("5) Fragmentos indexados:", [(r["link_text"], r["segment_og"]) for r in db.get_all_segments()])
print("\nSi todo se ve como se espera, db.py funciona.")
