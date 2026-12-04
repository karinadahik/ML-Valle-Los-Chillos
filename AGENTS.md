# Instrucciones del proyecto

## Alcance

- El proyecto académico estudia casas y departamentos en venta en el Valle de Los Chillos, Ecuador. La meta del dataset es de 700 a 1.000 viviendas únicas.
- El alcance actual es preparar la arquitectura. Espera las instrucciones del Chat Master para la delimitación, las variables y la implementación. Mantén las fases de análisis y modelado como plan.
- Usa HTML obtenido manualmente. Respeta las restricciones de acceso y evita la navegación automatizada y la recolección de datos personales.

## Desarrollo

- Mantén la lógica reutilizable en `src/`. Separa los extractores por portal dentro de `src/scraping/`, la ubicación y los sectores en `src/geolocation/` y la limpieza, deduplicación y consolidación en `src/cleaning/`.
- Reserva `src/preprocessing/`, `src/modeling/` y `src/evaluation/` para las fases posteriores. Los notebooks deben importar las funciones de `src/` y orquestar su ejecución.
- Usa `pathlib` y rutas relativas a una raíz de proyecto explícita. Conserva la separación de las etapas de datos, evita copias redundantes y preserva los originales.
- Mantén las pruebas cerca de su módulo correspondiente bajo `tests/` y documenta cambios de responsabilidades y del flujo en `docs/`.
- Usa Beautiful Soup y pandas para Data Engineering. Evalúa la necesidad y las condiciones de uso de GeoPandas, Shapely y cualquier servicio de geocodificación antes de incorporarlos.
- Mantén los secretos en variables de entorno o en un gestor de credenciales. Versiona solo ejemplos sin secretos y archivos cuya redistribución esté autorizada. Revisa el contenido de los archivos propuestos antes de agregarlos a Git.

## Git

- Prepara la estructura inicial en `main`. Usa `feature/data-engineering` para scraping, geolocalización y limpieza, y `feature/machine-learning` para análisis y modelos.
- Presenta la lista de archivos que se incluirán y solicita autorización antes de cualquier commit o push.
