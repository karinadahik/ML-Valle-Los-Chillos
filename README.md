# Machine Learning inmobiliario en el Valle de Los Chillos

Proyecto académico sobre casas y departamentos anunciados en venta en el Valle de Los Chillos, Ecuador. El conjunto final reúne anuncios elegibles de Plusvalía e iCasas. La identidad física de las viviendas no se verificó de manera independiente.

## Ingeniería de datos

- `src/scraping/` inspecciona HTML obtenido manualmente y extrae los anuncios por portal.
- `src/geolocation/` normaliza la ubicación y audita la pertenencia al ámbito de estudio.
- `src/cleaning/` audita, limpia, compara anuncios y construye la entrega final.
- `tests/`, `config/` y `docs/` conservan las pruebas, la configuración y la metodología.

Consulta la [arquitectura](docs/arquitectura.md), el [flujo de datos](docs/construccion-dataset.md), el [cierre](docs/dataset_final.md) y el [diccionario de variables](docs/diccionario_datos.md).

## Reproducción local

Desde la raíz del proyecto, en PowerShell, con Python 3.13 y los insumos locales autorizados:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.construir_dataset_final
```

La etapa de Machine Learning se realizará en un notebook principal de Colab bajo `notebooks/`. Incorporará la exploración, el preprocesamiento, la selección de variables, el entrenamiento, la optimización, la evaluación y las visualizaciones. Utilizará `dataset_final.csv` y `grupos_preventivos.csv` para separar conjuntos y realizar validación cruzada por grupos. La cartografía, los HTML y los archivos de datos permanecen locales. Su reutilización exige comprobar los permisos de las fuentes.

## Colaboración

`main` mantiene la versión estable. `feature/data-engineering` reúne la ingeniería de datos y `feature/machine-learning` el análisis y el modelado. Las propuestas de integración se revisan mediante pull requests.
