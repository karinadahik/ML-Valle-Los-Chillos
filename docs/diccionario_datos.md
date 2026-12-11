# Diccionario de datos

El esquema conserva las 27 columnas originales en su orden. Los tipos son tipos lógicos anulables al leer el CSV. Una celda vacía indica que el valor se desconoce o se omitió de la entrega. Los porcentajes corresponden a 1.401 anuncios finales.

| Variable | Tipo | Unidad o significado | Faltantes |
| --- | --- | --- | ---: |
| `price_usd` | Float64 | Precio total anunciado de venta en USD, variable objetivo. | 0 % |
| `property_type` | string | Casa o departamento según el anuncio. | 0 % |
| `construction_m2` | Float64 | Superficie construida en m². | 5,64 % |
| `land_m2` | Float64 | Superficie de terreno en m² cuando el anuncio la identifica. | 85,58 % |
| `bedrooms` | Int64 | Número de dormitorios. | 1,93 % |
| `bathrooms` | Int64 | Número de baños completos recuperado del portal. | 1,64 % |
| `parking` | Int64 | Número de plazas de estacionamiento. | 49,25 % |
| `location` | string | Topónimo público normalizado del catálogo. | 0,07 % |
| `age_years` | Int64 | Antigüedad en años cuando pudo verificarse. | 95,86 % |
| `source` | string | Portal de origen. | 0 % |
| `url` | string | Enlace público de origen, omitido de la entrega. | 100 % |
| `extraction_date` | string | Fecha ISO de la ejecución de extracción, no fecha de venta. | 0 % |
| `total_m2` | Float64 | Superficie total en m² según la definición del anuncio. | 47,39 % |
| `unspecified_area_m2` | Float64 | Superficie en m² sin alcance desambiguado. | 100 % |
| `half_bathrooms` | Int64 | Número de medios baños. | 56,25 % |
| `sector` | string | Sector público normalizado. | 83,51 % |
| `parish` | string | Parroquia catalogada cuando hubo evidencia suficiente. | 13,28 % |
| `location_raw` | string | Rótulo geográfico de origen, omitido de la entrega. | 100 % |
| `title` | string | Título depurado histórico, omitido de la entrega. | 100 % |
| `description` | string | Descripción depurada histórica, omitida de la entrega. | 100 % |
| `listing_id` | string | Identificador de publicación. Forma la clave junto con `source`. | 0 % |
| `hoa_fee_usd` | Float64 | Alícuota informada en USD. La periodicidad solo consta cuando la fuente la indica. | 73,02 % |
| `floors` | Int64 | Número de plantas de la vivienda. | 87,87 % |
| `private_community` | Int64 | Indicador de conjunto privado basado en evidencia explícita. | 90,86 % |
| `security` | Int64 | Indicador de seguridad basado en evidencia explícita. | 85,65 % |
| `garden` | Int64 | Indicador de jardín basado en evidencia explícita. | 81,37 % |
| `property_condition` | string | Estado de conservación declarado y normalizado. | 95,43 % |

Las superficies expresan conceptos distintos. Los indicadores urbanísticos usan 1 para presencia y 0 para ausencia explícita cuando puede comprobarse. El nulo mantiene la incertidumbre. El precio corresponde a una oferta anunciada y no a una transacción registrada.
