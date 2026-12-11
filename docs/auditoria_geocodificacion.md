# Fase 2.4 — Auditoría de potencial geográfico

## Cruce y alcance

Los 61 HTML locales contienen 1631 apariciones correspondientes a 1630 claves distintas por portal e ID. Se cruzaron las 1624 filas del dataset, incluidas las **402 sin parroquia**, todas de Plusvalía. Seis claves de los HTML quedaron fuera del dataset. Un ID repetido en iCasas aporta una sola observación al resumen. No hubo cruces faltantes ni errores de lectura.

| Grupo | Cruzados | Dirección estructurada no vacía | Par de campos de coordenadas | Señal efectiva | Solo cercanía aprovechable | Sin señal nombrada aprovechable | Sin señal ni dirección | Sin señal, dirección ni coordenadas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Global | 1624 | 1260 | 1532 | 489 | 114 | 1021 | 317 | 1 |
| Plusvalía | 953 | 951 | 861 | 341 | 94 | 518 | 1 | 1 |
| iCasas | 671 | 309 | 671 | 148 | 20 | 503 | 316 | 0 |
| Sin parroquia | 402 | 401 | 366 | 130 | 45 | 227 | 0 | 0 |

Una señal **efectiva** es la que el anuncio atribuye a la ubicación o a su dirección estructurada. Una señal **de cercanía** describe el entorno sin acreditar la ubicación efectiva. Una señal ambigua carece de contexto suficiente o aparece negada. Las señales aprovechables cuentan nombres detectados en contexto efectivo o de cercanía. También se comprobó si la taxonomía de la ficha aportaba algún nombre exacto del catálogo distinto de los registrados, sin encontrar casos. Un campo de dirección no vacío puede contener un rótulo general o privado y no se cuenta como vía nombrada por sí mismo.

## Señales por tipo

En cada celda figura el número de anuncios con señal y, entre paréntesis, el desglose **efectiva / cercanía / ambigua**. Una ficha puede tener menciones distintas del mismo tipo, por lo que el desglose puede sumar más que el total.

| Tipo de señal | Global | Plusvalía | iCasas | Sin parroquia |
| --- | ---: | ---: | ---: | ---: |
| Vía nombrada | 300 (210/29/129) | 224 (146/29/90) | 76 (64/0/39) | 92 (56/13/41) |
| Intersección | 10 (4/1/5) | 8 (2/1/5) | 2 (2/0/0) | 6 (1/1/4) |
| Barrio | 26 (14/1/13) | 20 (10/1/11) | 6 (4/0/2) | 4 (3/0/1) |
| Urbanización o conjunto | 554 (256/4/396) | 401 (174/4/308) | 153 (82/0/88) | 166 (63/3/128) |
| Referencia pública | 332 (67/138/196) | 266 (48/117/163) | 66 (19/21/33) | 127 (24/58/81) |

Los patrones buscan una palabra distintiva después del tipo vial, residencial o público. Excluyen fórmulas genéricas como «calle principal» y exigen dos vías rotuladas para contar una intersección. Los conteos son evidencia textual preliminar y requieren validación antes de geocodificar. El registro guarda presencia y contexto por clave, sin guardar los nombres detectados, direcciones privadas, fragmentos ni valores de coordenadas.

## Selectores y rutas verificadas

| Elemento | Plusvalía | iCasas |
| --- | --- | --- |
| Cruce | `div[data-id][data-posting-type][data-to-posting]` ↔ `listStore.listPostings[].postingId` en `script#preloadedData` | `ul.listAds > li.serp-snippet[id]` ↔ clave interna de `gAListings`, con `item_id` como ID público |
| Dirección estructurada | `postingLocation.address.name` | `span[itemprop="address"] meta[itemprop="streetAddress"][content]` |
| Localidad | `postingLocation.location.name` y `parent.name`, con `h4[data-qa="POSTING_CARD_LOCATION"]` | `gAListings[*].item_category3` y `meta[itemprop="addressLocality"][content]` |
| Texto público | `title`, `descriptionNormalized` y `h2[data-qa="POSTING_CARD_DESCRIPTION"]` | `h2.title[itemprop="name"]` y `p.description[itemprop="description"]` |
| Campos de coordenadas | Claves `latitude` y `longitude` bajo `postingLocation.postingGeolocation.geolocation` | `meta[itemprop="latitude"]` y `meta[itemprop="longitude"]` dentro de `span[itemprop="geo"]` |
| Metadatos | `postingLocation.address.visibility`, `postingLocation.postingGeolocation.visibility` y presencia de `urlStaticMap` | No se encontraron atributos de visibilidad o precisión en los microdatos auditados |

Plusvalía marca `address.visibility = EXACT` en 952 anuncios, incluidos los 402 sin parroquia. Es una marca de la dirección. La visibilidad del bloque geográfico es **nula** en los 861 anuncios de Plusvalía que lo contienen, incluidos 366 sin parroquia. En iCasas se detectaron pares de campos en 671 anuncios. No se detectaron campos explícitos de precisión en los bloques auditados de ninguno de los dos portales.

## Ejecución local

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.auditar_geocodificacion
```

El comando genera solo `data/interim/auditoria_geocodificacion_registro.json`. Pasaron las 25 pruebas y los hashes de todos los CSV en `data/raw/` y `data/interim/` permanecieron iguales.
