# Inspección local de HTML de Plusvalía

## Inventario y ejecución

En la fase 1.1 se encontraron los originales directamente en `data/raw_html/` y se seleccionaron las páginas 1 y 2 según la numeración de los nombres. En la fase 1.2 el inventario completo se movió a `data/raw_html/plusvalia/`. El archivo sin número es la página 1. Se verificó Beautiful Soup 4.15.0 y pandas 3.1.2 en `.venv`.

| Página | Nombre del archivo | Tamaño (bytes) |
| ---: | --- | ---: |
| 1 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Plusvalía.html` | 1.289.821 |
| 2 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 2 - Plusvalía.html` | 1.285.718 |
| 3 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 3 - Plusvalía.html` | 1.285.131 |
| 4 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 4 - Plusvalía.html` | 1.287.817 |
| 5 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 5 - Plusvalía.html` | 1.256.380 |
| 6 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 6 - Plusvalía.html` | 1.300.223 |
| 7 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 7 - Plusvalía.html` | 1.299.707 |
| 8 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 8 - Plusvalía.html` | 1.266.977 |
| 9 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 9 - Plusvalía.html` | 1.256.915 |
| 10 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 10 - Plusvalía.html` | 1.269.033 |
| 11 | `304 Casas o Departamentos en venta en Los Chillos, Quito - Pagina 11 - Plusvalía.html` | 652.102 |

Desde la raíz del proyecto, ejecuta en la terminal PowerShell de VS Code:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m src.scraping.inspeccionar_plusvalia
```

El script imprime el inventario, los conteos y la cobertura de campos. Lee los HTML en modo de solo lectura y no ejecuta el JavaScript incorporado.

## Tarjetas y comparación en las páginas 1 y 2 — Fase 1.1

Cada anuncio se agrupa en un `div.postingsList-module__card-container` con una tarjeta interna `div.postingCardLayout-module__posting-card-layout`. El selector verificado para la tarjeta es `div[data-id][data-posting-type][data-to-posting]`. `data-id` identifica el anuncio, `data-posting-type` distingue propiedad y desarrollo, y `data-to-posting` contiene la ruta al detalle.

| Observación | Página 1 | Página 2 |
| --- | ---: | ---: |
| Tarjetas e identificadores distintos dentro de la página | 30 | 30 |
| Tarjetas `PROPERTY` | 29 | 30 |
| Tarjetas `DEVELOPMENT` | 1 | 0 |
| Casas, según el estado precargado | 20 | 23 |
| Departamentos, según el estado precargado | 9 | 7 |
| Registros del estado precargado | 30 | 30 |

Los identificadores del DOM y del estado precargado coinciden en cada página. La intersección entre páginas es de cero identificadores. Comparten el mismo patrón de tarjeta y las mismas rutas principales de datos. Los 60 identificadores corresponden a anuncios distintos, y con esta inspección aún no se puede determinar si dos anuncios representan una misma vivienda. La tarjeta de desarrollo presenta rangos y unidades agrupadas.

## Datos estructurados

- `script#preloadedData` contiene una asignación a `window.__PRELOADED_STATE__`. El objeto JSON inicial contiene `listStore.listPostings[]` con un registro por tarjeta. Después del objeto hay otras sentencias. El script de inspección lee solo el objeto JSON inicial.
- `script[type="application/ld+json"]` contiene 32 bloques en cada página. Hay un bloque `Organization`, un `RealEstateListing` y 30 bloques `House` o `Apartment`. `RealEstateListing.mainEntity` tiene 30 entradas y expone, entre otras claves, `datePosted` y `contentLocation`. Su `offers.offerCount` vale 304 en la primera página y representa el total anunciado por el listado, que se distingue del conteo de tarjetas del archivo. En la página 1, los tipos JSON-LD son 21 `House` y nueve `Apartment`, mientras que el estado precargado distingue un desarrollo entre esas 30 tarjetas.
- Los bloques `script[type="application/json"]` identificados por `__LOADABLE_REQUIRED_CHUNKS__` y `__LOADABLE_REQUIRED_CHUNKS___ext` describen recursos de la aplicación.

## Campos verificados

Los selectores DOM se evalúan dentro de cada tarjeta. Las rutas JSON son relativas a cada elemento de `listStore.listPostings[]` en `script#preloadedData`.

| Campo | Selector CSS o atributo DOM | Ruta JSON | Ejemplo observado |
| --- | --- | --- | --- |
| Identificador del anuncio | Tarjeta, atributo `data-id` | `postingId` | `149191599` |
| Modalidad de tarjeta | Tarjeta, atributo `data-posting-type` | | `PROPERTY`, `DEVELOPMENT` |
| Precio y moneda | `h2[data-qa="POSTING_CARD_PRICE"]` | `priceOperationTypes[].prices[].amount`, `currency` en el mismo objeto | USD 85.000 |
| Operación | | `priceOperationTypes[].operationType.name` | Venta |
| Tipo de inmueble | | `realEstateType.name` | Casas, Departamentos |
| Ubicación general | `h4[data-qa="POSTING_CARD_LOCATION"]` | `postingLocation.location.name` | Los Chillos, Quito en el DOM; Los Chillos en JSON |
| Superficie total | Selector de características, texto con `m² tot.` | `mainFeatures.CFT100.value` | 130 m² |
| Superficie cubierta | | `mainFeatures.CFT101.value` | 119 m² |
| Habitaciones | Selector de características, texto con `hab.` | `mainFeatures.CFT2.value` | 4 |
| Baños | Selector de características, texto con `baño` o `baños` | `mainFeatures.CFT3.value` | 3 |
| Estacionamientos | Selector de características, texto con `estac.` | `mainFeatures.CFT7.value` | 1 |
| Medio baño | | `mainFeatures.CFT4.value` | 1 |
| Antigüedad | | `mainFeatures.CFT5.value` | 14 |
| Alícuota | `[data-qa="expensas"]` | `expenses.amount`, `expenses.currency` | USD 60 Alícuota |
| Descripción | `h2[data-qa="POSTING_CARD_DESCRIPTION"]` | `descriptionNormalized` | Solo se verificó presencia. |
| Coordenadas | | `postingLocation.postingGeolocation.geolocation.latitude` y `longitude` en el mismo objeto | Solo se verificó presencia. |

El selector de características es `h3[data-qa="POSTING_CARD_FEATURES"] span.postingMainFeatures-module__posting-main-features-span`. Las características compactas comparten clase. Su tipo se distingue por el texto y no por su posición. La alícuota puede estar anidada en dos elementos con el mismo `data-qa`, por lo que contar nodos no equivale a contar tarjetas con alícuota.

El estado precargado tiene superficie cubierta en 29 y 28 registros, y antigüedad en 17 y 9, respectivamente. El campo independiente `antiquity` estaba vacío en ambas páginas. El valor de antigüedad se observó en `mainFeatures.CFT5.value`.

## Coordenadas y alcance

Se encontraron pares en 30 de 30 registros de la página 1 y 29 de 30 de la página 2. La visibilidad figura como `null` en los 59 pares. Esto confirma la presencia de coordenadas en los HTML, con precisión y permiso de uso pendientes de confirmar. No se copiaron los pares, direcciones, datos de contacto ni textos de descripción, y no se utilizaron servicios externos.

La fase 1.1 revisó en detalle las dos primeras páginas. La fase 1.2 amplió la auditoría a las 11.

## Validación completa de los 11 HTML — Fase 1.2

Los 11 originales se movieron a `data/raw_html/plusvalia/` con los nombres y tamaños del inventario anterior. Los hashes SHA-256 de cada archivo coincidieron antes y después del movimiento. Git ignora los 11 HTML en su nueva ubicación.

### Conteos y estructura

| Página | DOM | Estado JSON | PROPERTY | DEVELOPMENT | Casas | Departamentos | IDs coincidentes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 30 | 30 | 29 | 1 | 20 | 9 | Sí |
| 2 | 30 | 30 | 30 | 0 | 23 | 7 | Sí |
| 3 | 30 | 30 | 30 | 0 | 27 | 3 | Sí |
| 4 | 30 | 30 | 30 | 0 | 28 | 2 | Sí |
| 5 | 30 | 30 | 30 | 0 | 26 | 4 | Sí |
| 6 | 30 | 30 | 30 | 0 | 25 | 5 | Sí |
| 7 | 30 | 30 | 30 | 0 | 30 | 0 | Sí |
| 8 | 30 | 30 | 30 | 0 | 29 | 1 | Sí |
| 9 | 30 | 30 | 30 | 0 | 25 | 5 | Sí |
| 10 | 30 | 30 | 30 | 0 | 28 | 2 | Sí |
| 11 | 4 | 4 | 4 | 0 | 4 | 0 | Sí |
| **Total** | **304** | **304** | **303** | **1** | **265** | **38** | **11 de 11** |

En cada página hay una tarjeta por contenedor DOM, con la clase y los atributos ya documentados. Los 304 registros de `listStore.listPostings[]` comparten el conjunto de claves de primer nivel. Los objetos internos y la presencia de valores varían por anuncio. En las 11 páginas hay un JSON-LD `Organization` y un `RealEstateListing`. El tamaño de `mainEntity` coincide con el número de tarjetas de cada archivo.

Las frecuencias por identificador coinciden entre el DOM y el estado precargado en cada página. Se encontraron **304 identificadores distintos**, con **cero repetidos dentro de una página y cero repetidos entre páginas** en ambas fuentes. Los 11 listados JSON-LD declaran `offers.offerCount = 304`. La diferencia frente al total observado es **0 anuncios**. La deduplicación por identidad de vivienda queda pendiente.

### Cobertura absoluta y porcentual

El denominador es 304 en cada fuente. Incluye el anuncio de desarrollo. En el DOM se cuenta presencia del nodo o del atributo. En el JSON se cuenta presencia de un valor sin imputar faltantes. Cuando un campo está agrupado con otros en una fila, el conteo aplica a cada campo.

| Fuente | Campo | Presentes | Cobertura |
| --- | --- | ---: | ---: |
| DOM | Identificador, tipo de tarjeta y ruta al detalle | 304 | 100,00 % |
| DOM | Nodos de precio, ubicación, características y descripción | 304 | 100,00 % |
| DOM | Nodo de alícuota | 303 | 99,67 % |
| Estado JSON | Identificador, importe del precio, moneda del precio, operación, tipo y ubicación general | 304 | 100,00 % |
| Estado JSON | Alícuota y moneda de alícuota | 258 | 84,87 % |
| Estado JSON | Descripción, solo presencia | 304 | 100,00 % |
| Estado JSON | Clave independiente `antiquity` | 0 | 0,00 % |
| Estado JSON | Par de coordenadas, solo presencia | 277 | 91,12 % |
| Estado JSON | Superficie total, `CFT100` | 302 | 99,34 % |
| Estado JSON | Superficie cubierta, `CFT101` | 283 | 93,09 % |
| Estado JSON | Habitaciones, `CFT2` | 292 | 96,05 % |
| Estado JSON | Baños, `CFT3` | 296 | 97,37 % |
| Estado JSON | Estacionamientos, `CFT7` | 292 | 96,05 % |
| Estado JSON | Medio baño, `CFT4` | 254 | 83,55 % |
| Estado JSON | Antigüedad, `CFT5` | 192 | 63,16 % |
| JSON-LD | `mainEntity[].datePosted` y `mainEntity[].contentLocation` | 304 | 100,00 % |

### Consistencia de CFT y casos ambiguos

- `CFT100` y `CFT101` conservan el significado de superficie total y cubierta, respectivamente, y la unidad `m²` en casas y departamentos.
- `CFT2`, `CFT3`, `CFT7` y `CFT4` conservan el significado por código. Las variantes observadas son singular y plural. El campo `measure` es nulo.
- `CFT5` mantiene la etiqueta `Antigüedad`. Su unidad no está declarada en `measure`. Los conteos CFT se basan en valores escalares. Incluir pares completos de `minValue` y `maxValue` no aumentó la cobertura de los siete códigos.
- El desarrollo de la página 1 muestra rangos en el DOM y aparece como `House` en el conteo JSON-LD. El estado precargado lo identifica como `Desarrollos horizontales` y no aporta los siete CFT auditados para esa tarjeta. Se contaron 303 viviendas anunciadas de forma individual y un desarrollo, sin desagregar sus unidades.
- La presencia de alícuota en 303 tarjetas es un conteo de nodos. El importe estructurado está presente en 258 registros, incluidos 93 con valor cero. El cero se conservó como valor observado, con significado comercial pendiente.
- Los 277 pares de coordenadas tienen visibilidad nula. Su precisión y permiso de uso siguen pendientes. Los valores de los pares quedaron en los HTML originales.
- Se leyeron los 11 archivos y no se registraron errores de lectura, desajustes de identificadores ni estructuras inesperadas en las comprobaciones de la auditoría.

La inspección sigue limitada a archivos locales y a resultados agregados. El extractor definitivo queda pendiente de la revisión y del esquema de 27 variables del Chat Master.
