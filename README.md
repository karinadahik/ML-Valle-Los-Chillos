# Machine Learning inmobiliario en el Valle de Los Chillos

Proyecto académico para analizar el mercado de casas y departamentos en venta en el Valle de Los Chillos, Ecuador. La meta es consolidar entre 700 y 1.000 viviendas únicas dentro de la delimitación que proporcione el Chat Master.

## Configuración local

Desde la raíz del proyecto, en PowerShell, usa el Python del entorno virtual existente.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

En una copia nueva, crea primero el entorno con `python3.13 -m venv .venv`. Las dependencias previstas para Data Engineering son Beautiful Soup y pandas.

## Arquitectura

| Fase | Módulo o espacio | Responsabilidad |
| --- | --- | --- |
| Data Engineering | `src/scraping/` | Inspeccionar HTML obtenido manualmente y extraer anuncios con un extractor por portal. |
| Data Engineering | `src/geolocation/` | Geolocalizar viviendas y normalizar sectores según la delimitación aprobada. |
| Data Engineering | `src/cleaning/` | Validar y limpiar registros, detectar duplicados y consolidar viviendas únicas. |
| Data Science | `notebooks/`, `src/preprocessing/` | Explorar el dataset y preparar datos para el modelado en una fase posterior. |
| Machine Learning | `src/modeling/`, `src/evaluation/` | Entrenar y evaluar modelos en una fase posterior. |

El alcance actual es la arquitectura y la documentación de Data Engineering. Consulta el [diseño y plan de notebooks](docs/arquitectura.md) y el [flujo de construcción del dataset](docs/construccion-dataset.md).

## Colaboración

- `main` mantiene la versión estable y recibe primero la estructura inicial.
- `feature/data-engineering` reúne los cambios de scraping, geolocalización y limpieza.
- `feature/machine-learning` reúne el análisis y el modelado cuando se habilite esa fase.

Usa pull requests hacia `main`. Antes de cada commit o push, presenta los archivos incluidos y solicita autorización.
