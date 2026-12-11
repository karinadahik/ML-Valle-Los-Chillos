# Fase 4.1 — Detección de duplicados físicos

Se comparan las 1.407 fichas limpias y las 217 pendientes por `source + listing_id`. La fase valida las claves y las particiones contra los registros previos y graba los SHA-256 de sus entradas. El CSV de pares contiene las señales de comparación y el JSON añade el desglose por nivel, portales y método, los grupos potenciales, la muestra y el seguimiento de las inconsistencias. Se usan campos ya depurados y las salidas contienen identificadores, indicadores y puntuaciones sin copiar títulos, descripciones o direcciones.

## Comparación y confianza

La comparación vectorizada de todos los pares evita un bloqueo previo por parroquia. Los nulos no suman evidencia ni contradicción. Se compara cada superficie únicamente con la misma variable, pues el área total no equivale necesariamente a terreno o construcción. Para un par, las tolerancias de área son el mayor valor entre 3 m² y el 3 % de la mayor superficie (estrecha), o entre 8 m² y el 10 % (amplia). Dormitorios, baños completos, medios baños, estacionamientos y plantas se comparan por igualdad. Ubicación, sector y parroquia se comparan tras normalizar grafía. Precio (15 % del mayor), alícuota (USD 10) y antigüedad (un año) se muestran como apoyo y quedan fuera de las reglas de activación.

TF-IDF y coseno se calculan por separado para título y descripción usando palabras y bigramas. Se omiten números aislados, términos comerciales genéricos y términos presentes en menos de dos fichas o en más del 20 % del corpus textual de cada campo. Un campo sin términos aprovechables aporta cero al coseno. Los cortes son hipótesis iniciales para priorizar revisión.

- **Alta** requiere el mismo tipo, coseno de descripción ≥ 0,78 y de título ≥ 0,50, área de construcción o terreno dentro de tolerancia estrecha, al menos dos conteos iguales y ausencia de discrepancias de ubicación por parroquia o sector, de área amplia o de conteos.
- **Media** requiere descripción ≥ 0,50, o título ≥ 0,82 acompañado de descripción ≥ 0,28. También requiere un área en tolerancia estrecha con un conteo igual o ubicación coincidente, o bien ubicación y dos conteos iguales sin discrepancias numéricas. Un título muy parecido por sí solo había generado demasiados pares entre descripciones disímiles en la primera muestra.
- **Baja** requiere texto ≥ 0,28 con área en tolerancia amplia o ubicación y dormitorios coincidentes. También admite una huella numérica de área estrecha y dormitorios iguales si hay ubicación coincidente o un conteo adicional. Esa huella solo sirve para priorizar revisión.

Un tipo explícitamente distinto impide entrar al conjunto de candidatos. Las descripciones idénticas que aparecen en cuatro fichas o más y las unidades explícitamente numeradas con rótulos distintos rebajan la confianza a baja. Es un control parcial. Dos viviendas de un proyecto pueden usar la misma plantilla, especialmente si faltan identificadores de unidad. Las tres categorías son niveles de revisión, sin interpretación probabilística.

Los componentes de pares altos y medios reciben un ID preventivo para evaluar fugas entre entrenamiento y prueba. El JSON señala si todos los integrantes tienen respaldo directo par a par. Una cadena incompleta requiere revisión y no establece identidad física.

## Resultados y validación de la muestra

Se evaluaron **1.317.876 pares**. De los **42.375 candidatos**, 6.348 involucran al menos un anuncio pendiente. Entre los de nivel bajo, 13.754 se activaron por huella numérica, 28.406 por texto con apoyo y 36 se rebajaron por posible plantilla de proyecto.

| Portales | Alta | Media | Baja |
| --- | ---: | ---: | ---: |
| Plusvalía / Plusvalía | 3 | 52 | 12.259 |
| Plusvalía / iCasas | 0 | 52 | 7.698 |
| iCasas / iCasas | 10 | 62 | 22.239 |
| Total | 13 | 166 | 42.196 |

Los 179 pares altos y medios producen **92 grupos preventivos** con 245 anuncios. De esos grupos, 69 tienen respaldo directo entre todos sus integrantes y 23 contienen cadenas incompletas. El mayor tiene nueve anuncios.

Se revisaron las señales de seis pares por nivel y seis descartados comparables adicionales, con semilla 41. En los seis altos, las descripciones alcanzaron coseno 1 y coincidieron construcción y dormitorios. Aun así, una descripción idéntica puede ser una plantilla. En los seis medios hubo apoyo de superficie y descripción, incluido un par con discrepancias de parroquia y baños. Los bajos incluyeron coincidencias puramente numéricas y texto de título parecido con características discrepantes. Entre los descartados hubo un par cercano en construcción y dormitorios, con baños distintos y coseno de descripción de 0,0316. La revisión comprueba que las reglas se aplican como se documentaron. La identidad física de los pares y las tasas de error quedan por validar con evidencia independiente.

Los IDs `151290646`, `151306426` y `151200090` forman tres pares bajos. Comparten San Rafael, USD 295.000, 308 m² de construcción y 567 m² de terreno. El coseno de descripción varía entre 0,2861 y 0,4873. El ID `151306426` declara tres baños frente a cuatro en los otros dos. Entre estos últimos, los estacionamientos difieren (tres frente a dos). Se registran como hipótesis de revisión.

Las **35 inconsistencias confirmadas** siguen presentes: 31 superficies superan su total y cuatro alícuotas igualan o superan el precio. Ningún valor se modificó en esta fase.

## Reproducción local

NumPy ya estaba presente en el entorno virtual. Se añadió Scikit-learn para TF-IDF y coseno y se fijaron las versiones de ambos en `requirements.txt`. Las bibliotecas instaladas por pip junto con Scikit-learn son dependencias transitivas. Desde la raíz del proyecto ejecuta en PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.detectar_duplicados
```
