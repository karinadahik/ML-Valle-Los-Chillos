# Arquitectura modular

`src/` contiene paquetes importables. Cada módulo recibe insumos explícitos y produce resultados para la siguiente etapa. Los notebooks coordinan las llamadas a funciones, revisan salidas y documentan hallazgos. Usa rutas relativas y `pathlib` desde una raíz explícita para que el flujo pueda ejecutarse en distintos equipos.

| Módulo | Entrada prevista | Responsabilidad |
| --- | --- | --- |
| `src/scraping/` | HTML local | Inspección de estructura y extracción independiente por portal con Beautiful Soup. |
| `src/geolocation/` | Registros extraídos y referencias geográficas autorizadas | Geolocalización, verificación de pertenencia al área y normalización de sectores. |
| `src/cleaning/` | Registros extraídos y resultados de geolocalización | Limpieza con pandas, detección de duplicados y consolidación. |
| `src/preprocessing/` | Dataset consolidado | Preparación de datos para el modelado en una fase posterior. |
| `src/modeling/` | Datos preparados | Entrenamiento de modelos en una fase posterior. |
| `src/evaluation/` | Modelos y datos de evaluación | Cálculo de métricas y evaluación en una fase posterior. |

`tests/` reserva espacios para verificar scraping, geolocalización y limpieza. `config/` aloja configuración compartida sin secretos. `models/` aloja artefactos locales de modelado. `reports/figures/` y `reports/metrics/` alojan las salidas de análisis y evaluación.

## Plan de notebooks

| Notebook previsto | Finalidad |
| --- | --- |
| `01_scraping.ipynb` | Revisar el HTML local y ejecutar los extractores por portal. |
| `02_geolocation.ipynb` | Ejecutar la geolocalización y revisar sectores y casos pendientes. |
| `03_cleaning.ipynb` | Ejecutar la limpieza, revisar duplicados y consolidar el dataset. |
| `04_eda.ipynb` | Explorar el dataset consolidado. |
| `05_preprocessing.ipynb` | Ejecutar la preparación de datos para modelado. |
| `06_modeling.ipynb` | Ejecutar el entrenamiento de modelos. |
| `07_evaluation.ipynb` | Evaluar modelos y revisar métricas. |
