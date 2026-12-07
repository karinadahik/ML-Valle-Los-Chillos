# Fase 2.7 — Optimización de geocodificación local

El modo `optimizado` conserva el piloto anterior y escribe un registro independiente. Procesa en memoria direcciones estructuradas de ambos portales, títulos y descripciones autorizadas. Solo compara componentes con nombres públicos del índice OSM. El registro no copia direcciones, texto ni coordenadas de anuncios.

Agrupa las geometrías viales por nombre normalizado y verifica que todos los segmentos plausibles, incluso disjuntos, queden enteros dentro de un único polígono y fuera del margen fronterizo de 30 m. No recorta los segmentos. Los homónimos no viales con geometrías disjuntas, las cabeceras sin desglose y las intersecciones sin topología verificada siguen pendientes. El cotejo por prefijo de los componentes textuales depende de la nomenclatura y el etiquetado de OSM y requiere revisión antes de asignar valores.

La muestra de control usa hasta cinco anuncios por portal y parroquia representada, ordenados por SHA-256 de la clave. La parroquia conocida se usa para elegir estratos y evaluar resultados, sin intervenir en la búsqueda. Se ejecutó sobre 61 HTML. Los hashes de los CSV originales, ambas capas y el registro 2.6 quedaron intactos.

| Evaluación | Fase 2.6 | Fase 2.7 |
| --- | ---: | ---: |
| Propuestas en la misma cohorte | 1/130 | 5/130 |
| Propuestas entre todos los anuncios sin parroquia | — | 5/402 |
| Controles resueltos | 0/20 | 0/45 |
| Cobertura parroquial potencial | 1223/1624 (75,31 %) | 1227/1624 (75,55 %) |

No puede calcularse la concordancia sin controles resueltos. En la cohorte común, los 103 casos previamente sin evidencia contrastan con 56 nombres sin coincidencia, 69 rechazos geométricos o topológicos y 5 propuestas. En los 402 objetivos hubo además 127 sin referencia y 145 con solo cercanía o ambigüedad. No hubo fallos de extracción registrados tras detectar una referencia efectiva, ni contradicciones entre parroquias aceptadas. El JSON desglosa también los motivos geométricos.

El ID `151124093` quedó sin propuesta. El barrio respalda Conocoto, pero la vía adicional no queda contenida en una sola parroquia. El piloto identificó cero geometrías inválidas para descartar entre las entidades nombradas elegibles que GDAL entregó a Python. GDAL sí advirtió de anillos y geometrías inesperadas durante la lectura. No se cuantificaron reparaciones o descartes internos del controlador.

Desde la raíz del proyecto:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.geocodificar_ubicaciones --modo optimizado
```

Pasaron 31 pruebas. La salida es `data/interim/geocodificacion_optimizada_registro.json`. Se aplicaron cero asignaciones.
