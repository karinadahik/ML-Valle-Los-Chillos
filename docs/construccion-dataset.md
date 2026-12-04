# Construcción del dataset inmobiliario

La meta es reunir de 700 a 1.000 viviendas únicas, entre casas y departamentos en venta. El Chat Master definirá la delimitación geográfica y las variables definitivas.

1. Conserva en `data/raw_html/` los HTML obtenidos manualmente. Escribe los resultados en otras carpetas para preservar los originales. Respeta las restricciones de acceso y evita recolectar datos personales.
2. Inspecciona la estructura de las páginas y desarrolla un extractor por portal. Guarda los registros extraídos en `data/raw/`. Define los selectores después de revisar muestras reales.
3. Guarda las referencias geográficas autorizadas en `data/geospatial/`. Geolocaliza los registros y normaliza los sectores según la delimitación aprobada. Mantén identificables los casos con ubicación incierta para revisión.
4. Usa `data/interim/` para los resultados de geolocalización y limpieza que sea necesario guardar. Valida los registros según las variables aprobadas y revisa duplicados dentro de cada portal y entre portales antes de consolidar. Conserva la trazabilidad de las decisiones.
5. Escribe el dataset consolidado en `data/processed/`. Comprueba el total de viviendas únicas y su cobertura geográfica antes de considerar cumplida la meta. Evita copias que se puedan regenerar a partir de los insumos y el código.

Los contenidos de las cinco carpetas de datos quedan excluidos de Git por defecto. Cualquier publicación requiere confirmar los permisos de redistribución y revisar los archivos propuestos. Antes de incorporar un servicio de geocodificación, evalúa sus condiciones de uso y qué datos se pueden enviar.
