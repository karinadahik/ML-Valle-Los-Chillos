# Fase 4.2.1 — Validación complementaria de duplicados físicos

## Cobertura y evidencia documental

| Portal | HTML | Apariciones | Claves distintas | Claves cruzadas con el dataset | Claves fuera del dataset |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plusvalía | 38 | 957 | 957 | 953 | 4 |
| iCasas | 23 | 674 | 673 | 671 | 2 |
| Total | 61 | 1.631 | 1.630 | 1.624 | 6 |

Las 1.624 claves `source + listing_id` tuvieron al menos una referencia multimedia en los HTML y el cruce no registró incidencias. `postingId` y `item_id` identifican publicaciones dentro de cada portal. En Plusvalía, `alphanumeric_key` produjo 953 códigos compactos distintos y `postingCode` produjo 799 ocurrencias compactas, con ocho valores repetidos. Su alcance comercial no quedó verificado. Ninguno se pudo identificar como clave física inequívoca de una unidad o como clave compartida entre ambos portales. Los metadatos DOM `sku`, `productID` e `identifier` no aportaron códigos adicionales. Los campos estructurados de proyecto se comprobaron por presencia; no se interpretaron como identificadores unitarios.

Se revisaron los 13 altos, con siete galerías compartidas y seis sin referencias comunes. Se auditaron los 19 pares señalados y dos pares adicionales detectados en los enlaces incompletos de grupos. En los **21** se reutiliza al menos una referencia multimedia en otras fichas. Las referencias del CDN identifican recursos publicados. Su reutilización puede reflejar una plantilla de proyecto o una republicación. En los cruces entre portales persiste el problema de rutas y CDN distintos. Los dos pares que alcanzaron los cortes textuales altos mantienen discrepancias de baños. El registro detalla las señales y discrepancias de los diez mejores cruces. Las evidencias obtenidas fueron insuficientes para confirmar identidad física.

## Comparación de métodos

Se conservó el universo de 1.317.876 pares y el resto de las reglas del detector. Se sustituyó únicamente la representación textual por TF-IDF `char_wb` de 3 a 5 caracteres y coseno. Ambas representaciones excluyen expresiones comerciales frecuentes. Se mantuvieron los cortes previos como referencia diagnóstica, aunque las escalas de coseno de ambos modelos no son directamente equivalentes.

| Resultado | Palabras | Caracteres |
| --- | ---: | ---: |
| Candidatos totales | 42.375 | 44.546 |
| Prioridad alta o media | 179 | 604 |
| Prioridad alta | 13 | 13 |

Los caracteres recuperaron 12.489 pares previamente descartados, incluidos 82 que ingresaron a prioridad media, y dejaron fuera 10.318 candidatos previos. Entre los altos, 12 se mantuvieron, uno pasó a media y un medio pasó a alta. La recuperación adicional justifica priorizar nuevos casos para revisión manual. La salida no constituye una adjudicación de identidad. No se ejecutó Levenshtein porque añadiría otra medición textual sin aportar una referencia independiente de la unidad.

## Controles sintéticos

Con semilla 421 se seleccionaron 64 fichas base con texto y atributos comparables. Se reservaron 32 para ajuste exploratorio y 32 diferentes para evaluación. Por ficha se generó una variante positiva con cambios de ID, precio, texto y campos nulos, y una negativa con texto comercial parcialmente compartido y distinta distribución, baños y superficie. Los controles se generaron en memoria dentro de cada conjunto y no se incorporaron al dataset real. Cada representación se calculó dentro de su conjunto con reglas fijas. El conjunto reservado no se utilizó para seleccionar cortes.

| Conjunto | Método | Positivos recuperados | Positivos alta/media | Negativos recuperados | Negativos alta/media |
| --- | --- | ---: | ---: | ---: | ---: |
| Ajuste exploratorio | Palabras | 32/32 | 32/32 | 32/32 | 28/32 |
| Ajuste exploratorio | Caracteres | 32/32 | 32/32 | 32/32 | 29/32 |
| Evaluación reservada | Palabras | 32/32 | 32/32 | 32/32 | 26/32 |
| Evaluación reservada | Caracteres | 32/32 | 32/32 | 32/32 | 27/32 |

La recuperación cuenta todos los niveles y la clasificación distingue las prioridades. En evaluación, ambos métodos dieron prioridad alta a 16 positivos y a cero negativos. La gran proporción de negativos en prioridad media muestra que el procedimiento incorpora viviendas similares por diseño. Estos controles evalúan sensibilidad a las transformaciones simuladas. Su selección, la similitud inducida y la falta de etiquetas reales impiden extrapolar exactitud o tasas de error.

## Fotografías y revisión manual

No se encontraron archivos locales de fotografías en `data/` ni se verificó disponibilidad autorizada de imágenes de los anuncios. pHash y la distancia de Hamming requieren el contenido de las imágenes. No se implementaron ni se descargaron recursos.

La muestra contiene **27 pares distintos**: 13 altos originales, cuatro adicionales con galerías compartidas, cinco cruces entre portales y cinco recuperados por caracteres. El CSV muestra valores comparables, niveles, cosenos, discrepancias, referencias compartidas y el criterio documental pendiente. Las columnas `mi_decision`, `mi_evidencia` y `mis_notas` quedan listas para revisión. Las decisiones admiten «misma vivienda», «viviendas diferentes» o «indeterminado». La muestra es intencional y orientada a casos informativos.

## Reproducción

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.deduplicacion_complementaria
```

El procedimiento reutiliza las dependencias existentes y genera `data/interim/deduplicacion_complementaria_registro.json` y `data/interim/muestra_revision_manual.csv`. Las anotaciones previas se conservan para los pares que permanecen en la muestra.
