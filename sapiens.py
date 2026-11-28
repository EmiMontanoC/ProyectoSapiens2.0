r"""
Linea de comandos del proyecto (sin tocar el codigo fuente para nada).

    python sapiens.py add-url https://fi-ing.unison.mx/actas/   # guarda una URL para escanear
    python sapiens.py list-urls                                 # muestra las URLs guardadas
    python sapiens.py scan                                      # busca PDFs y los registra
    python sapiens.py download [--limit 10]                     # descarga solo los pendientes
    python sapiens.py update                                    # scan + download (lo normal)
    python sapiens.py status                                    # resumen de la base

Opciones de scan/update:  --depth 2  --max-pages 100  --delay 1.0  --follow "<regex>"
"""
import argparse
import sys

from Tools import db, downloader

try:  # evita caracteres raros al redirigir la salida en Windows
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def main():
    parser = argparse.ArgumentParser(description="Sistema de actas en PDF")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add-url", help="guarda una URL para escanear")
    p.add_argument("url")

    sub.add_parser("list-urls", help="lista las URLs guardadas")

    for nombre, ayuda in (("scan", "busca PDFs y los registra"),
                          ("download", "descarga los PDFs pendientes"),
                          ("update", "scan + download"),
                          ("status", "resumen de la base")):
        p = sub.add_parser(nombre, help=ayuda)
        if nombre in ("scan", "update"):
            p.add_argument("--depth", type=int, default=2, help="saltos maximos de enlace")
            p.add_argument("--max-pages", type=int, default=100)
            p.add_argument("--follow", default=downloader.DEFAULT_FOLLOW,
                           help="regex: se siguen los enlaces cuyo texto o URL coincidan")
        if nombre in ("scan", "download", "update"):
            p.add_argument("--delay", type=float, default=1.0, help="segundos entre solicitudes")
        if nombre in ("download", "update"):
            p.add_argument("--limit", type=int, default=None,
                           help="descarga como maximo N PDFs (util para probar)")

    args = parser.parse_args()
    db.db_start()

    if args.cmd == "add-url":
        if not args.url.lower().startswith(("http://", "https://")):
            sys.exit("La URL debe empezar con http:// o https://")
        print("URL guardada." if db.add_source_url(args.url) else "Esa URL ya estaba guardada.")

    elif args.cmd == "list-urls":
        urls = db.list_source_urls()
        print("\n".join(urls) if urls else "(no hay URLs guardadas)")

    elif args.cmd in ("scan", "update"):
        downloader.scan_sources(follow=args.follow, depth=args.depth,
                                max_pages=args.max_pages, delay=args.delay)
        if args.cmd == "update":
            downloader.verify_files()
            downloader.download_pending(delay=args.delay, limit=args.limit)

    elif args.cmd == "download":
        downloader.verify_files()
        downloader.download_pending(delay=args.delay, limit=args.limit)

    elif args.cmd == "status":
        for clave, valor in db.get_status_counts().items():
            print(f"{clave.replace('_', ' '):<22} {valor}")


if __name__ == "__main__":
    main()
