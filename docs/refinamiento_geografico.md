# Fase 2.2 — Diagnóstico de refinamiento geográfico

Se revisan los 1624 anuncios. El consolidado aporta la evidencia y el CSV geográfico de la fase 2.1 se utiliza solo como línea base de cobertura para evitar corroboración circular. Se verificaron las claves y el orden de ambos archivos. Los hashes de los CSV de `data/interim/` permanecieron iguales.

## Reglas

- Fórmulas como «casa en Conocoto», «venta en Sangolquí» y «ubicada en La Armenia» indican ubicación efectiva. Los patrones mantienen límites de palabra y separan referencias de cercanía, tramos, negaciones y menciones sin contexto.
- «Sector», «barrio» y «urbanización» se tratan como rótulos coloquiales. «Sector Conocoto» aporta una mención de Conocoto según el catálogo. Una afirmación formal como «parroquia La Armenia» o un valor incompatible con el tipo del campo se señala para revisión.
- Se evalúan `title`, `description`, `location_raw` y los campos geográficos existentes. En URL solo se revisa el slug si dominio, ruta e ID de Plusvalía son válidos. Se descartan parámetros y fragmentos. Los slugs aportan indicios débiles, y las rutas opacas de iCasas no aportan topónimos.
- La confianza se evalúa por campo. Un lugar efectivo único respaldado por el campo tipado o `location_raw` tiene confianza alta. Una ubicación única y explícita en texto o `location` tiene confianza media. Indicios, ambigüedades y contradicciones tienen confianza baja. Son reglas cualitativas.
- Dos localizaciones efectivas del mismo tipo que discrepan constituyen una contradicción. Una alternativa aislada frente a una ubicación efectiva queda como ambigua. Las referencias de cercanía no compiten. La evidencia de sector y de parroquia se evalúa de forma independiente.

El ID `151064531` tiene Sangolquí en `location_raw` y `location`, y menciones aisladas a Cotogchoa y Sangolquí en la descripción. El diagnóstico marca la parroquia como **ambigua** y deja intacto Sangolquí, asignado en la fase 2.1.

## Cobertura potencial

El potencial suma a la cobertura actual los candidatos únicos de confianza alta o media en campos vacíos. La condición de candidato único exige evidencia efectiva. Por eso, de las 37 parroquias faltantes con indicios, 7 tienen candidato único de confianza media, 26 solo indicios y 4 una contradicción. Se aplicaron **cero asignaciones**.

| Grupo | Campo | Faltantes | Con indicios | Únicos alta | Únicos media | Actual | Potencial tras revisión |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Global | `location` | 17 | 5 | 0 | 1 | 98,95 % | 99,01 % |
| Global | `sector` | 1392 | 51 | 0 | 4 | 14,29 % | 14,53 % |
| Global | `parish` | 402 | 37 | 0 | 7 | 75,25 % | 75,68 % |
| Plusvalía | `location` | 17 | 5 | 0 | 1 | 98,22 % | 98,32 % |
| Plusvalía | `sector` | 783 | 30 | 0 | 1 | 17,84 % | 17,94 % |
| Plusvalía | `parish` | 402 | 37 | 0 | 7 | 57,82 % | 58,55 % |
| iCasas | `location` | 0 | 0 | 0 | 0 | 100,00 % | 100,00 % |
| iCasas | `sector` | 609 | 21 | 0 | 3 | 9,24 % | 9,69 % |
| iCasas | `parish` | 0 | 0 | 0 | 0 | 100,00 % | 100,00 % |

La muestra contiene **31 anuncios en 21 estratos**, hasta dos por portal, campo, estado y confianza, e incluye el ID solicitado. Es una selección reproducible para revisar reglas, sin pretensión estadística.

## Relaciones sector–parroquia pendientes

Estas parejas coocurren como candidatos independientes. Su frecuencia no confirma una relación administrativa. Ninguna se incorporó al catálogo.

| Sector | Parroquia candidata | Coocurrencias |
| --- | --- | ---: |
| La Armenia | Conocoto | 62 |
| La Armenia | San Rafael | 3 |
| La Colina | Sangolquí | 6 |
| Mirasierra | Alangasí | 30 |
| Mirasierra | Amaguaña | 1 |
| Mirasierra | San Rafael | 2 |

## Ejecución local

Desde la raíz del proyecto, en PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests/geolocation -v
.\.venv\Scripts\python.exe -X utf8 -B -m src.geolocation.normalizar_ubicaciones --modo diagnostico
```

Pasaron las 14 pruebas. El diagnóstico escribe `data/interim/diagnostico_geografico_registro.json` y `data/interim/diagnostico_geografico_muestra.json`. El modo previo de la fase 2.1 conserva su comportamiento.
