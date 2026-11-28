r"""
Prueba del crawler. Ejemplos:
    python probar_crawler.py https://fi-ing.unison.mx/actas/
    python probar_crawler.py https://fi-ing.unison.mx/actas/ --depth 2 --delay 1.5
    python probar_crawler.py https://fi-ing.unison.mx/actas/ --follow "\bactas?\b|acuerdos[- ]de[- ]sesion|historial[- ]de[- ]acuerdos" --depth 2
"""
import argparse
import sys

from Tools.threadedScrapper import webCrawl

# Evita caracteres raros al redirigir la salida a un archivo en Windows
sys.stdout.reconfigure(encoding="utf-8")

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--depth", type=int, default=3, help="saltos maximos de enlace")
parser.add_argument("--max-pages", type=int, default=100)
parser.add_argument("--delay", type=float, default=1.0, help="segundos entre solicitudes")
parser.add_argument("--prefix", nargs="*", help="rutas permitidas (por defecto, la de la URL inicial)")
parser.add_argument("--follow", help="regex: se siguen los enlaces cuyo texto o URL coincidan")
parser.add_argument("--ratio", type=float, default=0.5,
                    help="descarta PDFs presentes en esta fraccion de paginas (1.1 = no descartar)")
args = parser.parse_args()

pdfs = webCrawl(args.url, max_pages=args.max_pages, max_depth=args.depth,
                delay=args.delay, path_prefix=args.prefix,
                follow_pattern=args.follow, boilerplate_ratio=args.ratio)

print("\n=== PDFs encontrados ===")
for url, texto in pdfs.items():
    print(f"{texto or '(sin texto)'}  ->  {url}")