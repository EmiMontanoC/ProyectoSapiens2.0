r"""
Linea de comandos del proyecto (sin tocar el codigo fuente para nada).

  Registrar y buscar PDFs (NO descarga archivos):
    python sapiens.py add-url https://fi-ing.unison.mx/actas/   # guarda una URL para escanear
    python sapiens.py remove-url https://fi-ing.unison.mx/actas/ # quita una URL (copiala tal como sale en list-urls)
    python sapiens.py list-urls                                 # muestra las URLs guardadas
    python sapiens.py scan                                      # busca PDFs y los registra (alias: update)

  Ver y filtrar lo registrado (tampoco descarga):
    python sapiens.py list                                      # todos los documentos
    python sapiens.py list --filter "acta 140"                  # por nombre del acta o del archivo
    python sapiens.py list --pending | --downloaded

  Descargar SOLO lo que elijas:
    python sapiens.py download --filter "acta 140"              # los que coincidan con el filtro
    python sapiens.py download --id 12 15 20                    # por numero (el id de `list`)
    python sapiens.py download --all [--limit 10]               # todos los pendientes

  Indexar (extraer el texto de los PDFs ya descargados):
    python sapiens.py index [--limit 5]                         # solo procesa los nuevos
    python sapiens.py errors                                    # PDFs de los que no se pudo sacar texto

  Buscar en el texto de las actas:
    python sapiens.py search palabras a buscar [--top 10]

  Reconstruir el indice:
    python sapiens.py reindex --all                             # borra todo el indice y reindexa los PDFs
    python sapiens.py reindex --keywords                        # reconstruye solo las palabras clave
    python sapiens.py reindex --missing                         # resetea PDFs que ya no estan en disco
                                                                # (despues: download y luego index)

    python sapiens.py status                                    # resumen de la base

Opciones de scan: --depth 2  --max-pages 100  --delay 1.0  --follow "<regex>"
"""
import argparse
import sys

from Tools import db, downloader, indexer

try:  # evita caracteres raros al redirigir la salida en Windows
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _print_docs(docs):
    for d in docs:
        estado = "DESCARGADO" if d["is_downloaded"] else "pendiente "
        print(f"{d['doc_id']:>5}  {estado}  {d['link_text']}")
    print(f"\n{len(docs)} documento(s).")


def _print_results(resultados):
    """Imprime los resultados agrupados por documento (formato de search.search)."""
    if not resultados:
        print("Sin resultados.")
        return
    for r in resultados:
        print(f"\n{r['doc_name']}  (score {r['overall_score']:.2f})")
        print(r["doc_url"])
        for f in r["fragments"][:3]:  # maximo 3 fragmentos por documento
            texto = f["text"][:200].replace("\n", " ")
            print(f"  p.{f['page_num']} ({f['score']:.2f}): {texto}...")


def main():
    parser = argparse.ArgumentParser(description="Sistema de actas en PDF")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add-url", help="guarda una URL para escanear")
    p.add_argument("url")

    p = sub.add_parser("remove-url", help="quita una URL de la lista (no borra documentos)")
    p.add_argument("url")

    sub.add_parser("list-urls", help="lista las URLs guardadas")

    for nombre in ("scan", "update"):
        p = sub.add_parser(nombre, help="busca PDFs y los registra (no descarga)")
        p.add_argument("--depth", type=int, default=2, help="saltos maximos de enlace")
        p.add_argument("--max-pages", type=int, default=100)
        p.add_argument("--follow", default=downloader.DEFAULT_FOLLOW,
                       help="regex: se siguen los enlaces cuyo texto o URL coincidan")
        p.add_argument("--delay", type=float, default=1.0, help="segundos entre solicitudes")

    p = sub.add_parser("list", help="lista y filtra los documentos registrados")
    p.add_argument("--filter", help="palabras que deben aparecer en el nombre del acta o archivo")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--pending", action="store_true", help="solo los no descargados")
    g.add_argument("--downloaded", action="store_true", help="solo los ya descargados")

    p = sub.add_parser("download", help="descarga SOLO los PDFs que elijas")
    p.add_argument("--filter", help="descarga los que coincidan con estas palabras")
    p.add_argument("--id", type=int, nargs="+", help="descarga estos doc_id")
    p.add_argument("--all", action="store_true", help="descarga todos los pendientes")
    p.add_argument("--limit", type=int, default=None, help="como maximo N PDFs")
    p.add_argument("--delay", type=float, default=1.0, help="segundos entre descargas")

    p = sub.add_parser("index", help="extrae e indexa el texto de los PDFs descargados")
    p.add_argument("--limit", type=int, default=None, help="como maximo N documentos")

    sub.add_parser("errors", help="lista los PDFs sin texto extraible")

    p = sub.add_parser("search", help="busca en el texto de las actas")
    p.add_argument("query", nargs="+", help="palabras a buscar")
    p.add_argument("--top", type=int, default=10, help="maximo de documentos a mostrar")

    p = sub.add_parser("reindex", help="reconstruye el indice")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="borra todo y reindexa los PDFs")
    g.add_argument("--keywords", action="store_true", help="reconstruye solo las palabras clave")
    g.add_argument("--missing", action="store_true", help="resetea PDFs que faltan en disco")

    sub.add_parser("status", help="resumen de la base")

    args = parser.parse_args()
    db.db_start()

    if args.cmd == "add-url":
        url = args.url.strip()
        if not url.lower().startswith(("http://", "https://")):
            sys.exit("La URL debe empezar con http:// o https://")
        print("URL guardada." if db.add_source_url(url) else "Esa URL ya estaba guardada.")

    elif args.cmd == "remove-url":
        if db.remove_source_url(args.url):
            print("URL eliminada. Los documentos ya registrados se conservan.")
        else:
            print("Esa URL no estaba guardada (copiala tal como sale en `list-urls`).")

    elif args.cmd == "list-urls":
        urls = db.list_source_urls()
        print("\n".join(urls) if urls else "(no hay URLs guardadas)")

    elif args.cmd in ("scan", "update"):
        downloader.scan_sources(follow=args.follow, depth=args.depth,
                                max_pages=args.max_pages, delay=args.delay)
        print("Nada se descargo. Filtra con `list --filter ...` y baja con `download --filter ...`.")

    elif args.cmd == "list":
        docs = downloader.select_documents(filtro=args.filter)
        if args.pending:
            docs = [d for d in docs if not d["is_downloaded"]]
        if args.downloaded:
            docs = [d for d in docs if d["is_downloaded"]]
        _print_docs(docs)

    elif args.cmd == "download":
        if not (args.filter or args.id or args.all):
            sys.exit("Indica que descargar: --filter \"texto\", --id N [N ...] o --all.\n"
                     "Para verlos antes:  python sapiens.py list --filter \"texto\"")
        docs = (db.get_all_documents() if args.all
                else downloader.select_documents(filtro=args.filter, ids=args.id))
        if not docs:
            sys.exit("Ningun documento coincide con ese filtro.")
        ya = sum(1 for d in docs if d["is_downloaded"])
        print(f"Coinciden {len(docs)} documento(s); {ya} ya estaban descargados.")
        downloader.verify_files()
        # verify_files puede haber marcado archivos perdidos como pendientes: se vuelve a leer
        elegidos = {d["doc_id"] for d in docs}
        docs = [d for d in db.get_all_documents() if d["doc_id"] in elegidos]
        downloader.download_pending(delay=args.delay, limit=args.limit, docs=docs)

    elif args.cmd == "index":
        indexer.index_pending(limit=args.limit)
        indexer.report_errors()

    elif args.cmd == "errors":
        indexer.report_errors()

    elif args.cmd == "search":
        # Se importa aqui para que el resto de comandos funcione aunque falle el buscador.
        # Cambia "search" por el nombre real de tu archivo del buscador en Tools/.
        from Tools import search as buscador
        _print_results(buscador.search(" ".join(args.query), top_n=args.top))

    elif args.cmd == "reindex":
        if args.all:
            indexer.reindex_all()
        elif args.keywords:
            indexer.rindex_all()
        else:
            indexer.reindex_missing()

    elif args.cmd == "status":
        for clave, valor in db.get_status_counts().items():
            print(f"{clave.replace('_', ' '):<22} {valor}")


if __name__ == "__main__":
    main()