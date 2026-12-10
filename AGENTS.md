# Instrucciones del proyecto

## Alcance

- El proyecto académico estudia casas y departamentos anunciados en venta en el Valle de Los Chillos, Ecuador. Distingue anuncios de viviendas físicamente confirmadas.
- La ingeniería de datos se reproduce con los scripts existentes. Desarrolla preprocesamiento, selección de variables, entrenamiento, optimización, evaluación y visualizaciones en un notebook principal de Colab bajo `notebooks/`.
- Usa HTML obtenido manualmente. Respeta las restricciones de acceso y evita la navegación automatizada y la recolección de datos personales.

## Desarrollo

- Mantén la lógica reutilizable en `src/`. Separa los extractores por portal dentro de `src/scraping/`, la ubicación y los sectores en `src/geolocation/` y la limpieza, deduplicación y consolidación en `src/cleaning/`.
- El notebook consume las salidas finales autorizadas de ingeniería de datos. Usa los grupos preventivos para separar entrenamiento, prueba y validación cruzada.
- Conserva los prompts originales en `docs/prompts_scraping.md`. Incluye el prompt de implementación como comentario en el script correspondiente.
- Usa `pathlib` y rutas relativas a una raíz de proyecto explícita. Conserva la separación de las etapas de datos, evita copias redundantes y preserva los originales.
- Mantén las pruebas cerca de su módulo correspondiente bajo `tests/` y documenta cambios de responsabilidades y del flujo en `docs/`.
- Usa Beautiful Soup y pandas para Data Engineering. Evalúa la necesidad y las condiciones de uso de GeoPandas, Shapely y cualquier servicio de geocodificación antes de incorporarlos.
- Mantén los secretos en variables de entorno o en un gestor de credenciales. Versiona solo ejemplos sin secretos y archivos cuya redistribución esté autorizada. Revisa el contenido de los archivos propuestos antes de agregarlos a Git.

## Git

- Usa `feature/data-engineering` para ingeniería de datos y `feature/machine-learning` para análisis y modelos. `main` contiene la versión estable.
- Presenta la lista de archivos que se incluirán y solicita autorización antes de cualquier commit o push.
