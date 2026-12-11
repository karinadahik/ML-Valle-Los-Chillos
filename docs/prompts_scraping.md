# Prompts de scraping

## Fase 1.1 — Inspección de HTML de Plusvalía

Se solicitaron inventario, nombres y tamaños de 11 HTML obtenidos manualmente y autorizados, inicialmente indicados en `data/raw_html/plusvalia/`. Las páginas corresponden a casas y departamentos en venta en Los Chillos.

1. Verificar Beautiful Soup y pandas en `.venv` e instalar las dependencias de `requirements.txt` solo si faltan.
2. Inspeccionar los dos primeros HTML. Identificar el contenedor repetido y sus etiquetas, clases, atributos y selectores CSS reales.
3. Buscar datos inmobiliarios estructurados en scripts o JSON. Identificar precio, tipo, ubicación, superficies, habitaciones, baños, estacionamientos, antigüedad, identificador y otros atributos no personales.
4. Comprobar la presencia y la autorización de uso de coordenadas de los inmuebles.
5. Contar los anuncios por archivo y comparar sus identificadores y estructura. Presentar una tabla de campos, selectores y ejemplos no personales.
6. Documentar el encargo y los resultados en `docs/prompts_scraping.md` y `docs/inspeccion_plusvalia.md`. Colocar cualquier script de inspección en `src/scraping/`, comentarlo en español e indicar el comando exacto para ejecutarlo desde VS Code.

La inspección se limita a archivos locales. El encargo excluye solicitudes HTTP, navegación automatizada, extracción de datos personales, modificación de los HTML, desarrollo del extractor definitivo, generación del CSV y operaciones de commit o push. La siguiente etapa queda pendiente de revisión.

## Prompt completo de la fase 1.2

```markdown
# Fase 1.2 — Validación completa de los HTML de Plusvalía

La inspección de las primeras dos páginas queda aprobada.

Antes de desarrollar el extractor definitivo, quiero ampliar la inspección a los 11 archivos HTML disponibles.

## Tareas

1. Organiza los 11 HTML dentro de data/raw_html/plusvalia/, conservando sus nombres originales y sin modificar su contenido. No sobrescribas archivos existentes.
2. Adapta el script inspeccionar_plusvalia.py para procesar los 11 archivos, ordenados por número de página.
3. Comprueba que todos mantienen la misma estructura DOM y JSON.
4. Cuenta los anuncios de cada página.
5. Compara los identificadores del DOM con los del estado precargado.
6. Identifica y contabiliza anuncios PROPERTY y DEVELOPMENT.
7. Calcula el total de casas y departamentos.
8. Detecta identificadores repetidos dentro de cada página y entre todas las páginas.
9. Calcula la cobertura absoluta y porcentual de cada campo inmobiliario identificado.
10. Comprueba que los significados y unidades de los campos CFT sean consistentes entre páginas y tipos de inmueble.
11. Compara el total de anuncios encontrados con los 304 anunciados por el portal.
12. Registra cualquier error de lectura, estructura inesperada o dato ambiguo. No omitas archivos silenciosamente.

## Restricciones

- Trabajar exclusivamente con archivos locales.
- No ejecutar JavaScript incorporado en los HTML.
- No realizar solicitudes HTTP.
- No extraer datos personales.
- No almacenar valores de coordenadas hasta confirmar su autorización y precisión.
- No imputar datos faltantes.
- No generar todavía el dataset definitivo.
- No hacer commits ni push.

## Código y documentación

Mantén funciones sencillas, nombres descriptivos y comentarios amplios en español que expliquen qué se hace, cómo y por qué.

Actualiza docs/inspeccion_plusvalia.md con los resultados globales.

Registra este prompt completo en docs/prompts_scraping.md para documentar el uso de IA generativa.

Indícame el comando exacto para ejecutar personalmente la inspección desde PowerShell.

No avances al extractor definitivo hasta que revisemos los resultados y proporcionemos el esquema de las 27 variables del Chat Master.
```

## Prompt completo de la fase 1.3

````markdown
# Fase 1.3 — Implementación del extractor piloto de Plusvalía

La inspección completa de los 11 HTML queda aprobada.

Resultados verificados:

- 304 anuncios.
- 304 identificadores de publicación distintos.
- 265 casas.
- 38 departamentos.
- 1 desarrollo inmobiliario.
- Cero errores de lectura.
- Coincidencia entre identificadores DOM y JSON en las 11 páginas.

Comenzaremos implementando una extracción piloto exclusivamente con las páginas 1 y 2.

## 1. Esquema oficial del Chat Master V1.0

El CSV debe contener exactamente las siguientes 27 columnas y respetar este orden:

```python
COLUMNS = [
    "price_usd",
    "property_type",
    "construction_m2",
    "land_m2",
    "bedrooms",
    "bathrooms",
    "parking",
    "location",
    "age_years",
    "source",
    "url",
    "extraction_date",
    "total_m2",
    "unspecified_area_m2",
    "half_bathrooms",
    "sector",
    "parish",
    "location_raw",
    "title",
    "description",
    "listing_id",
    "hoa_fee_usd",
    "floors",
    "private_community",
    "security",
    "garden",
    "property_condition"
]
```

No agregues, elimines ni renombres columnas.

## 2. Archivos de entrada y salida

Entrada:

`data/raw_html/plusvalia/`

Procesa exclusivamente las páginas 1 y 2 durante esta prueba.

Crea el extractor en:

`src/scraping/extraer_plusvalia.py`

Genera el CSV piloto en:

`data/raw/plusvalia_piloto.csv`

Conserva el script de inspección existente y los HTML originales.

## 3. Estrategia de extracción

Utiliza BeautifulSoup para interpretar el HTML y localizar script#preloadedData.

Utiliza json.JSONDecoder().raw_decode() para interpretar el objeto JSON inicial sin ejecutar JavaScript.

La fuente principal será listStore.listPostings[], limitada a los campos autorizados.

Utiliza el DOM para verificar identificadores, tipos de tarjeta, enlaces y valores cuando sea necesario.

Relaciona cada tarjeta con su registro JSON mediante el identificador del anuncio, nunca por posición.

## 4. Mapeo de variables

Utiliza las rutas verificadas en la documentación de inspección:

- price_usd: priceOperationTypes[].prices[].amount, seleccionando la operación Venta y verificando la moneda USD.
- property_type: realEstateType.name. Normalizar a casa o departamento.
- construction_m2: mainFeatures.CFT101.value, como aproximación documentada del área construida mediante la superficie cubierta.
- total_m2: mainFeatures.CFT100.value.
- bedrooms: mainFeatures.CFT2.value.
- bathrooms: mainFeatures.CFT3.value.
- parking: mainFeatures.CFT7.value.
- half_bathrooms: mainFeatures.CFT4.value.
- age_years: mainFeatures.CFT5.value, únicamente si se confirma que está expresado en años.
- hoa_fee_usd: expenses.amount, verificando que la moneda sea USD.
- listing_id: postingId, conservado como identificador de texto.
- url: atributo data-to-posting, construyendo una URL pública válida de Plusvalía sin parámetros de seguimiento ni credenciales.
- source: Plusvalía.
- extraction_date: fecha real de ejecución en formato YYYY-MM-DD.
- location_raw: ubicación original disponible, excluyendo información personal.
- location: ubicación geográfica disponible sin inventar sectores.
- title: identificar y verificar su ruta o selector real antes de extraerlo.
- description: descriptionNormalized, únicamente después de depurar información personal.

Para las variables restantes, utiliza solamente información explícita, inequívoca y autorizada.

Si no se puede confirmar una variable, déjala como valor nulo.

## 5. Reglas sobre superficies

No asumir que CFT100 corresponde a superficie de terreno.

No calcular land_m2 mediante la resta de superficie total y construida.

No duplicar automáticamente los valores de superficie total en otras columnas.

Utilizar land_m2 únicamente cuando exista una referencia explícita al terreno.

Utilizar unspecified_area_m2 únicamente cuando se encuentre una superficie cuyo tipo no esté especificado.

Documentar la interpretación de superficie cubierta como aproximación del área construida y cualquier limitación de esta equivalencia.

## 6. Criterios de inclusión

Incluir únicamente:

- Tarjetas PROPERTY.
- Casas o departamentos.
- Operación de venta.
- Precio escalar, numérico, positivo e identificable en USD.

Excluir tarjetas DEVELOPMENT, dado que agrupan varias viviendas.

Registrar los motivos de cualquier exclusión.

No convertir otras monedas ni calcular promedios de rangos de precios.

## 7. Delimitación geográfica

Distrito Metropolitano de Quito:

- Conocoto.
- Alangasí.
- Amaguaña.
- Guangopolo.
- La Merced.
- Píntag.

Cantón Rumiñahui:

- Sangolquí.
- San Rafael.
- San Pedro de Taboada.
- Cotogchoa.
- Rumipamba.
- Fajardo.

Sectores específicos aceptados:

- La Armenia.
- Mirasierra.
- La Colina.

Durante la extracción piloto, conservar los anuncios de ubicación general Los Chillos como candidatos pendientes de validación geográfica.

Excluir ubicaciones inequívocamente fuera de la delimitación. Registrar los casos ambiguos para revisión posterior.

No asumir que un sector es una parroquia.

No utilizar ni exportar las coordenadas encontradas en el estado precargado, debido a que su precisión y autorización específica siguen pendientes.

No consultar servicios geográficos externos.

## 8. Características adicionales

Las variables floors, private_community, security, garden y property_condition deben conservarse dentro del esquema.

En esta primera implementación, extraerlas únicamente si existe información explícita y verificable.

Para variables binarias:

- 1: presencia explícitamente confirmada.
- 0: ausencia explícitamente confirmada.
- NULL: información desconocida.

No interpretar la ausencia de una palabra en la descripción como ausencia de una característica.

La extracción avanzada mediante procesamiento de texto se desarrollará posteriormente.

## 9. Privacidad y calidad

No almacenar nombres, teléfonos, correos, datos de contacto, direcciones privadas exactas ni otros datos personales.

Depurar los campos de texto antes de escribirlos en archivos. Si no es posible garantizar razonablemente su depuración, conservar el campo como nulo.

No exportar el JSON completo.

No utilizar cero para sustituir datos faltantes.

No imputar valores.

Conservar los ceros explícitamente publicados. Registrar las alícuotas de importe cero como casos cuyo significado comercial deberá revisarse.

No realizar todavía deduplicación por identidad física de vivienda.

## 10. Diseño del código

Utilizar funciones sencillas, descriptivas y reutilizables.

Separar las responsabilidades de:

- Lectura del HTML.
- Extracción del JSON.
- Identificación de tarjetas.
- Extracción de cada anuncio.
- Conversión segura de valores numéricos.
- Validación de criterios de inclusión.
- Depuración de campos de texto.
- Construcción del DataFrame.
- Exportación del CSV.
- Generación del registro de extracción.

Comentar ampliamente el código en español, explicando qué hace, cómo funciona y por qué se toma cada decisión.

Utilizar pathlib y rutas relativas al proyecto.

No instalar dependencias adicionales sin justificar su necesidad.

## 11. Validación del piloto

El resultado esperado antes de aplicar los demás filtros es:

- 60 anuncios inspeccionados.
- 1 desarrollo excluido.
- 43 casas candidatas.
- 16 departamentos candidatos.
- Máximo de 59 filas elegibles.
- Exactamente 27 columnas.

Reportar:

- Dimensiones del DataFrame.
- Nombre y orden de columnas.
- Tipos de datos.
- Conteos por tipo de vivienda.
- Valores faltantes por columna.
- Identificadores duplicados.
- Precios inválidos.
- Registros excluidos y sus motivos.
- Casos geográficos pendientes.
- Campos cuya extracción no pudo verificarse.

Si el número de filas es inferior a 59, justificar la diferencia. No forzar resultados.

## 12. Trazabilidad y documentación

Crear un registro local de extracción que incluya:

- Fecha de ejecución.
- Archivos procesados.
- Hash SHA-256 de los archivos.
- Número de anuncios encontrados.
- Número de registros exportados.
- Exclusiones y motivos.
- Errores o incidencias.

Guardar el registro en data/raw/ para mantenerlo fuera de Git por defecto.

Documentar el mapeo de variables en:

`docs/mapeo_plusvalia.md`

Registrar este prompt completo en:

`docs/prompts_scraping.md`

## 13. Restricciones finales

Trabajar exclusivamente con los archivos locales autorizados.

No modificar los HTML originales.

No realizar solicitudes HTTP.

No automatizar la navegación.

No modificar manualmente el CSV.

No realizar commits ni push.

No procesar todavía las otras nueve páginas.

Prepara el código, realiza comprobaciones básicas y proporciona el comando exacto de PowerShell para que yo ejecute personalmente la extracción piloto.

Detente después de esta fase para que podamos revisar los resultados antes de continuar.
````

## Prompt completo de la fase 1.4

```markdown
# Fase 1.4 — Mejora del extractor piloto

El CSV de 59 filas y 27 columnas fue validado correctamente.

Modifica únicamente el extractor existente para:

1. Mejorar la recuperación de URLs públicas reales, validando dominio, ruta, identificador y ausencia de información personal.
2. Mejorar la depuración de títulos y descripciones sin eliminar innecesariamente información inmobiliaria. Si no es posible depurarlos de forma segura, mantenerlos nulos.
3. Identificar sectores y parroquias explícitos mediante el catálogo geográfico del Master, utilizando los campos de ubicación y textos autorizados.
4. Verificar si la antigüedad CFT5 corresponde a años mediante evidencia del HTML.
5. Buscar referencias explícitas a terreno, plantas, conjunto privado, seguridad, jardín y estado de conservación. No inferir valores por ausencia de información.
6. Registrar inconsistencias entre superficies sin corregirlas ni eliminar registros automáticamente.

Mantén las 27 columnas, las reglas del Master y los comentarios en español.

Procesa nuevamente solo las páginas 1 y 2. Reporta la cobertura de cada variable antes y después de los cambios.

Documenta el prompt y actualiza el mapeo existente. No utilices coordenadas, servicios externos ni nuevas dependencias. No hagas commit ni push.

Proporciona el comando para mi ejecución personal.
```

## Prompt completo de la corrección del piloto y modo completo

```markdown
El piloto queda aprobado, salvo una corrección puntual.

1. Revisa el anuncio 143999337: land_m2 contiene 0 y la descripción contiene «000 m² de Terreno».
2. Verifica que la extracción y depuración de texto no fragmenten números con separadores de miles o decimales. Añade pruebas sencillas para estos formatos.
3. Valida que las superficies extraídas sean positivas. Si existe ambigüedad, conserva un valor nulo.
4. Comprueba por qué las menciones explícitas a San Pedro de Taboada y La Colina no se recuperaron en algunos registros.
5. Conserva las reglas de privacidad y las 27 columnas.
6. Parametriza el extractor existente para permitir dos modos: piloto y extracción completa, sin duplicar código.
7. La extracción completa debe procesar los 11 HTML y generar data/raw/plusvalia_raw\.csv y su registro JSON.
8. Reporta conteos, cobertura, exclusiones, duplicados por ID e inconsistencias.

Documenta el prompt y comenta los cambios en español.

Proporciona los comandos para ejecutar personalmente ambos modos. Primero validaré el piloto y después ejecutaré la extracción completa.

No utilices servicios externos, coordenadas ni nuevas dependencias. No hagas commit ni push.
```

## Prompt completo de la búsqueda independiente de Conocoto

```markdown
Ampliaremos la extracción de Plusvalía mediante búsquedas independientes por localidad.

He guardado dos HTML de Conocoto en data/raw_html/plusvalia/conocoto/.

Adapta el extractor existente para aceptar diferentes carpetas de entrada y nombres de salida, sin duplicar código.

Procesa las dos muestras y compara sus listing_id con plusvalia_raw\.csv.

Reporta:

- Anuncios encontrados.
- IDs nuevos y repetidos respecto a los 303 existentes.
- Cobertura de sector y parroquia.
- Compatibilidad con las 27 columnas.

No asignes automáticamente Conocoto a todos los registros por el filtro de búsqueda. Verifica la ubicación individual.

No sobrescribas el CSV anterior. Mantén las restricciones del Master, comenta los cambios en español, documenta el prompt y proporciona el comando de ejecución.

No hagas commit ni push.
```

## Prompt completo de validación dinámica de páginas

```markdown
Corrige únicamente la validación de páginas del extractor extraer_plusvalia.py.

Actualmente, el modo completo exige 11 páginas, lo que impide procesar los nueve HTML de Conocoto.

- Determina dinámicamente el número esperado de páginas mediante el total anunciado en los HTML y la paginación verificada.
- Comprueba que la numeración sea consecutiva y que no existan páginas faltantes o repetidas.
- Mantén la compatibilidad con Los Chillos y futuras búsquedas.
- Añade pruebas para búsquedas de 1, 9 y 11 páginas, incluyendo casos con páginas faltantes.
- No modifiques la lógica de extracción de las 27 variables.

Documenta el prompt y comenta los cambios en español. No hagas commit ni push.
```

## Prompt completo de la auditoría de filtros de Plusvalía

```markdown
Realiza una auditoría de todos los HTML guardados en data/raw_html/, incluyendo Los Chillos, Conocoto, Sangolquí y las nuevas localidades disponibles.

Necesito verificar si al guardar las páginas apliqué correctamente los filtros de Plusvalía.

1. Inspecciona los filtros activos mediante el DOM, el estado JSON y los metadatos disponibles.
2. Comprueba si la búsqueda estaba configurada para comprar propiedades, correspondiente a la operación Venta en los anuncios, excluyendo alquileres.
3. Comprueba si los tipos seleccionados eran exclusivamente casas y departamentos.
4. Identifica la ubicación seleccionada en cada búsqueda.
5. Contabiliza los anuncios encontrados por tipo de inmueble y operación, incluyendo desarrollos inmobiliarios.
6. Distingue entre filtros confirmados y tipos de anuncios encontrados. No asumas que un filtro estaba activo únicamente porque todos los resultados coinciden.
7. Presenta una tabla por carpeta indicando filtros confirmados, cantidad de páginas, anuncios y posibles problemas.
8. Indica cuáles búsquedas sería necesario repetir, si corresponde.

Trabaja exclusivamente con los HTML locales. No modifiques el extractor, los CSV ni los HTML. No utilices servicios externos ni coordenadas.

Documenta los resultados en docs/auditoria_filtros_plusvalia.md y registra este prompt en docs/prompts_scraping.md.

No hagas commit ni push.
```

Este mismo prompt se volvió a ejecutar sobre el inventario ampliado de 38 HTML en 10 carpetas. Los resultados actualizados constan en `docs/auditoria_filtros_plusvalia.md`.

## Prompt completo de la fase 1.6

```markdown
# Fase 1.6 — Consolidación de Plusvalía

Finalizamos la extracción de 38 HTML de diez búsquedas, con 953 registros esperados.

Crea src/scraping/consolidar_plusvalia.py utilizando pandas.

1. Lee exclusivamente los diez CSV completos:
   - plusvalia_raw\.csv
   - plusvalia_conocoto_raw\.csv
   - plusvalia_sangolqui_raw\.csv
   - plusvalia_alangasi_raw\.csv
   - plusvalia_amaguana_raw\.csv
   - plusvalia_armenia_raw\.csv
   - plusvalia_fajardo_raw\.csv
   - plusvalia_la_merced_raw\.csv
   - plusvalia_ruminahui_raw\.csv
   - plusvalia_san_rafael_raw\.csv
2. Excluye los CSV piloto.
3. Valida las 27 columnas, su orden y los tipos de datos.
4. Une los DataFrames mediante pd.concat(), preservando listing_id como texto.
5. Comprueba duplicados exactos por source y listing_id. Si existen conflictos entre filas del mismo ID, regístralos sin resolverlos arbitrariamente.
6. Genera data/interim/plusvalia_consolidado.csv y su registro JSON de consolidación.
7. Reporta dimensiones, registros por archivo, tipos de vivienda, duplicados, cobertura y valores faltantes.
8. Registra precios, superficies, alícuotas y ubicaciones sospechosas sin corregirlos ni eliminarlos todavía.

Resultado esperado: 953 filas, 27 columnas, 821 casas y 132 departamentos antes de la limpieza.

No modifiques los CSV originales. No imputes datos ni realices deduplicación física todavía.

Comenta ampliamente el código en español, documenta el procedimiento y registra este prompt.

Proporciona el comando exacto de PowerShell para que yo lo ejecute personalmente.

No hagas commit ni push.
```

## Prompt completo de la fase 1.7

```markdown
# Fase 1.7 — Inspección y auditoría de iCasas

Plusvalía está consolidado con 953 registros y 27 columnas. Ahora incorporaremos iCasas como segunda y última fuente.

Los 23 HTML están en data/raw_html/icasas/, correspondientes a dos búsquedas:

- Quito: Conocoto, Alangasí, Amaguaña, Guangopolo y La Merced. 500 anuncios esperados en 17 páginas.
- Rumiñahui: Sangolquí, Cotogchoa y Rumipamba. 172 anuncios esperados en 6 páginas.

No seleccionamos Píntag para esta búsqueda.

Tareas:

1. Inspecciona los 23 HTML y verifica los filtros activos, las localidades, los tipos Casa y Departamento, la operación Venta y la paginación completa.
2. Identifica la estructura DOM, JSON, metadatos y selectores reales.
3. Determina cómo recuperar las 27 variables del Master, reutilizando las funciones compatibles del extractor de Plusvalía.
4. Reporta conteos reales, identificadores duplicados, cobertura de variables, unidades, anuncios no elegibles e inconsistencias.
5. Comprueba si existen coordenadas, sin almacenar ni mostrar sus valores.
6. Identifica diferencias respecto a Plusvalía y propone el mapeo de variables de iCasas.

Crea src/scraping/inspeccionar_icasas.py con funciones sencillas y comentarios amplios en español.

Documenta los resultados en docs/inspeccion_icasas.md y registra este prompt en docs/prompts_scraping.md.

Trabaja exclusivamente con los HTML locales. No realices solicitudes HTTP, no ejecutes JavaScript, no almacenes datos personales, no modifiques los archivos originales ni generes todavía el CSV.

No instales dependencias innecesarias. No hagas commit ni push.

Proporciona el comando exacto para ejecutar personalmente la inspección. Presenta un resumen compacto de resultados para ahorrar tokens.
```

## Prompt completo de la fase 1.8

```markdown
# Fase 1.8 — Extractor de iCasas

La inspección de los 23 HTML queda aprobada técnicamente.

Crea src/scraping/extraer_icasas.py con modos piloto y completo, utilizando el mapeo verificado en docs/inspeccion_icasas.md.

1. Reutiliza las funciones compatibles existentes sin alterar el comportamiento de Plusvalía ni duplicar código innecesariamente.
2. Conserva exactamente las 27 columnas, su orden y tipos definidos por el Master.
3. Relaciona DOM y gAListings mediante la clave interna. Conserva item_id como listing_id alfanumérico.
4. Valida operación, moneda, precio, tipo de propiedad y localidad individual.
5. Respeta la convención numérica de iCasas: coma decimal y punto de miles en textos. No alteres números nativos del JSON. Añade pruebas unitarias.
6. Excluye los dos desarrollos inmobiliarios.
7. Compara las dos apariciones del ID repetido de las páginas 14 y 15. Si sus datos son equivalentes, conserva una sola. Si existen conflictos, regístralos y conserva ambas para revisión.
8. Conserva las URLs no verificadas y los campos desconocidos como nulos. No inventes información.
9. Valida dinámicamente la paginación mediante el DOM y las rutas, sin depender exclusivamente de rel=next.
10. El modo piloto procesará la primera página de cada búsqueda. El modo completo procesará los 23 HTML.

Salidas:

- data/raw/icasas_piloto.csv
- data/raw/icasas_raw\.csv
- Registros JSON correspondientes con hashes, exclusiones, cobertura, duplicados, errores y alertas.

Resultado completo esperado: 672 candidatos antes de resolver el ID repetido y 671 IDs distintos. No fuerces los conteos.

Documenta la ausencia de Cotogchoa y Píntag en las búsquedas. Actualiza docs/mapeo_icasas.md y docs/prompts_scraping.md.

Comenta ampliamente el código en español. Mantén funciones sencillas y reproducibles.

No uses coordenadas, datos personales, solicitudes HTTP, nuevas dependencias ni imputaciones. No modifiques los HTML o CSV anteriores. No realices deduplicación física, commit ni push.

Proporciona los comandos exactos de PowerShell para ejecutar el piloto, las pruebas y la extracción completa personalmente.

Entrega un resumen compacto.
```

## Prompt completo de la fase 1.9

```markdown
# Fase 1.9 — Consolidación de ambos portales

Crea src/scraping/consolidar_dataset.py reutilizando las funciones compatibles de consolidar_plusvalia.py.

Entradas:

- data/interim/plusvalia_consolidado.csv
- data/raw/icasas_raw\.csv

Une ambos datasets mediante pandas.concat().

Valida las 27 columnas, su orden, tipos anulables e identificadores como texto. Comprueba duplicados mediante la combinación source y listing_id.

Resultado esperado: 1624 filas, 27 columnas, 1394 casas y 230 departamentos. No fuerces los conteos.

Genera:

- data/interim/dataset_consolidado.csv
- data/interim/dataset_consolidado_registro.json

Reporta cobertura global y por portal, conteos, duplicados, hashes y alertas de calidad.

No imputes, corrijas ni elimines registros por anomalías. No realices deduplicación física ni normalización geográfica todavía.

Conserva los archivos originales. Comenta ampliamente el código en español, documenta el procedimiento y registra el prompt.

Proporciona el comando exacto para mi ejecución personal. No hagas commit ni push. Entrega un resumen compacto.
```

## Prompt completo de la fase 2.1

```markdown
# Fase 2.1 — Normalización geográfica

Implementa la metodología aprobada por el Chat Master.

Entrada: `data/interim/dataset_consolidado.csv` (1624 filas, 27 columnas).

Crea:

- `config/catalogo_geografico.json`
- `src/geolocation/normalizar_ubicaciones.py`
- `tests/geolocation/test_normalizar_ubicaciones.py`

Tareas:

1. Construye un catálogo de parroquias, sectores y variantes ortográficas conforme a la delimitación del Master. Utiliza únicamente equivalencias verificadas y documenta sus fuentes. No inventes relaciones sector-parroquia.
2. Normaliza mayúsculas, tildes, espacios y variantes mediante funciones sencillas.
3. Utiliza expresiones regulares para identificar ubicaciones en `location`, `location_raw`, `title` y `description`, contrastándolas con `sector` y `parish`.
4. Distingue ubicaciones efectivas de referencias de cercanía. Detecta contradicciones sin resolverlas arbitrariamente.
5. Clasifica las asignaciones por confianza alta, media o baja mediante reglas explícitas. No interpretes estos niveles como probabilidades. Aplica automáticamente únicamente asignaciones de confianza alta.
6. Conserva los registros ambiguos y desconocidos. No inventes ubicaciones ni sobrescribas información válida.
7. Genera un registro por anuncio con valores anteriores, candidatos, asignaciones, evidencia, método, confianza y contradicciones.
8. Reporta cobertura antes y después, globalmente y por portal.

Salidas:

- `data/interim/dataset_geografico.csv`
- `data/interim/normalizacion_geografica_registro.json`
- `docs/normalizacion_geografica.md`

Mantén las 1624 filas y las 27 columnas oficiales. Conserva `location_raw` intacta y limita los cambios a `location`, `sector` y `parish`.

Añade pruebas para variantes ortográficas, coincidencias parciales, cercanía, contradicciones y ubicaciones desconocidas.

No uses APIs, coordenadas, solicitudes HTTP, LLM por registro ni nuevas dependencias. No modifiques los originales, no imputes, no dedupliques y no hagas commit ni push.

Código sencillo, reproducible y ampliamente comentado en español. Documenta el prompt y proporciona los comandos exactos para que yo ejecute personalmente las pruebas y el script.

Entrega un resumen compacto. No avances a la siguiente fase.
```

## Prompt completo de la fase 2.2

```markdown
# Fase 2.2 — Refinamiento geográfico

La Fase 2.1 conservó 1624 filas y 27 columnas, pero solo recuperó una parroquia.

El análisis del registro identifica:

- 402 anuncios sin parroquia.
- 223 sin candidatos.
- 142 con candidatos únicamente de sector.
- 37 con algún candidato de parroquia.
- 28 con candidato único de parroquia y sin contradicción registrada.
- 50 anuncios sin sector con candidatos de sector.

Mejora el normalizador existente:

1. Reconoce expresiones como "casa en Conocoto", "venta en Sangolquí", "ubicada en La Armenia" y variantes equivalentes.
2. Distingue el uso coloquial de "sector" de una contradicción geográfica efectiva.
3. Evalúa la evidencia de title, description, location_raw y los componentes geográficos de URL, sin acceder a internet.
4. Evalúa la confianza por campo, no únicamente por anuncio.
5. Revisa especialmente el ID 151064531, pues menciona Sangolquí y Cotogchoa.
6. Distingue ubicación efectiva, cercanía, coincidencias ambiguas y contradicciones reales.
7. Identifica relaciones sector-parroquia pendientes de verificación oficial, sin asumirlas.
8. Genera candidatos y una muestra representativa de revisión para validar las nuevas reglas antes de aplicar asignaciones.

Trabaja en modo diagnóstico, sin modificar los CSV existentes ni aplicar nuevas asignaciones todavía.

Añade pruebas unitarias, comentarios amplios en español y documentación de las reglas.

No uses APIs, coordenadas, solicitudes HTTP, LLM por registro, imputaciones ni nuevas dependencias.

Registra el prompt y proporciona el comando de ejecución personal. Entrega resultados compactos y cobertura potencial por campo. No hagas commit ni push.
```

## Prompt completo de la fase 2.3

```markdown
# Fase 2.3 — Validación y enriquecimiento territorial

El diagnóstico de la fase 2.2 queda aprobado.

Se identificaron 132 anuncios con sector registrado y parroquia faltante: 123 de La Armenia, 8 de Mirasierra y 1 de La Colina.

Fuentes municipales de referencia:

- La Armenia–Conocoto: [https://epmmop.quito.gob.ec/movilidad-mas-segura-en-conocoto-cambia-el-sentido-de-dos-calles-clave-en-la-armenia/](https://epmmop.quito.gob.ec/movilidad-mas-segura-en-conocoto-cambia-el-sentido-de-dos-calles-clave-en-la-armenia/)
- Mirasierra–Alangasí: [https://quitoinforma.quito.gob.ec/2022/08/26/parque-de-la-mujer-de-mirasierra-mas-seguro-e-iluminado/](https://quitoinforma.quito.gob.ec/2022/08/26/parque-de-la-mujer-de-mirasierra-mas-seguro-e-iluminado/)
- La Colina Alta–Sangolquí: [https://www.ruminahui.gob.ec/ruminahui-fue-elegido-centro-de-acopio-para-abastecimiento-de-alimentos-en-pichincha/](https://www.ruminahui.gob.ec/ruminahui-fue-elegido-centro-de-acopio-para-abastecimiento-de-alimentos-en-pichincha/)
- Fajardo: [https://www.ruminahui.gob.ec/socializacion-de-proyectos-a-la-parroquia-fajardo/](https://www.ruminahui.gob.ec/socializacion-de-proyectos-a-la-parroquia-fajardo/)

Tareas:

1. Documenta estas referencias sin asumir que demuestran equivalencias territoriales universales.
2. Evalúa los 132 anuncios mediante sus evidencias individuales y los HTML locales autorizados, buscando información geográfica estructurada adicional, sin coordenadas.
3. Revisa los 12 candidatos de confianza media de la fase 2.2 y el ID 151064531.
4. Distingue relaciones verificadas, posibles y contradictorias. No infieras parroquias únicamente por frecuencia o filtro de búsqueda.
5. Genera un registro compacto de propuestas de asignación, evidencia y cobertura potencial.

Reutiliza el normalizador existente. Mantén las 27 columnas, los originales intactos y el modo diagnóstico.

No apliques asignaciones todavía. No uses APIs, HTTP, coordenadas, LLM por registro ni nuevas dependencias.

Añade pruebas, comentarios amplios en español, documentación y comando de ejecución personal. Registra el prompt. No hagas commit ni push.
```

## Prompt completo de la fase 2.4

```markdown
# Fase 2.4 — Auditoría de potencial geográfico

Evaluaremos una estrategia de geocodificación mediante calles, intersecciones y referencias públicas.

Inspecciona los 61 HTML locales y cruza sus anuncios con dataset_geografico.csv mediante source y listing_id.

Reporta globalmente, por portal y especialmente para los 402 anuncios sin parroquia:

1. Presencia de direcciones estructuradas.
2. Presencia de nombres de calles, intersecciones, barrios, urbanizaciones y referencias públicas aprovechables.
3. Presencia de campos de coordenadas y metadatos de visibilidad o precisión.
4. Cantidad de anuncios sin ninguna evidencia geográfica adicional.
5. Selectores y rutas JSON correspondientes.

Distingue ubicaciones efectivas de referencias de cercanía.

Crea src/geolocation/auditar_geocodificacion.py y su registro JSON. Reutiliza las funciones existentes.

No almacenes ni imprimas direcciones privadas exactas, datos personales o valores de coordenadas. No realices solicitudes HTTP, geocodificación externa ni asignaciones todavía.

Conserva todos los CSV intactos. Añade pruebas, comentarios en español y documentación. Registra el prompt y proporciona el comando de ejecución personal.

Entrega únicamente resultados compactos. No hagas commit ni push.
```

## Prompt completo de la fase 2.5

```markdown
# Fase 2.5 — Preparación cartográfica

La auditoría 2.4 queda aprobada: 1624 anuncios, 1532 con campos de coordenadas y 1260 con dirección estructurada.

De los 402 sin parroquia, 366 tienen campos de coordenadas y 130 presentan referencias efectivas.

Prepara la infraestructura para geocodificación local.

Fuentes cartográficas:

- Quito: [https://geoquito.quito.gob.ec/server/rest/services/Hosted/Parroquias_DMQ/FeatureServer](https://geoquito.quito.gob.ec/server/rest/services/Hosted/Parroquias_DMQ/FeatureServer)
- Rumiñahui: [https://geo.ruminahui.gob.ec/serverwebadaptor/rest/services/Hosted/mapa_predial/FeatureServer/0](https://geo.ruminahui.gob.ec/serverwebadaptor/rest/services/Hosted/mapa_predial/FeatureServer/0)
- Barrios y vías: [https://geo.ruminahui.gob.ec/serverwebadaptor/rest/services/Hosted](https://geo.ruminahui.gob.ec/serverwebadaptor/rest/services/Hosted)
- INEC: [https://www.ecuadorencifras.gob.ec/documentos/web-inec/Geografia_Estadistica/Micrositio_geoportal/index.html](https://www.ecuadorencifras.gob.ec/documentos/web-inec/Geografia_Estadistica/Micrositio_geoportal/index.html)

Tareas:

1. Identifica las capas públicas necesarias de parroquias, barrios y calles. Verifica sus condiciones de uso, cobertura, vigencia y sistema de coordenadas.
2. Proporciona instrucciones y enlaces para descargar manualmente las capas necesarias en data/geospatial/.
3. Evalúa la compatibilidad de GeoPandas y Shapely con nuestro entorno virtual.
4. Diseña el procedimiento de cruce espacial y geocodificación local mediante nombres públicos de calles y barrios.
5. Define criterios para rechazar coincidencias ambiguas, ubicaciones fronterizas y resultados imprecisos.
6. Documenta el procedimiento en docs/geocodificacion.md.

No utilices todavía coordenadas de anuncios ni direcciones privadas. No envíes datos inmobiliarios a servicios externos. No modifiques los CSV ni instales dependencias todavía.

Registra el prompt. Entrega un resumen compacto con los pasos que debo ejecutar personalmente. No hagas commit ni push.
```

## Prompt completo de la fase 2.6

```markdown
# Fase 2.6 — Piloto de geocodificación local

Ya descargamos la cartografía:

- data/geospatial/parroquias_nacional_2026.gpkg: 37 registros, EPSG:32717, licencia CC BY 4.0.
- data/geospatial/osm/: archivo .osm.pbf de Ecuador, licencia ODbL.

Tareas:

1. Verifica archivos, hashes, geometrías, CRS y cobertura territorial.
2. Instala GeoPandas y sus dependencias compatibles en .venv. Actualiza requirements.txt y verifica el soporte de lectura PBF mediante Pyogrio/GDAL.
3. Extrae localmente calles, barrios y referencias públicas nombradas de OSM para Quito y Rumiñahui. Conserva la cartografía original.
4. Implementa src/geolocation/geocodificar_ubicaciones.py.
5. Ejecuta un piloto sobre los 130 anuncios sin parroquia que presentan referencias efectivas y una muestra reproducible de control con parroquia conocida.
6. Normaliza los nombres y cruza las geometrías con los límites parroquiales. Rechaza homónimos, coincidencias ambiguas y referencias que atraviesen varias parroquias.
7. No confundas la cabecera cantonal Sangolquí de la cartografía nacional con la parroquia urbana específica.
8. Reporta coincidencias, contradicciones, cobertura potencial, concordancia en la muestra de control y casos no resueltos.

Genera data/interim/geocodificacion_piloto_registro.json y documenta metodología, fuentes, versiones y licencias.

No utilices coordenadas originales de anuncios, direcciones privadas exactas, APIs externas ni LLM por registro. No apliques asignaciones al CSV todavía.

Código sencillo, reproducible, ampliamente comentado en español y con pruebas unitarias.

Registra el prompt y proporciona los comandos para mi ejecución personal. No hagas commit ni push. Entrega un resumen compacto.
```

## Prompt completo de la fase 2.7

```markdown
# Fase 2.7 — Optimización de geocodificación local

El piloto 2.6 recuperó una propuesta entre 130 objetivos y resolvió cero de 20 controles. De los objetivos, 103 quedaron sin evidencia registrada.

Reutiliza geocodificar_ubicaciones.py y la cartografía existente.

1. Aprovecha nombres públicos de calles, barrios y urbanizaciones presentes en postingLocation.address.name y demás campos autorizados, procesándolos en memoria sin exportar direcciones privadas.
2. Diagnostica separadamente ausencia de referencias, fallos de extracción, nombres sin coincidencia y rechazos geométricos.
3. Agrupa segmentos de vías por nombre normalizado. Permite una propuesta parroquial si todas las coincidencias plausibles pertenecen inequívocamente a la misma parroquia. No ocultes cruces mediante recortes geométricos.
4. Evalúa los 402 anuncios sin parroquia y amplía los controles con una muestra reproducible de parroquias representadas en la cartografía. No uses la parroquia conocida para orientar las búsquedas de control.
5. Revisa la propuesta del ID 151124093 y cuantifica las geometrías OSM inválidas descartadas.
6. Compara cobertura, concordancia y motivos de descarte respecto al piloto anterior.

No uses coordenadas inmobiliarias, APIs externas, imputaciones ni nuevas dependencias. No apliques asignaciones todavía.

Genera un registro independiente, conserva todos los originales y documenta las limitaciones.

Código sencillo, comentado en español, con pruebas unitarias y comandos para mi ejecución personal.

Registra el prompt. No hagas commit ni push. Entrega un resumen compacto.
```

## Prompt completo de la fase 2.8

```markdown
# Fase 2.8 — Cierre de normalización geográfica

El Chat Master aprueba cerrar la experimentación geográfica debido a su bajo rendimiento marginal.

1. Revisar las 12 propuestas textuales y las 5 geográficas pendientes, evitando duplicidades. Aplicar únicamente asignaciones respaldadas por evidencia suficiente.
2. Revisar el anuncio 151064531 y revertir su asignación si persiste la contradicción.
3. Diferenciar ubicaciones desconocidas, contradictorias, confirmadas dentro del ámbito y posibles casos fuera del ámbito.
4. Conservar valores nulos cuando no exista evidencia suficiente. No imputar parroquias ni utilizar precios para inferir ubicaciones.
5. Generar `data/interim/dataset_geografico_final.csv`, conservando las 1.624 filas y 27 columnas.
6. Registrar estados, evidencias y modificaciones en el JSON de trazabilidad, identificando cada anuncio mediante source + listing_id.
7. Reportar cobertura antes y después, por variable y portal, contradicciones y limitaciones.
8. Documentar los experimentos realizados, incluidos sus resultados negativos.

No realizar nuevas geocodificaciones, utilizar coordenadas inmobiliarias, eliminar registros ni modificar archivos originales.

Código sencillo, reproducible y ampliamente comentado en español. Reutilizar funciones existentes. Registrar el prompt, ejecutar las pruebas y proporcionar el comando para mi ejecución personal.

No hacer commit ni push.
```

## Prompt completo de la fase 3.1

```markdown
# Fase 3.1 — Auditoría de calidad y limpieza

La normalización geográfica queda cerrada metodológicamente.

Entrada: data/interim/dataset_geografico_final.csv, con 1624 filas y 27 columnas.

Crea src/cleaning/auditar_calidad.py.

1. Valida dimensiones, esquema, tipos, identificadores y trazabilidad geográfica.
2. Audita precios, superficies, dormitorios, baños, estacionamientos, antigüedad, alícuotas y demás variables.
3. Revisa las alertas de consolidación contrastándolas con los HTML locales autorizados cuando corresponda.
4. Distingue errores de extracción, inconsistencias del anuncio original, valores extremos plausibles y datos faltantes.
5. Utiliza estadísticas descriptivas, percentiles e IQR para detectar anomalías, diferenciando casas y departamentos cuando sea pertinente.
6. Revisa las contradicciones geográficas y separa los casos cuya pertenencia al ámbito no pueda verificarse.
7. Propón acciones justificadas por anuncio y variable: conservar, corregir con evidencia, convertir a nulo, excluir o revisar.

Genera:

- data/interim/auditoria_calidad_registro.json
- docs/auditoria_calidad.md

Trabaja en modo diagnóstico. No modifiques los CSV, no elimines registros, no imputes, no dedupliques ni descartes automáticamente valores por ser outliers.

No realices nuevas geocodificaciones ni utilices servicios externos.

Reutiliza funciones existentes. Código sencillo, reproducible y ampliamente comentado en español. Añade pruebas, registra el prompt y proporciona los comandos para mi ejecución personal.

No hagas commit ni push. Entrega un resumen compacto.
```

## Fase 3.2 — Limpieza reproducible del dataset

> La auditoría 3.1 queda aprobada.
>
> Entradas:
>
> - data/interim/dataset_geografico_final.csv
> - data/interim/auditoria_calidad_registro.json
> - data/interim/cierre_geografico_registro.json
> - HTML locales autorizados.
>
> Crea src/cleaning/limpiar_dataset.py.
>
> 1. Revisa los 416 anuncios con alertas numéricas. Corrige únicamente errores respaldados por evidencia inequívoca.
> 2. Conserva valores extremos plausibles. No elimines registros mediante IQR o percentiles automáticamente.
> 3. Revisa precios nominales, posibles alquileres confundidos con ventas, superficies inconsistentes y unidades incorrectas. Separa anuncios sin precio de venta válido.
> 4. Convierte valores inválidos de variables no esenciales a nulos cuando no puedan recuperarse.
> 5. Revisa las 270 alícuotas de valor cero. Conserva cero cuando represente explícitamente ausencia de alícuota y utiliza nulo cuando su significado sea desconocido.
> 6. Revisa los 295 anuncios con incertidumbre geográfica y el caso previamente señalado como posible ubicación fuera del valle, ID 145012420. Distingue parroquia desconocida de pertenencia territorial no verificable.
> 7. Conserva anuncios pertenecientes al ámbito aunque desconozcamos su parroquia. Separa los casos territorialmente no verificables y excluye los confirmados fuera del ámbito.
> 8. Registra cada modificación y exclusión mediante source, listing_id, variable, valor anterior, valor nuevo, evidencia y motivo.
>
> Genera:
>
> - data/interim/dataset_limpio.csv
> - data/interim/dataset_pendiente_revision.csv
> - data/interim/dataset_excluido.csv
> - data/interim/limpieza_registro.json
> - docs/limpieza_dataset.md
>
> Mantén las 27 columnas oficiales en los CSV. Verifica que todos los anuncios originales estén contabilizados exactamente una vez entre las tres salidas.
>
> Reporta dimensiones, cobertura, cambios por variable, exclusiones, casos pendientes y distribución por portal y tipo de vivienda.
>
> No imputes, escales, codifiques categorías, dedupliques ni realices nuevas geocodificaciones. No modifiques los originales.
>
> Código sencillo, reproducible y ampliamente comentado en español. Añade pruebas unitarias, registra el prompt y proporciona los comandos para mi ejecución personal.
>
> No hagas commit ni push. Entrega un resumen compacto.
>
> Consideraciones adicionales aprobadas por el Chat Master:
>
> - No excluir automáticamente los 295 registros con incertidumbre geográfica. Evaluar también los filtros originales de extracción como evidencia territorial, sin considerarlos prueba definitiva.
> - Priorizar reglas automatizadas y reproducibles sobre revisiones individuales masivas.
> - Diferenciar errores del extractor de inconsistencias del anuncio original. Si se detecta un error sistemático de extracción, corregir su causa y verificar los demás registros afectados.
> - No establecer umbrales arbitrarios para eliminar propiedades.
> - Reportar el impacto de la limpieza por portal para identificar posibles sesgos de selección.
> - Mantener los casos pendientes separados, sin incorporarlos automáticamente al dataset de entrenamiento.

## Fase 4.1 — Detección de duplicados físicos

> Entradas:
>
> - data/interim/dataset_limpio.csv (1407 registros).
> - data/interim/dataset_pendiente_revision.csv (217 registros).
> - Registros de limpieza y normalización geográfica.
>
> Crea src/cleaning/detectar_duplicados.py.
>
> 1. Detecta posibles viviendas repetidas dentro de cada portal y entre portales, incluyendo coincidencias con los registros pendientes.
> 2. Genera candidatos mediante blocking flexible por tipo de vivienda, ubicación y características numéricas. No descartes automáticamente candidatos con valores faltantes o parroquias desconocidas.
> 3. Compara superficies equivalentes, dormitorios, baños, estacionamientos, ubicación, precio y demás características disponibles mediante tolerancias documentadas.
> 4. Utiliza TF-IDF y similitud coseno para comparar títulos y descripciones depuradas. Evita que textos comerciales genéricos dominen la similitud.
> 5. No consideres el precio idéntico ni la coincidencia de características numéricas como evidencia suficiente de identidad física.
> 6. Clasifica candidatos por confianza alta, media y baja mediante reglas interpretables. No presentes estas categorías como probabilidades.
> 7. Detecta agrupaciones potenciales y evita fusiones transitivas injustificadas.
> 8. Revisa específicamente los IDs 151290646, 151306426 y 151200090.
> 9. Verifica la resolución de las 35 inconsistencias numéricas confirmadas durante la auditoría, sin modificar datos.
> 10. Genera una muestra reproducible de pares candidatos para validar las reglas y umbrales.
>
> Salidas:
>
> - data/interim/duplicados_candidatos.csv
> - data/interim/deteccion_duplicados_registro.json
> - docs/deteccion_duplicados.md
>
> Reporta candidatos por nivel de confianza, portal, método y posibles grupos de viviendas.
>
> Trabaja en modo diagnóstico. No elimines, fusiones ni modifiques registros todavía. No uses coordenadas, servicios externos ni datos personales.
>
> Reutiliza pandas, NumPy y Scikit-learn. Justifica cualquier dependencia adicional.
>
> Código sencillo, reproducible y ampliamente comentado en español. Añade pruebas unitarias, registra el prompt y proporciona comandos para mi ejecución personal.
>
> No hagas commit ni push. Entrega un resumen compacto.
>
> Consideraciones del Chat Master:
>
> - Evaluar comparaciones vectorizadas de todos los pares antes de implementar blocking complejo, dado el tamaño reducido del dataset.
> - No interpretar información faltante como coincidencia ni como contradicción.
> - Distinguir viviendas distintas pertenecientes al mismo proyecto inmobiliario.
> - Validar una muestra de candidatos de cada nivel de confianza y también de pares descartados.
> - Mantener identificadores de grupos potenciales para prevenir posteriormente Data Leakage entre entrenamiento y prueba.
> - Evitar umbrales arbitrarios sin validación.
> - Priorizar simplicidad, reproducibilidad y ahorro de tokens.

## Fase 4.2 — Validación de duplicados físicos

> La detección 4.1 queda aprobada como diagnóstico: 42.375 candidatos, 13 altos, 166 medios y 92 grupos preventivos.
>
> 1. Revisa los 179 pares altos y medios utilizando evidencia adicional de los HTML locales autorizados.
> 2. Revisa una muestra reproducible independiente de pares bajos y descartados para detectar posibles falsos negativos. Distingue esta muestra de la utilizada para ajustar las reglas.
> 3. Clasifica los pares como misma vivienda confirmada, viviendas diferentes o identidad indeterminada. No confundas puntuación alta con identidad confirmada.
> 4. Analiza los 23 grupos con conexiones incompletas. Evita fusiones transitivas injustificadas y distingue grupos preventivos de grupos confirmados.
> 5. Investiga la ausencia de candidatos altos entre portales y la elevada cantidad de candidatos bajos de iCasas.
> 6. Revisa específicamente los tres anuncios 151290646, 151306426 y 151200090.
> 7. Detalla las 35 inconsistencias numéricas pendientes y propone su resolución individual, distinguiendo variables predictoras inválidas de precios objetivo no verificables.
> 8. Genera una estimación conservadora de viviendas únicas y documenta sus limitaciones.
>
> Genera:
>
> - data/interim/duplicados_validados.csv
> - data/interim/validacion_duplicados_registro.json
> - docs/validacion_duplicados.md
>
> Si no existe evidencia suficiente, conserva el caso como indeterminado. No inventes etiquetas ni presentes la concordancia como exactitud sin referencias independientes.
>
> No fusiones, elimines ni modifiques anuncios todavía. No uses servicios externos, coordenadas ni datos personales.
>
> Reutiliza funciones existentes. Código sencillo, reproducible y ampliamente comentado en español. Añade pruebas, registra el prompt y proporciona comandos para mi ejecución personal.
>
> No hagas commit ni push. Entrega un resumen compacto.
>
> Consideraciones adicionales:
>
> - Priorizar reglas reproducibles y limitar la revisión individual a casos ambiguos.
> - No incorporar nuevos algoritmos de clustering ni clasificadores supervisados.
> - Mantener grupos preventivos para la futura separación de entrenamiento, prueba y validación cruzada.
> - Proponer una resolución definitiva para las 35 inconsistencias numéricas.
> - Documentar los criterios y limitaciones del muestreo.
> - Redactar la documentación técnica con estilo académico, sin referencias a la organización interna de los chats. Conservar los prompts originales como evidencia del uso de IA.
> - Evitar experimentación adicional que no aporte beneficios metodológicos significativos.

## Fase 4.2.1 — Validación complementaria de duplicados físicos

> El Chat Master aprueba una última comprobación focalizada antes de cerrar la deduplicación.
>
> Reutiliza los scripts, datasets y registros de las fases 4.1 y 4.2.
>
> ## Tareas
>
> 1. Audita la cobertura de los 61 HTML: anuncios representados, coincidencias por source + listing_id y disponibilidad de evidencia adicional.
> 2. Revisa los 13 candidatos altos, los 19 pares con referencias de galerías compartidas y los mejores candidatos entre portales. Identifica qué impidió confirmar su identidad física.
> 3. Busca códigos internos de propiedades, referencias comerciales e identificadores de fotografías. Distingue identificadores de viviendas, publicaciones y proyectos. Evalúa la reutilización de galerías sin descargar imágenes.
> 4. Compara el TF-IDF original con TF-IDF por n-gramas de caracteres (char_wb, rango inicial 3–5) y similitud coseno. Reporta diferencias en candidatos y capacidad de recuperación. Utiliza Levenshtein únicamente si aporta evidencia complementaria relevante.
> 5. Genera controles sintéticos reproducibles:
>    - Positivos: copias con cambios de identificador, precio, texto y valores faltantes.
>    - Negativos: anuncios sintéticos de viviendas distintas con características similares.
>
>    Separa los controles de ajuste y evaluación, evitando compartir anuncios base entre ambos conjuntos. Evalúa independientemente la recuperación de candidatos y su clasificación. No incorpores registros sintéticos al dataset real ni interpretes sus métricas como exactitud sobre duplicados reales.
> 6. Comprueba si existen fotografías locales autorizadas. Evalúa pHash y distancia de Hamming únicamente si se cumple esta condición; en caso contrario, documenta su inviabilidad sin implementar el método.
> 7. Genera una muestra de 20–30 pares prioritarios para mi revisión personal, incluyendo candidatos altos, coincidencias entre portales, galerías compartidas y nuevos candidatos relevantes. Presenta atributos comparables, evidencias, discrepancias y campos vacíos para mi decisión: misma vivienda, viviendas diferentes o indeterminado.
>
> ## Salidas
>
> - data/interim/deduplicacion_complementaria_registro.json
> - data/interim/muestra_revision_manual.csv
> - docs/deduplicacion_complementaria.md
>
> Reporta cobertura de HTML, evidencias nuevas, comparación de métodos, métricas sintéticas y limitaciones.
>
> No fuerces confirmaciones, elimines registros, modifiques los originales, descargues imágenes, utilices coordenadas, datos personales ni servicios externos.
>
> Código sencillo, reproducible y ampliamente comentado en español. Reutiliza dependencias existentes y justifica cualquier incorporación. Mantén redacción académica en la documentación.
>
> Añade pruebas unitarias, registra el prompt y proporciona los comandos para mi ejecución personal.
>
> No hagas commit ni push. Entrega un resumen compacto. No avances a la Fase 4.3.

# Fase 4.3 — Cierre definitivo de ingeniería de datos

El equipo ha decidido cerrar la etapa de experimentación y comenzar Machine Learning. Se realizó una revisión documental asistida por IA de los 27 pares de `muestra_revision_manual.csv`, contrastándolos con el dataset.

## 1. Cierre de deduplicación

Incorpora las siguientes conclusiones de la revisión:

- Pares 1, 2, 5, 12, 13 y 21: duplicados probables, no confirmados físicamente.
- Par 22: candidato especialmente sólido entre portales, correspondiente a los anuncios `151720666` de Plusvalía y `ac6d-a26e-19c499a-69362c485c11-787f` de iCasas. Coinciden precio, ubicación, descripción y características poco comunes.
- Para el par 22, conserva en el dataset principal el registro con mayor calidad y completitud. Separa el otro como duplicado probable, conservando su trazabilidad y posibilidad de recuperación.
- Conserva los demás anuncios elegibles cuando no exista evidencia suficiente para excluirlos.
- Documenta individualmente la revisión de los 27 pares, utilizando la evidencia disponible. No inventes confirmaciones de identidad física ni validaciones humanas.
- Mantén los grupos preventivos para controlar la fuga de información.
- No realices nuevos experimentos de deduplicación.

## 2. Correcciones finales

- Revisa y resuelve las 35 inconsistencias numéricas identificadas anteriormente, siguiendo la evidencia documentada.
- Revisa los precios de USD 350 y USD 580 de los anuncios de iCasas:
  - `3ddd-85fb-e508c5f0-556a994bce88-415a`
  - `2e19-bedd-f9c987d6-7cb11414950-1273`
- Si no existe evidencia suficiente de que representan precios completos de venta, sepáralos como pendientes.
- Mantén separado el anuncio de USD 1.
- Conserva los valores extremos plausibles.
- No imputes, escales, codifiques ni realices Feature Selection todavía.
- Mantén el esquema original de 27 columnas.

## 3. Dataset definitivo

Implementa `src/cleaning/construir_dataset_final.py`.

Genera:

- `data/processed/dataset_final.csv`
- `data/processed/grupos_preventivos.csv`
- `data/interim/dataset_pendiente_final.csv`
- `data/interim/duplicados_reservados.csv`
- `data/interim/construccion_final_registro.json`
- `docs/dataset_final.md`
- `docs/diccionario_datos.md`

Garantiza:

- Integridad y trazabilidad de los 1.624 anuncios originales.
- Identificadores únicos por `source + listing_id`.
- Precio objetivo positivo y elegibilidad territorial.
- Correspondencia exacta entre el dataset final y los grupos preventivos.
- Identificadores individuales para anuncios sin relaciones.
- Conservación de los originales.
- Ausencia de datos personales en los archivos destinados al modelado y entrega.
- Reporte de anuncios finales, pendientes, reservados y excluidos.
- Documentación de valores faltantes, unidades y significado de las 27 variables.

No presentes el número de anuncios finales como número confirmado de viviendas físicamente únicas.

## 4. Reorganización del proyecto

El proyecto utilizará un notebook principal de Google Colab como informe académico y pipeline de Machine Learning.

Revisa la estructura actual:

- Conserva scripts, configuraciones, pruebas y documentación necesarios para reproducir la ingeniería de datos.
- Conserva `notebooks/` para el notebook principal.
- Elimina únicamente carpetas estructurales vacías que resulten redundantes con el nuevo enfoque.
- Evalúa `models/`, `reports/`, `src/modeling/`, `src/evaluation/` y `src/preprocessing/`. Si contienen únicamente marcadores vacíos y no tienen referencias necesarias, pueden retirarse.
- No elimines datos originales, registros históricos, scripts funcionales ni evidencias de las decisiones metodológicas.
- No elimines el entorno virtual local.
- Mantén los archivos restringidos y voluminosos fuera de Git.

## 5. Documentación académica

Actualiza `README.md` y los documentos técnicos para utilizar una redacción académica y profesional desde la perspectiva del equipo.

- Elimina referencias innecesarias al Chat Master, aprobaciones entre chats e instrucciones internas de trabajo.
- Conserva `AGENTS.md` como archivo de instrucciones internas.
- Conserva íntegro el registro histórico de prompts.
- Verifica el requisito de incluir los prompts como comentarios en el código correspondiente.
- Actualiza las instrucciones de reproducción.
- Documenta las limitaciones de deduplicación, geolocalización y reutilización de datos.

## 6. Validación y entrega

Añade pruebas unitarias y verifica la integridad de las salidas.

Entrega un resumen compacto con:

- Cantidad definitiva de anuncios.
- Distribución por portal y tipo de vivienda.
- Correcciones aplicadas.
- Registros reservados, pendientes y excluidos.
- Número y tamaños de grupos preventivos.
- Archivos creados, modificados y carpetas retiradas.
- Porcentajes de valores faltantes.
- Comandos para mi ejecución personal.

Prioriza simplicidad, rapidez, reproducibilidad y ahorro de tokens.

No implementes todavía modelos predictivos. No hagas commit ni push automáticamente.

El objetivo es cerrar ingeniería de datos en esta fase y comenzar inmediatamente el notebook de Machine Learning.

Decisiones definitivas de reorganización aprobadas tras revisar el ZIP:

- Elimina las carpetas models/, reports/, src/preprocessing/, src/modeling/ y src/evaluation/, incluyendo sus marcadores vacíos. Se ha comprobado que no contienen código funcional en el ZIP revisado. Verifica que esto siga siendo cierto en el estado actual.
- Actualiza AGENTS.md, README.md, .gitignore y docs/arquitectura.md para reflejar la nueva estructura.
- Todo el preprocesamiento, Feature Selection, entrenamiento, optimización, evaluación y visualizaciones se desarrollará en un notebook principal de Colab.
- Conserva notebooks/, tests/, config/, docs/ y los scripts funcionales de ingeniería de datos.
- Excluye del dataset final los duplicados probables cuya reserva se ha aprobado, conservando su registro auxiliar para trazabilidad.
- No repitas las investigaciones anteriores ni abras nuevas fases de experimentación.
- Simplifica la estructura y cierra definitivamente la ingeniería de datos.

Estas decisiones están aprobadas. Procede con la implementación, pruebas y generación del dataset final. No hagas commit ni push automáticamente.
