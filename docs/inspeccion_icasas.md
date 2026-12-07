# Fase 1.7 — Inspección y auditoría de iCasas

Se verificaron los 23 HTML locales de `data/raw_html/icasas/`. La auditoría se ejecutó sin solicitudes HTTP ni ejecución de JavaScript. No produjo CSV ni guardó valores de coordenadas, direcciones privadas, contactos ni textos de anuncios.

## Filtros y paginación

| Búsqueda | Localidades confirmadas | Operación y tipos activos | Páginas | Anuncios anunciados | Tarjetas guardadas |
| --- | --- | --- | ---: | ---: | ---: |
| Quito | Alangasí, Amaguaña, Conocoto, Guangopolo y La Merced | Venta, casas y departamentos | 17/17 | 500 | 502 |
| Rumiñahui | Rumipamba y Sangolquí | Venta, casas y departamentos | 6/6 | 172 | 172 |

`meta[property="og:url"]` y el último enlace de `ul.detail-pagination` coinciden en las rutas guardadas. Quito usa `/venta/casas,departamentos/quito/alangasi,amaguana,conocoto,guangopolo,merced`. Rumiñahui usa `/venta/casas,departamentos/ruminahui/rumipamba,sangolqui`. El literal `var operationType = 'venta'` corrobora la operación. El título y el encabezado en singular son incompletos para determinar la selección. Píntag no figura en las rutas y **Cotogchoa tampoco figura en la búsqueda de Rumiñahui**. Si se requiere cubrir Cotogchoa, queda pendiente guardar HTML de una búsqueda que confirme esa localidad.

Se cotejaron el nombre del archivo, el sufijo `/p_N` de Open Graph y `ul.pagination li.current`. La navegación visible `ul.pagination li.next` está presente hasta la penúltima página. En Quito, el metadato `link[rel="next"]` falta en las páginas 10 a 16 pese a existir navegación visible y copias consecutivas hasta la 17. El inventario está completo para las dos búsquedas guardadas.

## Tarjetas, datos estructurados y resultados

- El contenedor es `ul.listAds > li.serp-snippet[id]`, con microdatos de tipo `Residence`. El `id` del elemento coincide con la clave de `gAListings`, un objeto JSON literal asignado mediante `var gAListings = ...` dentro de un script. Se decodifica el objeto inicial con `JSONDecoder.raw_decode()`. El identificador público a conservar es `item_id`, distinto de la clave interna que enlaza DOM y JSON.
- Se verificó coincidencia de claves DOM/JSON en las 674 tarjetas, sin IDs internos repetidos dentro de una página. La categoría, la operación, la localidad y la moneda proceden de `item_category`, `item_category2`, `item_category3` y `currency`. El portal declara coma decimal y punto de miles. La superficie de la tarjeta aparece en m² con texto como `218,23m2`.
- Los precios DOM y JSON coincidieron en las 672 tarjetas individuales comparables. Las 674 tarjetas registran Venta y USD. Las dos tarjetas `Desarrollo` adicionales de Quito, ambas en la primera página, se excluyen por agrupar viviendas. No se encontraron candidatos no elegibles por operación, moneda, precio o ID.
- El ID público `4b67-8367-9db0f7a0-e08b8dd99823-4d4d` aparece en Quito en las páginas 14 y 15. No hay IDs compartidos entre las dos búsquedas. Hay **673 IDs distintos entre todas las tarjetas** y **671 entre las 672 candidatas individuales**. La inspección mantiene ambas apariciones.
- En 33 candidatas el enlace visible no coincide exactamente con la ruta del ID público. El mapeo propuesto deja su URL nula. Entre las cuatro candidatas con superficie total explícita, no se observaron casos donde la superficie cubierta o de terreno superara ese total.
- Verifiqué presencia simultánea de `meta[itemprop="latitude"][content]` y `meta[itemprop="longitude"][content]` dentro de `span[itemprop="geo"]` en **672 tarjetas**. Los valores de esos atributos no se leyeron ni imprimieron. `meta[itemprop="streetAddress"]` queda fuera.

| Búsqueda | Casas de venta | Departamentos de venta | Desarrollos de venta | Candidatas |
| --- | ---: | ---: | ---: | ---: |
| Quito | 414 | 86 | 2 | 500 |
| Rumiñahui | 159 | 13 | 0 | 172 |
| **Total** | **573** | **99** | **2** | **672** |

Por parroquia individual, Quito registra Conocoto (377), Alangasí (89), Amaguaña (19), Guangopolo (8) y La Merced (7). Rumiñahui registra Sangolquí (171) y Rumipamba (1). Esta evidencia procede de cada tarjeta enlazada a su registro y no del filtro general.

## Mapeo y cobertura de las 27 variables

El denominador incluye las 672 tarjetas candidatas antes de resolver el ID repetido. Los conteos miden evidencia aceptada por esta inspección, incluido el filtro de privacidad; `source` y `extraction_date` son derivables al exportar. Los campos binarios quedan nulos si la presencia o ausencia no es explícita.

| Variable | Selector, ruta o regla | Quito | Rumiñahui | Total |
| --- | --- | ---: | ---: | ---: |
| `price_usd` | `gAListings[*].price`, con `currency = USD` y `item_category2 = venta`; contraste con `.ad-data .price` | 500/500 | 172/172 | 672/672 (100,0 %) |
| `property_type` | `item_category`: Casa o Departamento; Desarrollo se excluye | 500/500 | 172/172 | 672/672 (100,0 %) |
| `construction_m2` | `.adCharacteristics .areaBuilt`, con unidad explícita `m2` o `m²` | 487/500 | 164/172 | 651/672 (96,9 %) |
| `land_m2` | Superficie explícita de terreno o lote en título/descripción mediante `explicit_features` | 35/500 | 22/172 | 57/672 (8,5 %) |
| `bedrooms` | `.adCharacteristics .rooms`, con icono de cama `i.icon-r-bed` como respaldo semántico | 492/500 | 170/172 | 662/672 (98,5 %) |
| `bathrooms` | `.adCharacteristics .bathrooms`, con `i.icon-r-bathroom` | 489/500 | 169/172 | 658/672 (97,9 %) |
| `parking` | Cantidad seguida de estacionamientos, parqueaderos o garajes en el texto | 11/500 | 3/172 | 14/672 (2,1 %) |
| `location` | Sector del catálogo cuando es inequívoco o parroquia de `item_category3` | 500/500 | 172/172 | 672/672 (100,0 %) |
| `age_years` | Cifra con años de antigüedad explícitos en el texto | 1/500 | 0/172 | 1/672 (0,1 %) |
| `source` | Constante `iCasas` al exportar | 500/500 | 172/172 | 672/672 (100,0 %) |
| `url` | `a.detail-redirection[href]`, ruta pública `/propiedad/{item_id}` y dominio permitido; sin parámetros | 472/500 | 167/172 | 639/672 (95,1 %) |
| `extraction_date` | Fecha de ejecución en America/Guayaquil al exportar | 500/500 | 172/172 | 672/672 (100,0 %) |
| `total_m2` | Área o superficie total indicada expresamente en el texto | 4/500 | 0/172 | 4/672 (0,6 %) |
| `unspecified_area_m2` | Sin fuente inequívoca; nulo | 0/500 | 0/172 | 0/672 (0,0 %) |
| `half_bathrooms` | Cantidad explícita de medios baños en el texto | 1/500 | 0/172 | 1/672 (0,1 %) |
| `sector` | Mención de un sector del catálogo con contexto de ubicación; excluir cercanía | 61/500 | 2/172 | 63/672 (9,4 %) |
| `parish` | Primer componente de `item_category3` cotejado con el catálogo | 500/500 | 172/172 | 672/672 (100,0 %) |
| `location_raw` | Primer componente público de `item_category3` reconocido por el catálogo; sin dirección | 500/500 | 172/172 | 672/672 (100,0 %) |
| `title` | `h2.title[itemprop="name"]` depurado con `clean_text` | 500/500 | 172/172 | 672/672 (100,0 %) |
| `description` | `p.description[itemprop="description"]` depurado con `clean_text` | 312/500 | 115/172 | 427/672 (63,5 %) |
| `listing_id` | `gAListings[*].item_id` conservado como texto; enlace con el DOM por la clave del objeto | 500/500 | 172/172 | 672/672 (100,0 %) |
| `hoa_fee_usd` | Alícuota con importe y USD/US$ explícitos en el texto | 0/500 | 2/172 | 2/672 (0,3 %) |
| `floors` | Cantidad explícita de plantas mediante `explicit_features` | 37/500 | 5/172 | 42/672 (6,3 %) |
| `private_community` | Mención afirmativa o negativa inequívoca de conjunto privado o cerrado | 26/500 | 2/172 | 28/672 (4,2 %) |
| `security` | Mención explícita de seguridad, vigilancia o guardianía con calificativo | 8/500 | 8/172 | 16/672 (2,4 %) |
| `garden` | Mención explícita de jardín atribuible al inmueble | 16/500 | 6/172 | 22/672 (3,3 %) |
| `property_condition` | Estado de conservación explícito en el texto | 20/500 | 6/172 | 26/672 (3,9 %) |

### Diferencias respecto a Plusvalía

En Plusvalía, la fuente principal es `listStore.listPostings[]` y las medidas se identifican por códigos CFT. En iCasas se cruzan el objeto `gAListings` y los microdatos de la tarjeta por clave interna. El ID público de iCasas es alfanumérico y el validador numérico de Plusvalía no aplica. La medida `.areaBuilt` es la fuente propuesta de construcción. Terreno y superficie total exigen menciones explícitas separadas. El plan conserva el esquema `COLUMNS` y reutiliza `positive_area`, `safe_number`, `text_fragments`, `clean_text`, `catalog_matches`, `unique_match` y `explicit_features`. La lógica de enlazar tarjetas, verificar URLs y leer los JSON queda específica de cada portal.

## Ejecución local

Desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.inspeccionar_icasas
```

La salida JSON se imprime en la terminal con evidencias de filtros, conteos, duplicados, cobertura y discrepancias. Esta inspección no inicia la extracción ni la consolidación de iCasas.
