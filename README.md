# Sistema de recopilación y búsqueda de actas en PDF

## Integrantes

- Emiliano Montaño Cuellar
- Pablo Berumen Nava

## Descripción del sistema

Sistema en Python que reúne las actas en PDF publicadas en el sitio de la Facultad Interdisciplinaria de Ingeniería (<https://fi-ing.unison.mx/actas/>), extrae su texto, lo guarda en una base de datos  y permite consultarlo desde un buscador web hecho con Flask
Flujo completo:

| Etapa | Estado |
|---|---|
| Registro de URLs, escaneo y registro de PDFs 
| Filtrado por nombre y descarga selectiva 
| Extracción e indexación del texto 
| Buscador con Levenshtein y página Flask 


## Instalación
Python 3+ ->
```bash
git clone https://github.com/EmiMontanoC/ProyectoSapiens2.0.git
cd ProyectoSapiens2.0
pip install -r requirements.txt
```

## Procedimiento para agregar nuevas URLS e incorporar actas

python sapiens.py add-url https://fi-ing.unison.mx/actas/
python sapiens.py list-urls

## Instrucciones para descargar, indexar, actualizar 

python sapiens.py scan # solo registra cada pdf encontrado
python sapiens.py list  # enlistar todos
python sapiens.py download --all --limit 10 # descargar pdfs, solo los especificados
     
Se repite scan e download para actualizacion

## Buscar documentos 

## Explicación del almacenamiento y del control de archivos descargados.

Base de datos en Database/Sapiens.db como no descargar sino que guarda los identificadores no hay peligro con el almacenamiento, solo es tener cuidadp a descargar e usar --all, sugerencia acompanar con --limit

cached_urls : Urls registradas
doc_data : url orginal,ruta local,nombre,huella


## Descripción del criterio de similitud y ordenamiento.

Se normaliza, esto es con caracteres sin acentos u signos, se compara cada palabra usando Levenshtein.ratio, el de mayor coincidencia se toma, esto es del 0-1, se busca coindicencia de palabra u frase. Los puntajes de menor a 0.8 se descartan, resultados ordenads de mayor a menor


## Limitaciones conocidas y extras implementados
Los pdfs escaneados sin descargar no se pueden consultar, la busqueda compara cada una por lo que resulta entre mayor cantidad de pdf mayor el riesgo 

Extras
Interfaz con direccionamiento e estilo similar a la oficial
