# Sistema de recopilación y búsqueda de actas en PDF

## Integrantes

- Emiliano Montaño Cuellar
- Pablo Berumen Nava

## Descripción del sistema

Sistema en Python que reúne las actas en PDF publicadas en el sitio de la Facultad Interdisciplinaria de Ingeniería (<https://fi-ing.unison.mx/actas/>), extrae su texto, lo guarda en una base de datos SQLite y permite consultarlo desde un buscador web hecho con Flask.

Flujo completo:

1. **Registro de URLs:** se guardan las páginas que se quieren recorrer.
2. **Escaneo:** un crawler recorre esas páginas y registra cada PDF que encuentra (no lo descarga).
3. **Descarga:** se bajan solo los PDFs elegidos o pendientes.
4. **Indexación:** se extrae el texto de cada página y se construye un índice de palabras.
5. **Búsqueda:** desde la línea de comandos o desde la página web, con coincidencias exactas y aproximadas.

Estructura:

| Archivo | Función |
|---|---|
| `sapiens.py` | Línea de comandos del proyecto |
| `main.py` | Aplicación web (Flask) |
| `Tools/threadedScrapper.py` | Crawler que localiza PDFs |
| `Tools/downloader.py` | Escaneo, verificación y descarga de PDFs |
| `Tools/indexer.py` | Extracción de texto e indexación |
| `Tools/db.py` | Acceso a la base de datos |
| `Tools/search.py` | Búsqueda y ordenamiento de resultados |
| `Tools/textutils.py` | Normalización de texto |

## Instalación

Requiere Python 3.9 o superior.

```bash
git clone https://github.com/EmiMontanoC/ProyectoSapiens2.0.git
cd ProyectoSapiens2.0
python -m pip install -r requirements.txt
```

La base de datos (`Database/Sapiens.db`) se crea sola la primera vez que se ejecuta cualquier comando, y ya trae guardada la URL `https://fi-ing.unison.mx/actas/`.

## Ejecución

Primero se prepara la información desde la línea de comandos y después se abre la página:

```bash
python sapiens.py scan              # registra los PDFs encontrados
python sapiens.py download --all    # descarga los pendientes
python sapiens.py index             # extrae e indexa el texto
python main.py                      # inicia la página web
```

Después se abre <http://127.0.0.1:5000> en el navegador.

## Procedimiento para agregar nuevas URLs e incorporar nuevas actas

No se necesita modificar el código:

```bash
python sapiens.py add-url https://sitio.ejemplo/actas/   # guarda la URL
python sapiens.py list-urls                              # muestra las URLs guardadas
python sapiens.py remove-url https://sitio.ejemplo/actas/ # quita una URL (los documentos ya registrados se conservan)
python sapiens.py scan                                   # registra los PDFs de todas las URLs
python sapiens.py download --all                         # descarga los nuevos
python sapiens.py index                                  # indexa los nuevos
```

Para que el crawler siga las páginas intermedias, la URL debe terminar en una carpeta (por ejemplo `/actas/`) o coincidir con el patrón `--follow` de `scan`.

## Instrucciones para descargar, indexar, actualizar y buscar documentos

**Ver lo registrado (no descarga nada):**

```bash
python sapiens.py list                          # todos los documentos
python sapiens.py list --filter "acta 140"      # filtra por nombre del acta o del archivo
python sapiens.py list --pending                # solo los no descargados
python sapiens.py list --downloaded             # solo los descargados
```

**Descargar:**

```bash
python sapiens.py download --filter "acta 140"  # los que coincidan con el filtro
python sapiens.py download --id 12 15 20        # por número (el id que muestra `list`)
python sapiens.py download --all --limit 10     # los pendientes, máximo 10
```

Se recomienda acompañar `--all` con `--limit` para no descargar todo de una vez.

**Indexar:**

```bash
python sapiens.py index [--limit 5]             # solo procesa los documentos nuevos
python sapiens.py errors                        # PDFs de los que no se pudo extraer texto
python sapiens.py status                        # resumen: total, descargados, indexados, errores
```

**Actualizar** (cuando se publican actas nuevas): repetir `scan`, `download --all` e `index`. Solo se procesa lo nuevo.

**Reconstruir el índice** si hace falta:

```bash
python sapiens.py reindex --all        # borra el índice y reindexa todos los PDFs
python sapiens.py reindex --keywords   # reconstruye solo el índice de palabras
python sapiens.py reindex --missing    # resetea los PDFs que ya no están en disco (luego: download e index)
```

**Buscar:**

- Desde la línea de comandos: `python sapiens.py search palabras a buscar --top 10`
- Desde la página web: `python main.py`, escribir el texto en el buscador y elegir cuántos documentos mostrar (10, 25, 50, 75 o 100). Cada resultado muestra el documento, el porcentaje de relevancia de sus fragmentos, la página y el enlace al PDF original.

## Explicación del almacenamiento y del control de archivos descargados

Los datos viven en `Database/Sapiens.db` (SQLite) y los PDFs en la carpeta `Documents/`. Al reiniciar la aplicación todo sigue disponible porque está guardado en disco.

Tablas:

| Tabla | Contenido |
|---|---|
| `cached_urls` | URLs que se escanean |
| `doc_data` | Una fila por PDF: URL original, hash de la URL, nombre del acta, ruta local, hash del contenido, estado de descarga e indexación y errores |
| `doc_index` | Una fila por página con texto: texto original (para mostrar) y texto normalizado (para comparar) |
| `reversed_index` | Índice invertido: cada palabra con los fragmentos donde aparece |

Control de archivos:

- **Sin duplicados:** cada URL se registra una sola vez (se guarda su hash SHA-256). Repetir `scan` no duplica registros.
- **Sin redescargas:** `download` solo baja lo marcado como no descargado; si se repite, avisa que no hay pendientes.
- **Contenido repetido:** si dos URLs entregan exactamente el mismo archivo (mismo hash SHA-256 del contenido), se reutiliza el existente.
- **Nombres repetidos:** dos archivos distintos con el mismo nombre no se sobrescriben (se guarda como `nombre_2.pdf`, `nombre_3.pdf`...).
- **Archivos borrados:** si un PDF registrado ya no está en `Documents/`, se marca como pendiente y se vuelve a descargar (junto con la eliminación de su índice).
- **Validación:** solo se aceptan archivos que realmente sean PDF; los fallos de red o archivos inválidos se guardan como error y el proceso continúa.
- Las rutas se guardan relativas al proyecto para que funcionen en cualquier computadora.

## Descripción del criterio de similitud y ordenamiento

1. **Normalización:** el texto de la búsqueda y el de los documentos se pasa a minúsculas y sin acentos ni signos.
2. **Palabras parecidas:** cada palabra de la búsqueda se compara con todas las palabras indexadas usando `Levenshtein.ratio` (valor de 0 a 1). Las que tengan similitud de 0.80 o más se consideran coincidencias, lo que permite encontrar palabras con errores de escritura.
3. **Fragmentos candidatos:** con el índice invertido se obtienen los fragmentos (páginas) que contienen esas palabras.
4. **Puntaje BM25:** los candidatos se puntúan con BM25 y se normalizan dividiendo entre el mejor puntaje. Se conservan los 100 mejores.
5. **Similitud con la consulta:** para cada fragmento se calcula, por cada palabra de la búsqueda, su mejor `Levenshtein.ratio` contra las palabras del fragmento, y se promedian.
6. **Puntaje final:** `0.65 × similitud + 0.35 × BM25 normalizado`.
7. **Ordenamiento:** los fragmentos se ordenan de mayor a menor puntaje y se agrupan por documento. El puntaje del documento es el de su mejor fragmento. Se muestra como porcentaje.

## Limitaciones conocidas y extras implementados

**Limitaciones**

- Los PDFs escaneados (sin texto) no se pueden buscar porque no hay OCR; se reportan con `errors`.
- Cada "fragmento" es una página completa del PDF, no un párrafo.
- La búsqueda reconstruye el modelo BM25 en cada consulta, por lo que se vuelve más lenta cuando hay muchos PDFs.
- Solo se puntúan los 100 mejores fragmentos por BM25, así que elegir 100 documentos puede devolver menos.
- El enlace a la página (`#page=N`) funciona si el navegador abre el PDF con su visor integrado; si el sitio lo sirve de otra forma, abre en la primera página.
- Las descargas que fallaron se reintentan cada vez que se ejecuta `download`.
- Si dos documentos tienen el mismo contenido pero distinta URL, aparecen como dos documentos.

**Extras**

- Interfaz web con estilo similar al de la facultad.
- Resultados agrupados por documento, con fragmentos ordenados y puntajes en porcentaje.
- Filtro de documentos por nombre antes de descargar.
- Comandos para quitar URLs y reconstruir el índice.
- Detección de archivos repetidos y de archivos faltantes en disco.
