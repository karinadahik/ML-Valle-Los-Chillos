# Consolidación de Plusvalía — Fase 1.6

La consolidación reúne los CSV completos de diez búsquedas originadas en 38 HTML. La entrada es una lista cerrada de los diez nombres autorizados en `data/raw/`. Los CSV piloto y los registros JSON de extracción quedan fuera.

## Procedimiento reproducible

Desde la raíz del proyecto, ejecuta en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.consolidar_plusvalia
```

El comando valida que cada CSV tenga las 27 columnas del Master en el orden oficial. Los campos se leen primero como texto y se convierten a los tipos anulables de pandas usados por el extractor. `listing_id` permanece como texto y los campos vacíos permanecen nulos. El CSV de salida no almacena metadatos de tipos. Al releerlo con pandas, indica `dtype={"listing_id": "string"}` para preservar sus dígitos.

Los DataFrames se unen mediante `pd.concat()`. El registro conserva nombre de archivo, conteo y SHA-256 de cada entrada. Las referencias a un registro usan su ordinal en el CSV, sin contar el encabezado. Las salidas son `data/interim/plusvalia_consolidado.csv` y `data/interim/plusvalia_consolidado_registro.json`, excluidas de Git. Una nueva ejecución regenera ambas salidas.

## Resultados verificados

| Archivo de entrada | Registros |
| --- | ---: |
| `plusvalia_raw.csv` | 303 |
| `plusvalia_conocoto_raw.csv` | 259 |
| `plusvalia_sangolqui_raw.csv` | 132 |
| `plusvalia_alangasi_raw.csv` | 62 |
| `plusvalia_amaguana_raw.csv` | 7 |
| `plusvalia_armenia_raw.csv` | 107 |
| `plusvalia_fajardo_raw.csv` | 6 |
| `plusvalia_la_merced_raw.csv` | 3 |
| `plusvalia_ruminahui_raw.csv` | 17 |
| `plusvalia_san_rafael_raw.csv` | 57 |
| **Total** | **953** |

El CSV producido contiene **953 filas y 27 columnas**, con **821 casas y 132 departamentos**. Los diez CSV originales conservaron sus hashes. No se encontraron IDs repetidos por `source` y `listing_id`, copias exactas de las 27 columnas ni grupos con valores en conflicto. Si aparecen en otra ejecución, el registro identifica sus filas y las columnas en conflicto, y las filas se conservan para revisión. La consolidación no resuelve duplicados por identidad física.

### Cobertura por columna

| Columna | Presentes | Faltantes | Cobertura |
| --- | ---: | ---: | ---: |
| `price_usd` | 953 | 0 | 100,00 % |
| `property_type` | 953 | 0 | 100,00 % |
| `construction_m2` | 912 | 41 | 95,70 % |
| `land_m2` | 197 | 756 | 20,67 % |
| `bedrooms` | 927 | 26 | 97,27 % |
| `bathrooms` | 939 | 14 | 98,53 % |
| `parking` | 907 | 46 | 95,17 % |
| `location` | 936 | 17 | 98,22 % |
| `age_years` | 71 | 882 | 7,45 % |
| `source` | 953 | 0 | 100,00 % |
| `url` | 275 | 678 | 28,86 % |
| `extraction_date` | 953 | 0 | 100,00 % |
| `total_m2` | 949 | 4 | 99,58 % |
| `unspecified_area_m2` | 0 | 953 | 0,00 % |
| `half_bathrooms` | 795 | 158 | 83,42 % |
| `sector` | 170 | 783 | 17,84 % |
| `parish` | 550 | 403 | 57,71 % |
| `location_raw` | 936 | 17 | 98,22 % |
| `title` | 480 | 473 | 50,37 % |
| `description` | 856 | 97 | 89,82 % |
| `listing_id` | 953 | 0 | 100,00 % |
| `hoa_fee_usd` | 769 | 184 | 80,69 % |
| `floors` | 157 | 796 | 16,47 % |
| `private_community` | 128 | 825 | 13,43 % |
| `security` | 249 | 704 | 26,13 % |
| `garden` | 310 | 643 | 32,53 % |
| `property_condition` | 54 | 899 | 5,67 % |

### Alertas para limpieza

| Categoría | Alertas | Regla y resultado |
| --- | ---: | --- |
| Precios | 20 | Precios fuera de las cercas exteriores de Tukey por tipo de vivienda, a tres rangos intercuartílicos de los cuartiles. Se registran también precios ausentes, no positivos o no finitos si aparecen. |
| Superficies | 55 | El área cubierta o de terreno supera la superficie total publicada. También se comprueban valores no positivos o no finitos. |
| Alícuotas | 274 | 270 ceros publicados con significado pendiente y 4 importes que igualan o superan el precio de venta. También se comprueban valores negativos y no finitos. |
| Ubicaciones | 266 | 249 registros con zona general Los Chillos y sin sector ni parroquia, y 17 sin ubicación. También se comprueban nombres fuera del catálogo y discrepancias con la ubicación registrada. |

Los conteos son alertas y una fila puede acumular más de una. Las reglas señalan datos para revisar y no certifican errores. El proceso preserva los valores y las filas, sin imputación, corrección ni eliminación.
