# Mapeo del piloto de Plusvalía

El piloto lee las páginas 1 y 2 de `data/raw_html/plusvalia/`. Beautiful Soup localiza `script#preloadedData` y `JSONDecoder.raw_decode()` lee el primer objeto sin ejecutar JavaScript. Cada tarjeta DOM se empareja por identificador con un registro de `listStore.listPostings[]`. El orden de la tabla corresponde al encabezado oficial del CSV.

| Columna | Tipo pandas | Fuente o criterio | Nulos de 59 |
| --- | --- | --- | ---: |
| `price_usd` | `Float64` | `priceOperationTypes[].prices[].amount` de Venta, un único precio USD escalar y positivo | 0 |
| `property_type` | `string` | `realEstateType.name`; Casas → casa, Departamentos → departamento | 0 |
| `construction_m2` | `Float64` | `mainFeatures.CFT101.value` con unidad m²; superficie cubierta como aproximación | 2 |
| `land_m2` | `Float64` | Superficie de terreno sin evidencia estructurada inequívoca en el piloto | 59 |
| `bedrooms` | `Int64` | `mainFeatures.CFT2.value` | 1 |
| `bathrooms` | `Int64` | `mainFeatures.CFT3.value` | 0 |
| `parking` | `Int64` | `mainFeatures.CFT7.value` | 1 |
| `location` | `string` | `postingLocation.location.name`, taxonomía general del portal | 0 |
| `age_years` | `Int64` | `mainFeatures.CFT5.value` requiere unidad explícita en años; `measure` es nulo en la muestra | 59 |
| `source` | `string` | Constante `Plusvalía` | 0 |
| `url` | `string` | Atributo `data-to-posting`; ruta del portal asociada al ID, sin consulta ni fragmento y con slug filtrado | 51 |
| `extraction_date` | `string` | Fecha real de ejecución en America/Guayaquil, formato YYYY-MM-DD | 0 |
| `total_m2` | `Float64` | `mainFeatures.CFT100.value` con unidad m² | 0 |
| `unspecified_area_m2` | `Float64` | Superficie sin tipo sin evidencia estructurada inequívoca en el piloto | 59 |
| `half_bathrooms` | `Int64` | `mainFeatures.CFT4.value` | 13 |
| `sector` | `string` | Pendiente de evidencia explícita | 59 |
| `parish` | `string` | Pendiente de evidencia explícita | 59 |
| `location_raw` | `string` | Nombre y padre de la taxonomía pública `postingLocation.location`; Los Chillos, Quito | 0 |
| `title` | `string` | `listPostings[].title`, verificado en las 59 propiedades; conserva únicamente texto que pasa el filtro | 57 |
| `description` | `string` | `listPostings[].descriptionNormalized`, verificado; ningún texto pasó el filtro | 59 |
| `listing_id` | `string` | `postingId` confrontado con `data-id`; texto de dígitos | 0 |
| `hoa_fee_usd` | `Float64` | `expenses.amount` solo cuando `expenses.currency` es USD | 7 |
| `floors` | `Int64` | Sin evidencia estructurada inequívoca | 59 |
| `private_community` | `Int64` | Sin evidencia estructurada inequívoca | 59 |
| `security` | `Int64` | Sin evidencia estructurada inequívoca | 59 |
| `garden` | `Int64` | Sin evidencia estructurada inequívoca | 59 |
| `property_condition` | `string` | Sin evidencia estructurada inequívoca | 59 |

La superficie cubierta del portal puede diferir de la superficie construida según el criterio de medición. Se conserva `CFT100` únicamente en `total_m2` y el terreno queda nulo. No se derivan superficies mediante restas. Para las variables binarias, un futuro valor 1 requerirá presencia explícita y 0 requerirá ausencia explícita. En el piloto quedan nulas.

La ubicación Los Chillos, Quito proviene de la taxonomía del portal. En esta etapa, los 59 registros quedaron pendientes de validación contra la delimitación del estudio. El piloto no asignó parroquias ni sectores a partir de esa etiqueta general. Las direcciones, coordenadas y contactos quedaron fuera de las salidas.

El filtro de texto acepta un vocabulario limitado de términos inmobiliarios y geográficos. Cuando detecta vocabulario, números o signos fuera del patrón permitido, deja el campo vacío. Para los enlaces conserva únicamente rutas reales del DOM cuyo prefijo técnico y cuyo texto también pasan el filtro. Ocho URL y dos títulos se conservaron. Esta política reduce la cobertura de texto y de enlaces. Las URL se validaron por su estructura local y no mediante navegación.

## Resultados comprobados

- **60 anuncios inspeccionados y 59 exportados** en el orden oficial de 27 columnas. Se excluyó el desarrollo `145858491` de la página 1 por agrupar varias viviendas.
- **43 casas y 16 departamentos**. Hubo cero identificadores duplicados, cero precios inválidos y cero errores de extracción.
- **59 casos geográficos pendientes**, todos bajo la ubicación general Los Chillos. Se conservaron 13 alícuotas publicadas con importe cero, identificadas en el registro para revisión.
- Los nulos se exportan como celdas vacías. CSV no conserva los tipos de pandas, por lo que al releerlo se debe indicar `dtype={"listing_id": "string"}` para preservar el identificador como texto.

Desde la raíz del proyecto, ejecuta en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_plusvalia
```

El comando genera `data/raw/plusvalia_piloto.csv` y `data/raw/plusvalia_piloto_registro.json`. El registro contiene fecha, archivos, SHA-256, conteos, exclusiones, incidencias, columnas, tipos y faltantes. Los dos archivos quedan excluidos de Git. Volver a ejecutar el comando regenera las salidas del piloto.

## Fase 1.4 — Reglas vigentes y comparación de cobertura

La tabla inicial conserva el mapeo de referencia de la fase 1.3. En la nueva ejecución se conservaron las 59 filas, los mismos identificadores en el mismo orden y las 27 columnas. Los SHA-256 de los dos HTML coinciden con los del registro anterior. Sigue excluido el desarrollo de la página 1.

- **Enlaces y texto.** Se valida la ruta de clasificación guardada, el dominio HTTPS si viene explícito y el sufijo con el identificador de la tarjeta. Se descartan consulta y fragmento y se filtra el slug mediante vocabulario inmobiliario, catálogo geográfico y valores seguidos de unidades. Las URL publicadas proceden del DOM y se validaron localmente. Quedaron 48 enlaces sin un slug aceptable por el filtro. Se evalúan fragmentos de títulos y descripciones de manera independiente. Se conservan los fragmentos con vocabulario y cifras permitidos, y el campo queda nulo cuando ninguno pasa el filtro. Esto puede producir una descripción parcial.
- **Ubicación.** Se aplican las categorías de parroquia y sector del catálogo del Master a la taxonomía de ubicación y a menciones explícitas en el título y la descripción autorizados. Se excluyen referencias de cercanía, y si hay nombres contradictorios para la misma categoría el campo queda nulo. Se identificaron cinco sectores y dos parroquias en siete anuncios. Los 59 siguen pendientes de validación geográfica. `location_raw` conserva la ubicación general del portal. `location` prioriza sector, parroquia y después la ubicación general.
- **Antigüedad.** `CFT5.measure` sigue sin declarar unidad. Solo se exportó el valor de `CFT5` en los cuatro anuncios en los que el texto del mismo anuncio confirma esa cifra en años de antigüedad o de construcción. El resultado no se extrapola al resto.
- **Atributos adicionales.** `land_m2` exige número, unidad y mención de terreno o lote. `floors` exige un conteo ligado a plantas. `private_community`, `security` y `garden` se completan mediante evidencia textual de conjunto privado o cerrado, seguridad con calificativo explícito y jardín. Se admite 0 con negación explícita y se conserva el nulo si no hay evidencia o la evidencia es contradictoria. `property_condition` conserva estados explícitos como buen estado, a estrenar o remodelado. Se usan fragmentos del título, de la descripción JSON y del nodo visible de descripción de la tarjeta para estos atributos. El texto completo del nodo visible no se incorpora al CSV.
- **Superficies.** Se registra cuando la superficie cubierta o la de terreno supera el total publicado. La alerta es una diferencia entre campos de procedencia y significado distintos, y requiere revisión. Hubo un caso en la página 2, ID `151603664`, con 160 m² de superficie cubierta y 112 m² de superficie total. Se conservó la fila y ambos valores.

La cobertura mide celdas no nulas sobre los mismos 59 registros. Los porcentajes se redondean a dos decimales.

| Variable | Antes | Después |
| --- | ---: | ---: |
| `price_usd` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `property_type` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `construction_m2` | 57/59 (96,61 %) | 57/59 (96,61 %) |
| `land_m2` | 0/59 (0,00 %) | 12/59 (20,34 %) |
| `bedrooms` | 58/59 (98,31 %) | 58/59 (98,31 %) |
| `bathrooms` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `parking` | 58/59 (98,31 %) | 58/59 (98,31 %) |
| `location` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `age_years` | 0/59 (0,00 %) | 4/59 (6,78 %) |
| `source` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `url` | 8/59 (13,56 %) | 11/59 (18,64 %) |
| `extraction_date` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `total_m2` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `unspecified_area_m2` | 0/59 (0,00 %) | 0/59 (0,00 %) |
| `half_bathrooms` | 46/59 (77,97 %) | 46/59 (77,97 %) |
| `sector` | 0/59 (0,00 %) | 5/59 (8,47 %) |
| `parish` | 0/59 (0,00 %) | 2/59 (3,39 %) |
| `location_raw` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `title` | 2/59 (3,39 %) | 16/59 (27,12 %) |
| `description` | 0/59 (0,00 %) | 57/59 (96,61 %) |
| `listing_id` | 59/59 (100,00 %) | 59/59 (100,00 %) |
| `hoa_fee_usd` | 52/59 (88,14 %) | 52/59 (88,14 %) |
| `floors` | 0/59 (0,00 %) | 7/59 (11,86 %) |
| `private_community` | 0/59 (0,00 %) | 3/59 (5,08 %) |
| `security` | 0/59 (0,00 %) | 21/59 (35,59 %) |
| `garden` | 0/59 (0,00 %) | 18/59 (30,51 %) |
| `property_condition` | 0/59 (0,00 %) | 6/59 (10,17 %) |

## Corrección del piloto y modos de ejecución

En el anuncio `143999337`, el HTML guardado dice «2. 000 m² de Terreno». La segmentación trataba el punto seguido del espacio como cierre de frase. Ahora se recompone la agrupación de miles antes de segmentar cuando se verifican grupos de tres dígitos y una unidad de superficie. La descripción exportada conserva «2.000 m² de Terreno» y `land_m2` vale 2000. Se probaron formatos con punto, coma y espacio de miles, y con punto o coma decimal. Se dejan nulas superficies cero, negativas, con formato no reconocido, con rangos o con valores contradictorios. En el anuncio `90161222`, los 14.400 m² corresponden a un proyecto y el terreno individual queda nulo.

En `150625655`, San Pedro de Taboada aparece después de una coma dentro de la afirmación de ubicación. El análisis geográfico conserva ahora esa coma y reconoce el nombre como parroquia del catálogo. En `150961726`, el texto «dentro de la urbanización La Colina» identifica el sector. El patrón incorpora ese contexto y conserva el filtro de cercanía. Estas menciones siguen sujetas a validación geográfica.

La nueva ejecución del piloto mantuvo **59 filas y 27 columnas**. Se inspeccionaron 60 anuncios, se excluyó un desarrollo y se exportaron 43 casas y 16 departamentos, con cero identificadores duplicados, precios inválidos o errores. La cobertura quedó en 12/59 terrenos (20,34 %), 8/59 sectores (13,56 %) y 7/59 parroquias (11,86 %). La única inconsistencia registrada sigue siendo `151603664`, con 160 m² cubiertos y 112 m² totales. El registro JSON contiene los conteos y porcentajes de las 27 columnas, las exclusiones por motivo, los duplicados y las alertas de superficies.

Desde la raíz del proyecto, ejecuta el piloto y revisa sus resultados:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_plusvalia --modo piloto
```

Después de aprobar el piloto, ejecuta las 11 páginas:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_plusvalia --modo completo
```

El modo completo usa el mismo extractor y escribe `data/raw/plusvalia_raw.csv` y `data/raw/plusvalia_raw_registro.json`. El modo piloto conserva sus propios nombres de salida. Se verificó que el inventario reconoce las 11 páginas en orden, sin ejecutar aún la extracción completa. Ante un error de lectura, estructura o duplicados, el modo escribe el registro diagnóstico y detiene la exportación del CSV.

Para reproducir las seis pruebas locales:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/scraping -v
```

## Búsqueda independiente de Conocoto

Se encontraron nueve HTML en `data/raw_html/conocoto plusvalia/`. Se usaron exclusivamente las páginas 1 y 2 como muestras, con 30 tarjetas en cada una. Las rutas de entrada y salida son parámetros del mismo extractor. Para búsquedas independientes, el nombre de salida debe distinguirse del piloto y del CSV base.

De 60 anuncios, dos se excluyeron por ser desarrollos y se exportaron 58 propiedades, 46 casas y 12 departamentos. Los 60 IDs encontrados son distintos y ninguno figura entre los 303 del CSV base. De ellos, **58 IDs nuevos** quedaron en la salida. No hubo IDs repetidos dentro de la muestra ni en la comparación con la base. El CSV nuevo coincide con las 27 columnas del Master en nombres y orden. Se verificó que el hash del CSV base quedara intacto.

El valor individual de `postingLocation.location.name` es Conocoto en las 58 propiedades incluidas. La parroquia se deriva de ese campo por anuncio y de la clasificación del catálogo, sin usar el nombre de la búsqueda ni la carpeta como fuente. La parroquia tiene cobertura de **58/58 (100 %)**. El sector tiene cobertura de **3/58 (5,17 %)**, todos La Armenia. Las referencias geográficas siguen pendientes de validación.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.extraer_plusvalia --modo piloto --entrada 'data/raw_html/conocoto plusvalia' --salida plusvalia_conocoto_piloto --comparar-con data/raw/plusvalia_raw.csv
```

El comando escribe `data/raw/plusvalia_conocoto_piloto.csv` y `data/raw/plusvalia_conocoto_piloto_registro.json`. El registro conserva tanto los conteos de todos los anuncios encontrados como los IDs nuevos y repetidos en las filas elegibles. Ambas salidas quedan fuera de Git.
