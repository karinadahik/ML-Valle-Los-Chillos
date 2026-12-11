# Fase 2.1 — Normalización geográfica

La entrada es `data/interim/dataset_consolidado.csv`. Las salidas son `data/interim/dataset_geografico.csv` y `data/interim/normalizacion_geografica_registro.json`. La ejecución conserva las 1624 filas y las 27 columnas en el mismo orden. Tras releer ambos CSV, se comprobó igualdad de las 24 columnas fuera del alcance, incluida `location_raw`, y que el SHA-256 de la entrada quedó intacto.

## Catálogo y fuentes locales

- La [delimitación del Master](prompts_scraping.md) en la Fase 1.3, sección 7, define seis parroquias de Quito, seis de Rumiñahui y los sectores La Armenia, Mirasierra y La Colina. Los sectores se mantienen sin relación parroquial asignada.
- La [auditoría de Plusvalía](auditoria_filtros_plusvalia.md) y la [inspección de iCasas](inspeccion_icasas.md) documentan los rótulos originales y el uso de formas acentuadas y sin acentuar en el portal. El catálogo admite estas equivalencias ortográficas mediante comparación Unicode, sin añadir apodos o nombres parecidos. Las rutas de portal quedan como evidencia contextual, sin convertirse en alias de texto libre.
- `Los Chillos` y los demás nombres generales declarados en el catálogo sirven como contexto. No dan lugar a asignaciones de parroquia o sector.

## Reglas de decisión

Se comparan `location`, `location_raw`, `sector` y `parish` con el catálogo. Se buscan menciones en `title` y `description` mediante patrones con límites de palabra. La comparación ignora mayúsculas, tildes y espacios repetidos. Cada mención conserva su campo, nombre canónico y contexto. Se distinguen afirmaciones explícitas de ubicación, referencias de cercanía y menciones sin contexto. El registro no copia títulos ni descripciones.

| Confianza | Evidencia y acción |
| --- | --- |
| Alta | Coincidencia exacta en `location_raw` o en el campo tipado correspondiente, sin contradicciones. Permite llenar un campo vacío o escribir la forma canónica de un valor equivalente. |
| Media | Coincidencia en `location` sin respaldo estructurado adicional o afirmación explícita en texto. Se registra para revisión. |
| Baja | Referencia de cercanía, mención sin contexto, ausencia de candidatos o contradicción. Se conservan los valores anteriores. |

Los niveles son reglas de decisión cualitativas. Si existen dos candidatos efectivos del mismo tipo o el tipo declarado contradice el catálogo, se detienen todas las asignaciones automáticas de ese anuncio. Una parroquia y un sector pueden coexistir como evidencias independientes. Un valor existente que no sea equivalente al propuesto, incluida una zona general, se conserva.

## Resultados

Se completó `parish` con **Sangolquí** para el anuncio de Plusvalía `151064531`, respaldado por `location_raw`. Es la única modificación. Se conservaron **71 anuncios con contradicciones** y **223 sin candidato**. Otros **1.329** quedaron sin cambios y con algún candidato. El registro contiene una entrada por anuncio con valores anteriores y resultantes, candidatos, asignaciones, método, confianza y contradicciones.

| Grupo | Campo | Presentes antes | Presentes después | Coincidencias con el catálogo |
| --- | --- | ---: | ---: | ---: |
| Global (1624) | `location` | 1607 (98,95 %) | 1607 (98,95 %) | 1358 → 1358 |
| Global (1624) | `sector` | 232 (14,29 %) | 232 (14,29 %) | 232 → 232 |
| Global (1624) | `parish` | 1221 (75,18 %) | 1222 (75,25 %) | 1221 → 1222 |
| Plusvalía (953) | `location` | 936 (98,22 %) | 936 (98,22 %) | 687 → 687 |
| Plusvalía (953) | `sector` | 170 (17,84 %) | 170 (17,84 %) | 170 → 170 |
| Plusvalía (953) | `parish` | 550 (57,71 %) | 551 (57,82 %) | 550 → 551 |
| iCasas (671) | `location` | 671 (100,00 %) | 671 (100,00 %) | 671 → 671 |
| iCasas (671) | `sector` | 62 (9,24 %) | 62 (9,24 %) | 62 → 62 |
| iCasas (671) | `parish` | 671 (100,00 %) | 671 (100,00 %) | 671 → 671 |

La cobertura de presencia incluye ubicaciones generales. La última columna cuenta solo valores equivalentes a parroquias o sectores del catálogo. La normalización no geocodifica ni valida la ubicación física.

## Ejecución local

Desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.normalizar_ubicaciones
```

Pasaron ocho pruebas. La ejecución usa solo archivos locales y no usa coordenadas, APIs, solicitudes HTTP, LLM por registro ni dependencias nuevas.
