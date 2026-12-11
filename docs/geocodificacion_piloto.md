# Fase 2.6 — Piloto de geocodificación local

## Insumos y entorno

- `parroquias_nacional_2026.gpkg` contiene 37 multipolígonos válidos en EPSG:32717 con edición 2026. Los códigos 170150 (Quito) y 170550 (Sangolquí) representan cabeceras y se reservan para diagnóstico. El segundo no se convierte en la parroquia urbana específica. Licencia declarada en el encargo: CC BY 4.0.
- `osm/ecuador-261204.osm.pbf` es el insumo local de OpenStreetMap. Atribución © OpenStreetMap contributors, licencia ODbL declarada en el encargo. [Atribución de OpenStreetMap](https://www.openstreetmap.org/copyright)
- Python 3.13.14, GeoPandas 1.2.1, Shapely 2.2.0, pyproj 3.8.0 y Pyogrio 0.13.0 con GDAL 3.12.4. Se verificó el controlador OSM de lectura y se listaron las capas del PBF. El JSON registra los hashes SHA-256 de ambos originales y las versiones de ejecución.

## Reglas del piloto

El script extrae en memoria las vías existentes, lugares residenciales y referencias públicas nombradas de las capas OSM de líneas, puntos y multipolígonos. Primero usa la envolvente de la cartografía y luego intersecta con el ámbito real de sus polígonos. Reproyecta las geometrías a UTM 17S. Conserva los originales y cuenta solo geometrías utilizables. La disponibilidad de un nombre en OSM depende de su cobertura y etiquetado.

La selección recupera los 130 anuncios sin parroquia con señales efectivas de la auditoría 2.4. Los controles se eligen entre anuncios con parroquia registrada y señales efectivas. Se ordenan las claves `source|listing_id` por SHA-256 y se toman hasta diez por portal.

La comparación utiliza nombres públicos exactos normalizados por mayúsculas, acentos, puntuación y tipo de vía. Se evalúa el contexto efectivo del título y la descripción, sin usar ni publicar direcciones completas o coordenadas de anuncios. La extracción identifica coincidencias locales, sin recurrir a servicios externos. No se generan centroides ni se usa el vecino más próximo.

Para proponer una parroquia, todas las coincidencias elegibles deben coincidir y cada geometría debe quedar completamente dentro de un solo polígono, con margen de 30 m. Se rechazan homónimos o geometrías disjuntas, cruces de límite, cabeceras sin desglose y lugares fuera del catálogo. Las intersecciones detectadas quedan pendientes de comprobar topología a nivel. El control contrasta con la parroquia registrada, que sirve como referencia del dataset. Los casos no resueltos siguen pendientes.

## Ejecución local

### Resultado verificado

La cartografía contiene 34 polígonos del Distrito Metropolitano de Quito y 3 de Rumiñahui. Fajardo, San Pedro de Taboada, San Rafael y la parroquia urbana específica de Sangolquí quedan sin polígono utilizable. El índice OSM retuvo 34.685 elementos viales, 831 residenciales y 27.769 referencias públicas. GDAL emitió advertencias al leer anillos OSM y el código descartó las geometrías inválidas que llegaron al índice.

De 130 objetivos, 1 obtuvo una propuesta de Conocoto (ID `151124093`), 129 quedaron sin resolver y ninguno presentó dos propuestas parroquiales válidas en conflicto. Ninguno de los 20 controles produjo una propuesta, por lo que la concordancia no es calculable. La cobertura potencial pasa de 1.222 a 1.223 sobre 1.624. Este resultado no se aplicó al CSV. Pasaron 29 pruebas y se verificaron los hashes de los CSV y de la cartografía antes y después.

Desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.geocodificar_ubicaciones
```

El único producto de datos es `data/interim/geocodificacion_piloto_registro.json`. Los CSV conservan sus 27 columnas y sus valores.
