# Sprint 07 — Review
Estado: entregas 1 a 3 implementadas, **sin aceptar**. La entrega 4 no ha empezado.

| Criterio | Evidencia real | Resultado |
|---|---|---|
| A07-01 | Entregas 1 a 3: pruebas unitarias y de integración, `docs/api/openapi.json` | PARCIAL |
| A07-02 | Entrega 2: pruebas, ensayo y publicación en la base principal | PARCIAL |
| A07-03 | Entrega 4 | PENDING |
| A07-04 | Entregas 1 a 3: tiempos, CORS, `Host`, inyección SQL y redacción de errores | PARCIAL |

## Implementación (entrega 1)
`/leagues`, `/fixtures`, `/fixtures/{id}`, `/teams` y `/teams/{id}/metrics`, con la base común. Sin migraciones, dependencias ni cambios de frontend. Detalles en «Precisiones de implementación (entrega 1)» del [diseño](DESIGN.md).

## Pruebas (2026-12-26, Windows 11, Python 3.12, PostgreSQL 17 en Docker)
- `uv lock --check`, Ruff, Black, `git diff --check`: sin errores.
- mypy: 113 archivos en `src` y 11 en `football_api`, sin errores.
- Unitarias: 825 pasan. Integración en cuatro bases `*_test`: 210 pasan.
- Fallas inyectadas: clave sin desempate por id, `as_of` ignorado, cursor sin filtros, cursor de más en la última página, ausente promediado como cero, cualquier `Host`, mensaje de excepción en el registro, transacción con escritura, métricas atrasadas ignoradas, estado interpolado en SQL y cobertura desconocida como cero. Todas detectadas; la del cursor de más exigió añadir una prueba.

## Comprobación manual (base principal, sólo lectura, puerto 8010)
`/fixtures` recorrido completo: 6.667 ids distintos en 67 páginas, ordenados. 30 solicitudes por caso tras calentamiento, en el mismo equipo y sin carga concurrente:

| Caso | p50 ms | p95 ms |
|---|---|---|
| `/leagues` | 35 | 44 |
| `/fixtures` | 83 | 136 |
| `/fixtures?limit=100` | 78 | 109 |
| `/fixtures` con liga, temporada y estado | 37 | 67 |
| `/fixtures/{id}` | 8 | 14 |
| `/fixtures/{id}?as_of=` | 10 | 16 |
| `/teams` | 22 | 35 |
| `/teams?search=` | 20 | 28 |
| `/teams/{id}/metrics` | 32 | 61 |

Comprobación aparte: los indicadores de los 166 equipos de 2023/24 coinciden con un cálculo independiente en SQL; `/fixtures`, `/teams` y `/leagues` recorridos por páginas dan 6.667, 263 y 7 ids sin repetir; las rutas responden también a través del proxy de Vite; con la base inaccesible, 503 en 2,2 s sin datos de conexión en la respuesta ni en el registro.

Todos respondieron 200 y cumplen el objetivo de p95 menor a 200 ms. 404, 422, 400 (`Host`) y 405 con el formato común.

## Implementación (entrega 2)
`/fixtures/{id}/predictions`, `/models`, `/models/{id}/metrics`, `models publish`, la migración 0012 y las correcciones que dejó la revisión de la entrega 1. Sin dependencias ni cambios de frontend. Detalles en «Precisiones de implementación (entrega 2)» del [diseño](DESIGN.md).

## Pruebas de la entrega 2 (2026-12-26, mismo entorno)
- `uv lock --check`, Ruff, Black, `git diff --check`: sin errores.
- mypy: 119 archivos en `src` y 12 en `football_api`, sin errores.
- Unitarias: 871 pasan. Integración en cuatro bases `*_test`: 235 pasan.
- Fallas inyectadas: bloques de ajuste publicados, hash del registro ignorado, hash del CSV ignorado, probabilidades calibradas, goles ausentes como cero (al publicar y al leer), campeón equivocado, artefacto siempre declarado, copas modeladas, corte anterior servido y NumPy cargado por la API. Las pruebas detectaron todas.

## Ensayo con datos reales
En `football_s07b_test`, copia de la base principal, borrada al terminar:

- Migración 0012 y publicación: el ensayo anunció 24.528 filas sin escribir; `--write` insertó 24.528 y la repetición, 0. Cada corrida tardó unos 30 s.
- 3.504 filas por versión (1.752 por temporada). Con goles: M0, M2 y M3; con matriz: M2 y M3; del artefacto registrado: sólo 2023/24. La tabla ocupa 28 MB.
- Con una copia alterada de `predictions.csv`, el comando no publicó.
- Segundo ensayo en otra copia, tras exigir también la fecha de inicio del partido: mismas cifras, y una comparación escrita aparte dio 0 diferencias en las 24.528 filas guardadas y en 600 pedidas por HTTP.
- Las 24.528 filas, pedidas por HTTP en el puerto 8010, coinciden con el CSV en probabilidades, goles, `tail` y bloque: 0 diferencias. En todas las peticiones, p50 9 ms y p95 19 ms.

30 solicitudes por caso tras calentamiento:

| Caso | p50 ms | p95 ms |
|---|---|---|
| Predicción del campeón | 7 | 10 |
| Predicción M3 con matriz | 8 | 12 |
| Predicción de copa | 4 | 6 |
| Predicción de 2022/23 | 3 | 4 |
| `/models` | 8 | 14 |
| `/models/{id}/metrics` | 7 | 10 |

## Publicación en la base principal (2026-12-26, autorizada)
Respaldo local previo, migración 0012, ensayo (24.528 nuevas) y `publish --write` (24.528 insertadas). Los conteos de partidos, revisiones, métricas, versiones y aperturas no cambiaron. Las 24.528 filas pedidas a la API coinciden con el CSV en probabilidades, goles de ambos equipos, `tail` y bloque: 0 diferencias.

## Pendiente de la entrega 2
- La publicación lee `artifacts/final` y `artifacts/registry`, que son locales y no están en Git.

## Implementación (entrega 3)
`/fixtures/{id}/injuries`, `/events`, `/statistics`, `/players/{id}/metrics`, `/data/runs`, `/data/coverage`, `/data/quota` y las correcciones de la revisión de la entrega 2. Sin migraciones, índices, dependencias ni cambios de frontend. Detalles en «Precisiones de implementación (entrega 3)» del [diseño](DESIGN.md).

## Pruebas de la entrega 3 (2026-12-26, mismo entorno)
- `uv lock --check`, Ruff, Black, `git diff --check`: sin errores.
- mypy: 124 archivos en `src` y 14 en `football_api`, sin errores.
- Unitarias: 912 pasan. Integración en cuatro bases `*_test`: 244 pasan.
- Fallas inyectadas: nunca recopilado como lista vacía, `as_of` ignorado, ausente promediado como cero, texto de error en ingestas, cursor de eventos y de ingestas sin filtros y cursor que sobrevive a una foto nueva. Todas detectadas.

## Comprobación con datos reales (base principal, sólo lectura, puerto 8010)
Comparado con SQL escrito aparte, sin diferencias:

- Lesiones de los 6.667 partidos: 2.106 `available`, 198 `empty`, 4.363 `not_collected`; mismas cantidades de filas.
- Eventos (68) y estadísticas (136) de los 4 partidos de muestra; el resto, `not_collected`.
- Métricas de los 170 jugadores con estadísticas.
- 23 ingestas en 5 páginas y 21 temporadas de cobertura en 6 páginas, en el mismo orden.
- Cuota: 0 intentos en 24 horas; último saldo informado del 2026-12-23.

30 solicitudes por caso tras calentamiento, sin carga concurrente:

| Caso | p50 ms | p95 ms |
|---|---|---|
| Lesiones (partido con más filas) | 35 | 49 |
| Lesiones con `as_of` | 32 | 45 |
| Eventos | 32 | 46 |
| Estadísticas | 33 | 44 |
| Métricas de jugador | 46 | 60 |
| `/data/runs` | 32 | 47 |
| `/data/coverage?limit=100` | 59 | 95 |
| `/data/quota` | 32 | 43 |

## Pendiente de la entrega 3
- El cambio supera las 3.000 líneas; la mayor parte es `openapi.json`.
- Con datos reales no hay ejemplo de foto `empty` de eventos ni de código de fallo en ingestas: sólo en pruebas.

## Riesgos, deuda y acciones
- `--reload` no terminó de recargar en un backend lanzado en segundo plano, ni siquiera vigilando sólo el código; en una terminal no se comprobó. Si un cambio no aparece, reiniciar.
- `/fixtures` calcula la frescura sobre todos los partidos filtrados y la vista de revisiones vigentes se ordena en cada consulta. Con mucho más historial habrá que medir de nuevo.
- El contrato pedía el detalle con «lo que se sabe»: no hay marcador al descanso en silver.
- El registro de acceso de uvicorn incluye la cadena de consulta; el de la aplicación, no.

## Aceptación
Pendiente de revisión del usuario; no se autoriza la siguiente entrega automáticamente.
