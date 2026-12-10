# Cierre de ingeniería de datos

## Resultados

Se contabilizaron una sola vez las **1.624 claves** de entrada. La entrega para modelado contiene **1.401 anuncios con 27 columnas**. Hay 216 pendientes, siete reservas por duplicación probable y cero excluidos de origen. El recuento corresponde a publicaciones. No estima directamente cuántas viviendas físicas distintas existen.

| Portal | Casas | Departamentos | Total final |
| --- | ---: | ---: | ---: |
| Plusvalía | 635 | 101 | 736 |
| iCasas | 567 | 98 | 665 |
| Total | 1.202 | 199 | 1.401 |

Las siete reservas corresponden a los pares 1, 2, 5, 12, 13, 21 y 22. Tres afectaron anuncios previamente pendientes y cuatro al conjunto limpio. Una reserva conserva la clave de origen, el representante documental y el estado anterior. En el par 1, el representante también permanece pendiente por elegibilidad. La regla prioriza elegibilidad, completitud de atributos para análisis, cobertura documental y finalmente orden de clave para desempate. En el par 22 se mantuvo `151720666` (Plusvalía) y se reservó `ac6d-a26e-19c499a-69362c485c11-787f` (iCasas), con 13 frente a ocho atributos utilizables presentes. El JSON documenta los 27 pares individualmente, incluidas sus discrepancias, referencias compartidas y resultado documental. La revisión fue asistida y carece de confirmaciones físicas independientes.

## Correcciones y cobertura

Se anularon 31 superficies construidas inconsistentes con el área total y cuatro alícuotas iguales al precio de venta. Los precios de venta corroborados de esos cuatro anuncios se mantuvieron. En iCasas, el HTML registra USD 350 y USD 580 bajo Venta, pero no aporta confirmación suficiente de que sean el importe completo. Ambos anuncios quedaron pendientes. El precio nominal de USD 1 se mantuvo pendiente. Los demás valores extremos plausibles se conservaron.

En la entrega, `title`, `description`, `url` y `location_raw` quedan nulos como medida de minimización. Las columnas geográficas solo admiten topónimos del catálogo. Los registros históricos locales conservan la información necesaria para reproducir la construcción. El [diccionario de datos](diccionario_datos.md) detalla las unidades y faltantes de las 27 columnas. La parroquia tiene 13,28 % de faltantes y el sector 83,51 %. La pertenencia al ámbito se evaluó mediante evidencia documental. Sigue habiendo vacíos y ambigüedad territorial dentro del conjunto elegible.

## Grupos y reutilización

`grupos_preventivos.csv` corresponde exactamente al dataset final por `source + listing_id`. Hay 1.202 grupos individuales y 76 grupos con varios anuncios: 50 de tamaño 2, 17 de 3, cuatro de 4, uno de 5, dos de 6, uno de 7 y uno de 8. Los grupos preventivos deben permanecer juntos al separar entrenamiento, prueba y validación cruzada. Su alcance depende de los pares detectados y puede dejar duplicados sin enlazar. El identificador de grupo sirve para organizar la evaluación.

Los CSV, HTML, cartografía y registros intermedios quedan fuera de Git. La minimización en la entrega reduce la exposición de texto libre y direcciones. Para reutilizar o compartir los datos se deben comprobar las condiciones de los portales y de la cartografía. Los CSV de trabajo pendientes y las reservas quedan separados de la entrega de modelado.

## Reproducción

Desde la raíz del proyecto, con el entorno virtual y los insumos locales de las fases previas:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/cleaning -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.cleaning.construir_dataset_final
```

La ejecución genera `dataset_final.csv` y `grupos_preventivos.csv` en `data/processed/`, y `dataset_pendiente_final.csv`, `duplicados_reservados.csv` y `construccion_final_registro.json` en `data/interim/`. El [registro de prompts](prompts_scraping.md) conserva el historial y el script de esta fase incluye su prompt como comentario.
