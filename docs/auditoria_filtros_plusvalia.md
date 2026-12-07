# Auditoría de filtros de Plusvalía

Se revisaron recursivamente los **38 HTML guardados en las 10 carpetas** de `data/raw_html/`. Esta actualización incorpora las siete localidades añadidas después de la revisión inicial. El análisis solo leyó los archivos locales.

## Filtros activos y completitud por carpeta

| Carpeta en `data/raw_html/` | Ubicación e ID de zona del portal | Operación seleccionada | Tipos seleccionados | Páginas guardadas / anunciadas | Anuncios encontrados / anunciados | Particularidades |
| --- | --- | --- | --- | ---: | ---: | --- |
| `alangasi plusvalía/` | Alangasí (`101004674`) | Comprar | Casa y Departamento | 3/3 | 62/62 | Sin incidencias |
| `amaguaña plusvalía/` | Amaguaña (`101004673`) | Comprar | Casa y Departamento | 1/1 | 7/7 | Solo casas en los resultados |
| `armenia plusvalía/` | La Armenia (`130639`) | Comprar | Casa y Departamento | 4/4 | 108/108 | 1 desarrollo horizontal |
| `conocoto plusvalia/` | Conocoto (`130640`) | Comprar | Casa y Departamento | 9/9 | 261/261 | 2 desarrollos horizontales |
| `fajardo plusvalía/` | Fajardo (`305006084`) | Comprar | Casa y Departamento | 1/1 | 6/6 | Solo casas en los resultados |
| `la merced plusvalía/` | La Merced (`101004672`) | Comprar | Casa y Departamento | 1/1 | 3/3 | Sin incidencias |
| `plusvalia/` | Los Chillos (`130641`) | Comprar | Casa y Departamento | 11/11 | 304/304 | 1 desarrollo horizontal |
| `rumiñahui plusvalía/` | Rumiñahui (`101004968`) | Comprar | Casa y Departamento | 1/1 | 17/17 | 1 casa con Venta y Alquiler |
| `san rafael plusvalía/` | San Rafael (`18`) | Comprar | Casa y Departamento | 2/2 | 57/57 | Sin incidencias |
| `sangolqui plusvalia/` | Sangolqui (`117122`) | Comprar | Casa y Departamento | 5/5 | 132/132 | 1 casa con Venta y Alquiler |
| **Total** | | | | **38/38** | **957/957** | |

### Evidencia de los filtros

- **Estado JSON.** En las 38 páginas, `script#preloadedData` registra las selecciones en `listStore.appliedFilters`. `operationType` contiene solo `Comprar` (código `1`). `realestateType` contiene solo `Casa` (código `1`) y `Departamento` (código `2`). `location` identifica la zona de la tabla. `Alquilar` está disponible en el catálogo de opciones, fuera de las selecciones activas.
- **DOM.** El control `[data-qa="filters-operationRenderType"]` muestra `Comprar`. `.searchbox-module__stackLocation` muestra la zona de cada búsqueda y el encabezado `h1` indica «Casas o Departamentos en venta». El control de tipo muestra la etiqueta general `Inmuebles`. La confirmación de los dos tipos seleccionados proviene de `appliedFilters`.
- **Metadatos y paginación.** Las rutas canónicas locales contienen `/venta/` y la zona correspondiente. En cada carpeta, `listStore.paging.total` y `RealEstateListing.offers.offerCount` coinciden con las tarjetas guardadas. La numeración de los archivos y `paging.currentPage` cubren el intervalo completo anunciado. Los títulos y las rutas canónicas usan la agrupación de Plusvalía bajo Quito. En particular, la carpeta de Rumiñahui acredita la zona `101004968` del portal. El alcance sobre todo el cantón queda sin verificar.

## Resultados por tipo y operación

El tipo de inmueble se obtuvo de `realEstateType.name`. El atributo DOM `data-posting-type` distingue `PROPERTY` y `DEVELOPMENT`. Se leyeron las operaciones de cada ficha en `priceOperationTypes[].operationType.name` y cada anuncio se contó una sola vez.

| Búsqueda | Casas, solo Venta | Departamentos, solo Venta | Desarrollos horizontales, solo Venta | Casas, Venta y Alquiler | Solo Alquiler | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Alangasí | 59 | 3 | 0 | 0 | 0 | 62 |
| Amaguaña | 7 | 0 | 0 | 0 | 0 | 7 |
| La Armenia | 86 | 21 | 1 | 0 | 0 | 108 |
| Conocoto | 219 | 40 | 2 | 0 | 0 | 261 |
| Fajardo | 6 | 0 | 0 | 0 | 0 | 6 |
| La Merced | 2 | 1 | 0 | 0 | 0 | 3 |
| Los Chillos | 265 | 38 | 1 | 0 | 0 | 304 |
| Rumiñahui | 14 | 2 | 0 | 1 | 0 | 17 |
| San Rafael | 44 | 13 | 0 | 0 | 0 | 57 |
| Sangolqui | 117 | 14 | 0 | 1 | 0 | 132 |
| **Total** | **819** | **132** | **4** | **2** | **0** | **957** |

Los **957 anuncios incluyen venta**. Hay 955 de venta exclusiva y dos con operación mixta. Los IDs del DOM y del estado precargado coinciden en cada página. Hay 957 IDs distintos y cero repetidos dentro de las carpetas o entre ellas. Son conteos por publicación.

- **Operación mixta.** Los IDs `146955374` de Rumiñahui (página 1) y `149167517` de Sangolquí (página 4) ofrecen tanto Venta como Alquiler. Su presencia es compatible con el filtro Comprar. Si se exigen fichas de venta exclusiva, se pueden separar por ID sin repetir la descarga.
- **Desarrollos.** Plusvalía incluyó cuatro tarjetas `DEVELOPMENT` pese a que los tipos activos eran Casa y Departamento. Se encontraron en La Armenia (`147908220`), Conocoto (`145783058`, `142886606`) y Los Chillos (`145858491`). Se contabilizan por separado de las viviendas anunciadas individualmente.
- **Amaguaña y Fajardo.** Solo devolvieron casas. El estado precargado confirma que Departamento también estaba seleccionado.

## Búsquedas que sería necesario repetir

**Ninguna por filtros incorrectos o páginas faltantes.** Las diez carpetas coinciden con las zonas seleccionadas y contienen su paginación completa. Si la intención de la carpeta Rumiñahui era abarcar todo el cantón, la evidencia solo respalda la zona seleccionada por el portal. Esa cobertura territorial se tendría que comprobar de forma independiente.

Se conservaron los HTML, los CSV y el extractor. No se ejecutó JavaScript ni se utilizaron coordenadas o servicios externos.
