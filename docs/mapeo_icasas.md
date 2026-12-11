# Mapeo y extracción de iCasas — Fase 1.8

El extractor utiliza los [selectores y reglas del mapeo verificado](inspeccion_icasas.md#mapeo-y-cobertura-de-las-27-variables). Reutiliza la lectura de `gAListings`, la evidencia de la tarjeta y las funciones de depuración y tipado del Master. La clave interna vincula el DOM con el JSON; `item_id` queda como `listing_id` de texto alfanumérico. La salida conserva el orden y los tipos anulables definidos en el extractor de Plusvalía.

Se aceptan tarjetas individuales de Casa o Departamento con Venta, USD, precio positivo, ID válido y localidad individual compatible con la ruta y el catálogo. Se compara la jerarquía de `item_category3` con la selección de la página. No se usan direcciones ni coordenadas. **Cotogchoa no figura en los filtros guardados de Rumiñahui** y **Píntag quedó fuera de la búsqueda por diseño**.

La convención de iCasas se aplica al texto numérico. `1.234,56` se interpreta como 1234,56 y `1.234` como 1234. Un número JSON nativo como `1.234` conserva su valor decimal. El analizador deja nulos los formatos de texto incompatibles, las superficies no positivas y los valores desconocidos. El conversor de Plusvalía se mantiene como valor predeterminado para ese portal.

La paginación se comprueba con la numeración en el nombre, la ruta Open Graph y el DOM visible. En modo completo, los números deben ser consecutivos y debe existir una sola última página según el control «Siguiente». El enlace `rel=next` se contrasta si está disponible. Ante un error de inventario, filtro o cruce DOM/JSON se escribe el registro de diagnóstico y se detiene la exportación.

## Resultados verificados

| Modo | HTML | Tarjetas | Desarrollos excluidos | Candidatos antes del control por ID | Exportados | Casas | Departamentos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Piloto | 2 | 62 | 2 | 60 | 60 | 51 | 9 |
| Completo | 23 | 674 | 2 | 672 | 671 | 573 | 98 |

El ID `4b67-8367-9db0f7a0-e08b8dd99823-4d4d` de las páginas 14 y 15 de Quito coincide en las 27 columnas normalizadas. Se conservó la aparición de la página 14. Si en otro caso difiere algún campo, se conservan todas las filas del ID y se registran las columnas discordantes y su procedencia. El proceso no deduplica viviendas por identidad física.

La extracción completa dejó 33 URL nulas por discrepancia entre la ruta visible y el ID público. Se verificaron las 27 columnas en el orden oficial. Los registros JSON guardan el hash de cada HTML, los filtros y páginas por búsqueda, las exclusiones, la cobertura, las alertas y los resultados del control por ID. No hubo errores ni conflictos en las dos ejecuciones.

## Ejecución

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_icasas --modo piloto
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/scraping -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_icasas --modo completo
```

Las salidas son `data/raw/icasas_piloto.csv`, `data/raw/icasas_raw.csv` y sus archivos `_registro.json`. Los dos modos regeneran únicamente sus propias salidas, que quedan fuera de Git. Las 17 pruebas cubren también el comportamiento previo de Plusvalía.
