"""
Diagnostico: lista TODOS los enlaces (no PDF) de una pagina, sin visitarlos.
Sirve para ver a que paginas intermedias apunta la pagina de actas.

    python listar_enlaces.py https://fi-ing.unison.mx/actas/ > enlaces.txt
"""
import sys

import requests

from Tools.threadedScrapper import HEADERS, _extract_links, _is_pdf_url

sys.stdout.reconfigure(encoding="utf-8")

url = sys.argv[1]
resp = requests.get(url, headers=HEADERS, timeout=15)
resp.raise_for_status()

vistos = set()
for link, texto in _extract_links(resp.content, url):
    if link in vistos or _is_pdf_url(link):
        continue
    vistos.add(link)
    print(f"{texto or '(sin texto)'}  ->  {link}")
print(f"\nTotal de enlaces distintos (sin PDFs): {len(vistos)}")
