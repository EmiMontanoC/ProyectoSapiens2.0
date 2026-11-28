Integrantes:
    Emiliano Montaño Cuellar
    Pablo Berumen Nava

Instrucciones de instalación y ejecución:

Descripcion del proyecto:


-Flujo hasta el momento 
--Agregar Url a escanear
python sapiens.py add-url https://fi-ing.unison.mx/actas/
--Busca pdfs y descarga pendientes 
python sapiens.py update
--Mostrar documentos disponibles 
python sapiens.py status

--Otros comandos
python sapiens.py list-urls                 # URLs guardadas
python sapiens.py scan                      # solo busca y registra, no descarga
python sapiens.py download --limit 10       # baja solo 10 pendientes
python sapiens.py update --depth 1 --delay 0.5