# Fase 3.2 — Limpieza reproducible del dataset

La limpieza cruza el CSV geográfico final, los registros de auditoría y cierre y 61 HTML locales por `source` y `listing_id`. El registro de limpieza identifica las tres entradas mediante SHA-256 y documenta por clave la decisión territorial, la verificación del precio, las señales de origen y los cambios de valor. Solo se guardan nombres geográficos públicos, indicadores y datos numéricos de la revisión.

## Reglas de decisión

- Se revisan las 416 fichas con alertas numéricas. Una medida con dominio inválido puede pasar a nulo si no hay un valor recuperable. Una corrección requiere un valor estructurado único y compatible con la variable y sus unidades. Los extremos plausibles y las discrepancias de superficies o alícuotas publicadas quedan en los CSV y se registran para revisión. No se confirmó un error numérico sistemático que justificara cambiar los extractores.
- El precio se contrasta con el monto en USD asociado a la operación Venta en la ficha. Una ficha mixta puede conservarse si el precio de venta está verificado. El USD 1 señalado como nominal en la auditoría queda pendiente si no hay un precio de venta verificable. Las fichas identificadas exclusivamente con una operación distinta se separarían en excluidos.
- Una alícuota cero requiere una declaración inequívoca de ausencia de cuota. Sin confirmación, el valor pasa a nulo. Una mención contradictoria a una cuota positiva impide conservar el cero.
- La taxonomía individual y las menciones de ubicación efectiva se contrastan con el catálogo y el cierre. El filtro solo corrobora una mención individual explícita al Valle de Los Chillos. Las referencias de cercanía quedan fuera de esa evidencia. Si hay respaldo para el ámbito, la ficha puede conservarse con parroquia nula o contradictoria. El reconocimiento de localidades explícitamente fuera del ámbito es limitado y los casos no verificables quedan pendientes.
- El ID `145012420` queda pendiente. La taxonomía individual y el filtro apuntan a Rumiñahui, pero el título menciona el norte de Quito. La combinación no permite confirmar la pertenencia territorial ni justificar una exclusión. Se conserva el precio de venta verificado y la ubicación final previa.

## Resultados verificados

| Portal | Casas limpias | Departamentos limpios | Casas pendientes | Departamentos pendientes | Excluidos |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plusvalía | 635 | 101 | 186 | 31 | 0 |
| iCasas | 573 | 98 | 0 | 0 | 0 |
| Total | 1.208 | 199 | 186 | 31 | 0 |

El dataset limpio tiene 1.407 filas, el de revisión 217 y el de exclusión 0. Los tres tienen las mismas 27 columnas y las 1.624 claves originales aparecen exactamente una vez. De los 295 anuncios con incertidumbre previa, se conservaron 78 con evidencia suficiente para el ámbito, incluidos 19 con contradicciones internas. Entre los 217 pendientes hay un precio nominal sin importe de venta verificable. La revisión territorial concentra el impacto en Plusvalía, con 217 de sus 953 fichas pendientes (22,77 %). Esta diferencia debe tenerse en cuenta al interpretar la representación de ambos portales en el conjunto limpio.

Se convirtieron 270 ceros de alícuota a nulo. Es la única variable modificada. En el conjunto limpio hay 1.407 precios (100 %), 1.221 parroquias (86,78 %), 233 sectores (16,56 %) y 381 alícuotas (27,08 %). El JSON incluye cobertura y faltantes de todas las variables para cada salida. Los casos pendientes quedan separados del conjunto que podrá utilizarse en fases posteriores.

## Ejecución local

Desde la raíz del proyecto en PowerShell, ejecuta las pruebas y luego genera las tres salidas CSV y `limpieza_registro.json` en `data/interim/`.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.limpiar_dataset
```
