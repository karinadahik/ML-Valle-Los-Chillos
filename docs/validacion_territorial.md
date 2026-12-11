# Fase 2.3 — Validación y enriquecimiento territorial

## Alcance de las referencias municipales

Se registran los enlaces aportados por el Master. Durante esta ejecución no se abrieron ni se verificó su contenido íntegro. Los títulos y la relación que se propuso para cada referencia delimitan su uso como contexto.

| Referencia | Alcance para esta auditoría | Fuente aportada |
| --- | --- | --- |
| La Armenia–Conocoto | Referencia municipal asociada a dos calles de La Armenia. La relación queda como posible para un anuncio que identifique ese territorio con evidencia propia. | [EPMMOP, intervención vial](https://epmmop.quito.gob.ec/movilidad-mas-segura-en-conocoto-cambia-el-sentido-de-dos-calles-clave-en-la-armenia/) |
| Mirasierra–Alangasí | Referencia a un espacio público concreto. La relación queda como posible y requiere verificar el anuncio individual. | [Quito Informa, Parque de la Mujer](https://quitoinforma.quito.gob.ec/2022/08/26/parque-de-la-mujer-de-mirasierra-mas-seguro-e-iluminado/) |
| La Colina Alta–Sangolquí | Referencia a La Colina Alta. Se conserva el nombre completo y se evita usarlo como alias de La Colina. | [Municipio de Rumiñahui, centro de acopio](https://www.ruminahui.gob.ec/ruminahui-fue-elegido-centro-de-acopio-para-abastecimiento-de-alimentos-en-pichincha/) |
| Fajardo | Referencia municipal cuyo título usa «parroquia Fajardo». El catálogo mantiene Fajardo conforme a la delimitación del Master. | [Municipio de Rumiñahui, socialización de proyectos](https://www.ruminahui.gob.ec/socializacion-de-proyectos-a-la-parroquia-fajardo/) |

Ninguna referencia se convierte en una regla universal sector–parroquia. Las frecuencias y los filtros de búsqueda quedan fuera de la decisión individual.

## Método y resultados

El modo `territorial` reutiliza el catálogo, el análisis contextual y el diagnóstico de la fase 2.2. Comprueba primero que los hashes de los CSV coincidan con el diagnóstico. Busca cada publicación por portal e ID. En Plusvalía coteja la jerarquía pública `postingLocation.location`, el rótulo de la tarjeta y los topónimos explícitos de título y descripción. En iCasas valida la unión por la clave interna y revisa `item_category3`, `addressLocality` y el contexto textual. El registro conserva nombres del catálogo, selectores y procedencia, sin copiar textos completos, direcciones o coordenadas.

Se localizaron las fichas de **144 anuncios distintos**. El universo incluye los 132 anuncios con sector pero sin parroquia, 12 candidatos de confianza media correspondientes a 11 anuncios y el caso prioritario. Se revisaron **145 pares anuncio–campo**. No se registraron errores ni fichas faltantes.

| Sector registrado y parroquia faltante | Anuncios | Propuestas de parroquia |
| --- | ---: | ---: |
| La Armenia | 123 | 0 |
| Mirasierra | 8 | 0 |
| La Colina | 1 | 0 |
| **Total** | **132** | **0** |

Una propuesta **verificada en ficha** exige un topónimo individual estructurado, único y sin conflicto. Las **posibles** conservan un candidato efectivo de texto sin respaldo estructurado adicional. Una **contradicción** conserva la evidencia discrepante y bloquea la propuesta. En esta revisión quedaron 12 propuestas posibles y ninguna nueva verificada en ficha. Los 132 restantes conservaron la parroquia pendiente.

Para `151064531`, la taxonomía y el rótulo DOM dicen Sangolquí, mientras la descripción contiene una afirmación de ubicación en Cotogchoa y otra referencia a Sangolquí en sentido de cercanía. Se marca **contradictorio** y queda sin propuesta. El valor Sangolquí de la fase 2.1 no se modificó.

## Cobertura si se validaran todas las propuestas posibles

| Campo | Cobertura actual | Nuevas propuestas posibles | Cobertura potencial |
| --- | ---: | ---: | ---: |
| `location` | 1607/1624 (98,95 %) | 1 | 1608/1624 (99,01 %) |
| `sector` | 232/1624 (14,29 %) | 4 | 236/1624 (14,53 %) |
| `parish` | 1222/1624 (75,25 %) | 7 | 1229/1624 (75,68 %) |

Las propuestas son por campo. Una misma ficha puede aportar más de una. Se aplicaron cero asignaciones y se verificó que los CSV conservan sus hashes.

## Ejecución local

Desde la raíz del proyecto en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.normalizar_ubicaciones --modo territorial
```

El modo genera únicamente `data/interim/validacion_territorial_registro.json`. Se utiliza el diagnóstico local de la fase 2.2 como entrada. Pasaron las 19 pruebas.
