import requests
from bs4 import BeautifulSoup
from collections import deque
from urllib.parse import urljoin, urlparse,urldefrag
import queue
import threading


#busca enlaces en una pagina web y usa un filtro para solo regresar el contenido de tipo <a> de el html, el cual se busca por medio de un for en donde se 
#itera y se hace un join de la url base con el href del enlace, se defragmenta y se valida que el esquema sea http o https, si es asi se agrega a la lista de links 
def _link_fetcher(url,session):
    try:
        response = session.get(url)
        response.raise_for_status()
        if "text/html" in response.headers.get("Content-Type", ""):
            return []
    except requests.RequestException as e:
        return[]
    soup = BeautifulSoup(response.text, "html.parser",parse_only=SoupStrainer("a", href=True))
    links = []
    for link in soup.find_all("a", href=True):
        flink = urldefrag(urljoin(url, link["href"]))[0]
        if urlparse(flink).scheme in ["http", "https"]:
            links.append(flink)
    return links

#Utiliza threads para hacer un BFS (Breadth-First Search) en la web, comenzando desde una URL inicial y buscando enlaces hasta un máximo de páginas especificado.
# Se asegura de no salir del dominio de la página principal y de no visitar enlaces duplicados. Los enlaces a archivos PDF se almacenan en un conjunto y se devuelven al final del proceso.
def webCrawl(initial_url,max_pgs=400,workers=10):
    domain = urlparse(initial_url).netloc  #asegura que no se salga del dominio de pagina, es decir es para que no se salga de la pagina principal.
    visited = set()
    pdfs = set()
    lock = threading.Lock()
    task_queue = queue.Queue()
    task_queue.put(initial_url)
    
    with requests.Session() as session:
        def worker():
            while True:
                url = task_queue.get()
                try:
                    for link in _link_fetcher(url, session):
                        with lock:
                            if link in visited or len(visited) >= max_pgs:
                                continue
                            visited.add(link)
                            if link.lower().endswith(".pdf"):
                                pdfs.add(link)
                                continue
                            if urlparse(link).netloc != domain:
                                continue
                        task_queue.put(link)
                finally:
                    task_queue.task_done()
        
        for _ in range(workers):
            threading.Thread(target=worker, daemon=True).start()
            
        task_queue.join()
    
    return sorted(pdfs)