# Fase 4.2 — Validación de duplicados físicos

## Diseño y criterios

Se revisaron los **179 pares de confianza alta o media** de la detección y se contrastaron con los 61 HTML locales. Se compararon referencias de galería en `visiblePictures.pictures[*].url730x532` o `url360x266` de Plusvalía y en `img[data-src]`, `img[data-lazy]` o `img[src]` de iCasas. El procedimiento lee las referencias multimedia presentes en los HTML, excluye parámetros y recursos genéricos, y guarda solo conteos. Los HTML permiten observar referencias a recursos, pero no comparar contenido visual entre CDN ni identificar una vivienda mediante un identificador físico independiente.

La confirmación de una misma vivienda exigiría una referencia inequívoca a la unidad o evidencia independiente equivalente. Para confirmar viviendas diferentes se necesitaría, por ejemplo, verificar unidades distintas dentro del mismo proyecto. Los atributos publicados, las referencias multimedia y sus discrepancias no cumplieron por sí solos esos criterios. Una galería puede reutilizarse entre unidades y una misma vivienda puede tener galerías distintas.

## Resultados

Se revisaron **362 pares distintos** al combinar el censo de altos y medios, la muestra independiente, los enlaces faltantes de grupos y los tres pares de interés. La identidad quedó **indeterminada en los 362**. Entre los 179 del censo, 18 comparten alguna referencia de galería, incluidos siete altos y once medios.

La muestra independiente tiene **72 pares** y utiliza semilla 4202. En cada combinación de portales se seleccionaron ocho bajos, ocho descartados al azar y ocho descartados con alguna similitud textual, igual tipo y al menos una superficie comparable y cercana. El muestreo fue sin reemplazo y excluyó los pares de ajuste de 4.1 y los tres cruces de interés. Un descartado de iCasas compartió una referencia de galería. Es una señal de posible omisión, sin confirmación de falso negativo. La muestra es estratificada y parcialmente dirigida, por lo que no permite estimar exactitud ni tasas poblacionales de error.

Se conservaron los **92 grupos preventivos** y sus identificadores para la separación futura de entrenamiento, prueba y validación cruzada. Los 23 grupos incompletos tenían 108 enlaces sin respaldo directo alto o medio. Dos de esos enlaces compartían una referencia de galería. Ningún grupo quedó confirmado y los enlaces faltantes se registran por separado, sin extender evidencia por transitividad.

### Diferencias entre portales

De los 52 medios entre portales, solo dos satisfacen simultáneamente los cortes textuales de confianza alta. Ambos relacionan la ficha Plusvalía `148258161` con fichas distintas de iCasas y presentan discrepancia en baños, suficiente para impedir una asignación alta. La comparación de referencias multimedia es menos informativa entre portales porque los CDN y rutas son diferentes. La ausencia de candidatos altos no permite concluir que no haya anuncios cruzados de la misma vivienda.

iCasas aporta 22.239 pares bajos internos. De estos, **21.112** se activan por similitud textual con apoyo amplio, **1.099** por huella numérica y **28** por rebaja asociada a posible plantilla de proyecto. La regla de apoyo amplia domina el volumen y puede incluir viviendas cercanas, con características comunes o publicadas con lenguaje similar.

Los IDs `151290646`, `151306426` y `151200090` tienen 6, 8 y 8 referencias detectadas en sus galerías respectivas, sin referencias en común entre ellos. Se mantienen como indeterminados por falta de identificación de unidad y discrepancias en baños o estacionamientos. La alícuota publicada para `151200090` se trata en la revisión numérica.

### Propuestas sobre inconsistencias numéricas

| Hallazgo | Casos | Propuesta por anuncio |
| --- | ---: | --- |
| Construcción superior al área total | 31 | Convertir `construction_m2` a nulo para el análisis. Conservar el total como valor publicado, sin reinterpretar su unidad ni sustituir con él la construcción. |
| Alícuota igual al precio de venta | 4 | Convertir `hoa_fee_usd` a nulo. Conservar el precio objetivo porque el importe de Venta queda corroborado en el campo estructurado. |

El JSON detalla cada propuesta por portal e ID e incluye el valor previo, el nulo propuesto, la variable de contraste y los valores estructurados y reconstruidos. Las propuestas son cambios para una fase posterior. El precio nominal de USD 1 de `146955374` es un caso aparte de las 35 inconsistencias. Sigue pendiente y fuera del conjunto apto para entrenamiento por falta de un precio objetivo verificable.

### Estimación conservadora

El conteo operativo aplica únicamente reducciones confirmadas. Se mantienen **1.407 fichas limpias** o **1.624 fichas incluyendo las pendientes**. Como análisis de sensibilidad, si todos los grupos preventivos completos fueran duplicados, los conteos bajarían a 1.343 y 1.546 respectivamente. Ese escenario no incorpora los grupos incompletos ni los posibles duplicados fuera de los pares revisados. Los conteos son escenarios de trabajo, sin interpretación como cifras verificadas de viviendas únicas o límites estadísticos.

## Reproducción

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.validar_duplicados
```

Las salidas son `data/interim/duplicados_validados.csv` y `data/interim/validacion_duplicados_registro.json`.
