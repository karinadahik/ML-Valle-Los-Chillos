# Fase 3.1 — Auditoría de calidad y limpieza

Se verificaron 1.624 filas, 27 columnas, tipos anulables e IDs por portal. Se cotejó la trazabilidad de ubicación, sector y parroquia por clave y se leyeron los 61 HTML locales. Se cruzaron 416 anuncios con alertas numéricas. Los CSV originales conservaron sus hashes.

El registro incluye cobertura de las 27 variables, faltantes por anuncio, comprobación de duplicados y estadísticas numéricas separadas por tipo, con media, extremos, percentiles 1, 25, 50, 75 y 99, e IQR. Las cercas exteriores usan tres IQR. Se omiten si el IQR es cero o hay menos de cuatro valores finitos. Para precio se reutilizan las cercas de consolidación y se señala además un precio nominal de USD 1. Las medianas son USD 136.750 en casas y USD 83.000 en departamentos.

| Clasificación | Hallazgos | Acción propuesta |
| --- | ---: | --- |
| Extremo publicado y reproducido en campo estructurado | 253 | Conservar |
| Inconsistencia confirmada entre valores estructurados | 35 | Revisar |
| Alícuota cero confirmada | 270 | Revisar su significado |
| Evidencia insuficiente | 34 | Revisar |
| Precio nominal de USD 1 confirmado | 1 | Revisar |
| Ámbito no verificado | 295 | Revisar |

Entre las alertas de consolidación se revisaron 39 precios extremos, 55 comparaciones de superficies, 270 alícuotas cero y 4 alícuotas iguales o superiores al precio. El registro distingue valores recuperados de campos estructurados y valores reconstruidos por reglas de texto. No se confirmó una corrección numérica inequívoca en estos datos. Las reglas permiten proponer corrección con evidencia estructurada única y positiva cuando corresponda, o nulo si se confirma un dato inválido. Un outlier por sí solo no justifica exclusión. Los faltantes permanecen nulos.

La geografía se conserva como estado metodológico del cierre: 1.329 anuncios compatibles con el catálogo del ámbito, 276 desconocidos y 19 contradictorios. Los 295 restantes se agrupan para revisión territorial; no se infiere su exclusión física.

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.auditar_calidad
```

La única salida de datos es `data/interim/auditoria_calidad_registro.json`. Los conteos son hallazgos por anuncio y variable, con posibles solapamientos.
