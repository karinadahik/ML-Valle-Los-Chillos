# Consolidación de ambos portales — Fase 1.9

## Procedimiento

`src/scraping/consolidar_dataset.py` lee únicamente `data/interim/plusvalia_consolidado.csv` y `data/raw/icasas_raw.csv`. Reutiliza la validación de columnas y tipos, el cálculo de cobertura y las auditorías de duplicados y calidad de la consolidación de Plusvalía. Valida los IDs con el patrón de cada portal y los conserva como texto.

La unión usa `pandas.concat()` y mantiene las 27 columnas del Master. La procedencia de los registros se incorpora solo al JSON. Los duplicados se comprueban por `source` y `listing_id`. Copias exactas y conflictos, si aparecen, se documentan sin retirar filas. La comprobación de conteos esperados es informativa y no cambia el resultado.

Ejecuta desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.consolidar_dataset
```

El comando genera `data/interim/dataset_consolidado.csv` y `data/interim/dataset_consolidado_registro.json`. El CSV no almacena tipos, por lo que al releerlo con pandas se debe indicar `dtype={"listing_id": "string"}` para preservar los identificadores. Los dos archivos intermedios quedan fuera de Git.

## Resultados verificados

| Portal | Filas | Casas | Departamentos |
| --- | ---: | ---: | ---: |
| Plusvalía | 953 | 821 | 132 |
| iCasas | 671 | 573 | 98 |
| **Total** | **1624** | **1394** | **230** |

La salida contiene 27 columnas en el orden oficial. Tras releerla, se verificó que sus filas y tipos coinciden con la concatenación de las entradas. Se confirmaron los hashes SHA-256 de ambos CSV originales. El registro guarda los hashes completos, las cantidades por archivo y los resultados de validación. Hubo cero claves repetidas, cero copias exactas y cero conflictos.

### Cobertura

Cada porcentaje usa el total de su grupo. El JSON incluye los faltantes de cada columna por portal.

| Variable | Global (1624) | Faltantes globales | Plusvalía (953) | iCasas (671) |
| --- | ---: | ---: | ---: | ---: |
| `price_usd` | 1624 (100,00 %) | 0 | 953 (100,00 %) | 671 (100,00 %) |
| `property_type` | 1624 (100,00 %) | 0 | 953 (100,00 %) | 671 (100,00 %) |
| `construction_m2` | 1562 (96,18 %) | 62 | 912 (95,70 %) | 650 (96,87 %) |
| `land_m2` | 253 (15,58 %) | 1371 | 197 (20,67 %) | 56 (8,35 %) |
| `bedrooms` | 1588 (97,78 %) | 36 | 927 (97,27 %) | 661 (98,51 %) |
| `bathrooms` | 1596 (98,28 %) | 28 | 939 (98,53 %) | 657 (97,91 %) |
| `parking` | 921 (56,71 %) | 703 | 907 (95,17 %) | 14 (2,09 %) |
| `location` | 1607 (98,95 %) | 17 | 936 (98,22 %) | 671 (100,00 %) |
| `age_years` | 72 (4,43 %) | 1552 | 71 (7,45 %) | 1 (0,15 %) |
| `source` | 1624 (100,00 %) | 0 | 953 (100,00 %) | 671 (100,00 %) |
| `url` | 913 (56,22 %) | 711 | 275 (28,86 %) | 638 (95,08 %) |
| `extraction_date` | 1624 (100,00 %) | 0 | 953 (100,00 %) | 671 (100,00 %) |
| `total_m2` | 953 (58,68 %) | 671 | 949 (99,58 %) | 4 (0,60 %) |
| `unspecified_area_m2` | 0 (0,00 %) | 1624 | 0 (0,00 %) | 0 (0,00 %) |
| `half_bathrooms` | 796 (49,01 %) | 828 | 795 (83,42 %) | 1 (0,15 %) |
| `sector` | 232 (14,29 %) | 1392 | 170 (17,84 %) | 62 (9,24 %) |
| `parish` | 1221 (75,18 %) | 403 | 550 (57,71 %) | 671 (100,00 %) |
| `location_raw` | 1607 (98,95 %) | 17 | 936 (98,22 %) | 671 (100,00 %) |
| `title` | 1151 (70,87 %) | 473 | 480 (50,37 %) | 671 (100,00 %) |
| `description` | 1282 (78,94 %) | 342 | 856 (89,82 %) | 426 (63,49 %) |
| `listing_id` | 1624 (100,00 %) | 0 | 953 (100,00 %) | 671 (100,00 %) |
| `hoa_fee_usd` | 771 (47,48 %) | 853 | 769 (80,69 %) | 2 (0,30 %) |
| `floors` | 199 (12,25 %) | 1425 | 157 (16,47 %) | 42 (6,26 %) |
| `private_community` | 156 (9,61 %) | 1468 | 128 (13,43 %) | 28 (4,17 %) |
| `security` | 265 (16,32 %) | 1359 | 249 (26,13 %) | 16 (2,38 %) |
| `garden` | 331 (20,38 %) | 1293 | 310 (32,53 %) | 21 (3,13 %) |
| `property_condition` | 80 (4,93 %) | 1544 | 54 (5,67 %) | 26 (3,87 %) |

### Alertas de calidad

| Categoría | Plusvalía | iCasas | Total |
| --- | ---: | ---: | ---: |
| Precios | 22 | 17 | 39 |
| Superficies | 55 | 0 | 55 |
| Alícuotas | 274 | 0 | 274 |
| Ubicaciones | 266 | 0 | 266 |

Las cercas exteriores de Tukey se recalcularon por tipo de vivienda sobre el conjunto combinado. Por eso los 22 precios señalados de Plusvalía se comparan con umbrales distintos a los de su auditoría individual. Las demás alertas marcan superficies que superan el total publicado, alícuotas cero o que igualan o superan el precio y ubicaciones ausentes o demasiado generales. Los conteos son alertas y pueden solaparse en una misma fila. No hubo imputación, corrección, deduplicación física ni normalización geográfica.
