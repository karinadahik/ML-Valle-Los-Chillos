# Arquitectura del proyecto

La ingeniería de datos se reproduce localmente con scripts modulares. Las rutas se resuelven desde la raíz del proyecto con `pathlib`.

| Ruta | Responsabilidad |
| --- | --- |
| `src/scraping/` | Inspección de HTML guardado manualmente, extracción por portal y consolidación. |
| `src/geolocation/` | Normalización geográfica, diagnósticos cartográficos y cierre territorial. |
| `src/cleaning/` | Auditoría, limpieza, comparación de pares y construcción del dataset final. |
| `config/` | Catálogo geográfico y configuración local sin secretos. |
| `tests/` | Pruebas de cada componente de ingeniería de datos. |
| `docs/` | Métodos, diccionario de datos, resultados y registro histórico de prompts. |
| `notebooks/` | Notebook principal de Colab, con análisis, pipeline e informe académico. |

`data/raw_html/` conserva el HTML original, `data/raw/` aloja las extracciones, `data/geospatial/` la cartografía autorizada y `data/interim/` los resultados intermedios y registros de trazabilidad. `data/processed/` contiene el dataset final y su archivo de grupos. Estos insumos y salidas permanecen fuera de Git.

El notebook concentrará la exploración, el preprocesamiento, la selección de variables, el entrenamiento, la optimización, la evaluación y las visualizaciones. Para la validación, el dataset y los grupos se vinculan mediante `source + listing_id`. Cada grupo preventivo debe permanecer íntegro en una misma partición. El [cierre de ingeniería](dataset_final.md) documenta las limitaciones y la reproducción.
