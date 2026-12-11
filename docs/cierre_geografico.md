# Fase 2.8 — Cierre de la normalización geográfica

Se revisaron 12 propuestas textuales y cinco de OSM. Las 17 corresponden a pares anuncio–campo distintos. Se cotejaron las claves y hashes con los CSV usados en los diagnósticos. La conciliación conserva los nulos sin respaldo suficiente y los valores previos salvo la reversión autorizada.

Se aplicó **La Colina** como sector del anuncio de Plusvalía `148616852`, por ubicación explícita en el título y en la descripción del HTML. En `151064531` se revirtió Sangolquí a nulo únicamente en `parish`: el rótulo y la taxonomía de la ficha indican Sangolquí y la descripción afirma Cotogchoa. Las cinco propuestas OSM quedaron pendientes por falta de corroboración individual suficiente. Las otras once propuestas textuales tampoco superaron la regla de adjudicación. No se derivaron parroquias a partir de sectores ni se usaron precios.

El registro asigna estados por clave `source + listing_id`: **1.329 confirmadas dentro del catálogo**, **276 desconocidas o ambiguas**, **19 contradictorias** y **0 posibles fuera del ámbito** con los indicadores evaluados. La categoría confirmada refleja evidencia compatible con el catálogo y no certifica una ubicación física. El indicador de posible exclusión territorial solo se activa con los nombres explícitos fuera de ámbito ya reconocidos por el extractor; cero alertas no acredita que todos los inmuebles estén dentro.

| Grupo | Ubicación antes → después | Sector antes → después | Parroquia antes → después |
| --- | ---: | ---: | ---: |
| Global (1624) | 1607 → 1607 | 232 → 233 | 1222 → 1221 |
| Plusvalía (953) | 936 → 936 | 170 → 171 | 551 → 550 |
| iCasas (671) | 671 → 671 | 62 → 62 | 671 → 671 |

El denominador de cobertura es cada grupo. El JSON incluye porcentajes, valores anteriores y resultantes, candidatos y evidencia de los diagnósticos.

## Experimentos y limitaciones

- **2.1 y 2.2.** La regla estricta incorporó una parroquia. El refinamiento distinguió cercanía de ubicación efectiva y dejó 12 candidatos de confianza media para revisión. La única parroquia añadida en 2.1 se revirtió en el cierre.
- **2.3 y 2.4.** El cotejo de fichas no verificó una parroquia nueva para ninguno de los 132 casos con sector registrado. La auditoría identificó 130 referencias efectivas entre 402 casos sin parroquia. La presencia de una dirección o campos de coordenadas no acreditó precisión.
- **2.5 a 2.7.** El piloto local pasó de una a cinco propuestas en la cohorte de 130. El modo ampliado cubrió 402 objetivos y 45 controles, ninguno resuelto, por lo que no se estimó concordancia. El ID `151124093` perdió su propuesta al incorporar una vía que no queda contenida en una parroquia. Las cabeceras censales sin desglose y la ausencia de polígonos utilizables para varias parroquias limitaron el cruce.

## Reproducción

Desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.cerrar_normalizacion
```

Salidas: `data/interim/dataset_geografico_final.csv` y `data/interim/cierre_geografico_registro.json`. Se verificaron las 1.624 filas y 27 columnas. No hubo geocodificación nueva ni cambios en los originales.
