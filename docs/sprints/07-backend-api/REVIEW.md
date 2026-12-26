# Sprint 07 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-26. Entregas 1 a 4 implementadas y probadas.

| Criterio | Evidencia real | Resultado |
|---|---|---|
| A07-01 Endpoints conforman OpenAPI | 19 rutas en `docs/api/openapi.json`; una prueba falla si cambia sin regenerarlo, otra exige errores declarados y ejemplos válidos contra su esquema; pruebas de válido, 404, 422, 503, 500, paginación, frescura y `null` | Cumplido en pruebas |
| A07-02 Predicciones versionadas | Entrega 2: versión y corte en cada predicción, motivos sin predicción, cada probabilidad comparada con `predictions.csv` y publicación en la base principal | Cumplido |
| A07-03 Job idempotente y seguro | Carreras de la misma clave contra PostgreSQL y por HTTP (un solo trabajo), 409 con otro tipo, dos tipos fijos sin parámetros, rutas, URL y comandos rechazados, `Origin`, apagado por defecto y ensayo con un worker detenido a la fuerza | Cumplido en bases de prueba y ensayo; migración 0013 aplicada en la base principal |
| A07-04 Performance medida y secretos no expuestos | p95 máximo 167 ms en tres corridas de todas las rutas GET; CORS, `Host`, inyección SQL y redacción de errores y registros probados | Cumplido en este equipo |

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

## Implementación (entrega 4)
`POST /jobs`, `GET /jobs/{id}`, el worker `src.pipelines.jobs.cli`, la migración 0013, `ops/scripts/measure_api.py` y la corrección de la prueba de cuota, que dependía del presupuesto configurado en el equipo (fallaba con 50). Sin dependencias, índices de consulta ni cambios de frontend. Detalles en «Precisiones de implementación (entrega 4)» del [diseño](DESIGN.md).

## Pruebas de la entrega 4 (2026-12-26, mismo entorno)
- `uv lock --check`, Ruff, Black, `git diff --check`: sin errores.
- mypy: 129 archivos en `src` y 15 en `football_api`, sin errores.
- Unitarias: 977 pasan. Integración en cuatro bases `*_test`: 278 pasan.
- Correcciones tras la revisión: el worker continuo sobrevive a un corte de la base, también durante su primer trabajo (probado cortando las conexiones); `--drain` cuenta como fallido el trabajo abandonado que cierra y espera el que tenga otro worker, y la prueba de id inválido exige el código exacto.
- Migración 0013: subir, bajar y subir en las pruebas y en la copia de ensayo. Con trabajos pendientes, el downgrade se niega.
- Fallas inyectadas, todas detectadas y deshechas: bloqueo ignorado, testigo ignorado, sin `SKIP LOCKED`, carrera de idempotencia (consultar y luego insertar), tipo distinto aceptado, sin comprobar `Origin`, `Origin` por prefijo, `JOBS_ENABLED` ignorado, texto del error guardado, intentos sin límite, abandonados sin cierre, sin renovación, campos extra aceptados, cuerpo sin límite, temporada sellada abierta y lectura fuera de la transacción de sólo lectura.
- Una prueba nueva tenía una comprobación que dependía del azar (un dígito del id); se detectó al inyectar fallas y se corrigió. La del sello se repitió después.

## Ensayo con datos reales (entrega 4)
En `football_s07d_test`, copia de la base principal, borrada al terminar; la principal sigue en 0012 y sólo se leyó para copiarla.

- Sin `Origin` o con uno ajeno, 403; frontend y origen de la API, 202; clave repetida, mismo id; otro tipo, 409; campo `path`, 422.
- `work --drain` terminó los dos trabajos en el primer intento (0,14 s y 0,70 s). No cambió ninguna métrica ni se agregó ninguna foto de features, y el registro de cuota siguió con las mismas filas.
- Worker detenido a la fuerza con el trabajo en curso: antes, el bloqueo se había renovado y un segundo worker no lo tomó; vencido el bloqueo, otro lo terminó en el intento 2.

## Rendimiento (A07-04)
Equipo: Intel Core Ultra 7 265H (16 núcleos), 63,4 GB de RAM, SSD, Windows 11, Python 3.12, PostgreSQL 17 en Docker (16 CPU, 3,9 GB). Un proceso de uvicorn sin `--reload`, puerto 8010, copia de la base principal tras `ANALYZE` (6.667 partidos, 24.528 predicciones). Cliente en el mismo equipo; 30 solicitudes por ruta tras 3 de calentamiento, solas y luego concurrentes. Tiempos en ms; dos corridas (5 y 10 concurrentes), las columnas sin concurrencia son de la primera.

| Ruta (bajo `/api/v1`) | p50 | p95 | p95 con 5 | p95 con 10 |
|---|---|---|---|---|
| `/health` | 2 | 2 | 24 | 42 |
| `/ready` | 45 | 66 | 59 | 84 |
| `/leagues` | 30 | 38 | 81 | 150 |
| `/fixtures` | 100 | 163 | 117 | 106 |
| `/fixtures?limit=100` | 88 | 116 | 154 | 146 |
| `/fixtures?league_id=1&season=2023&status=FT` | 55 | 71 | 91 | 109 |
| `/fixtures/2685` | 5 | 7 | 13 | 57 |
| `/fixtures/2685?as_of=2027-01-01T00:00:00Z` | 8 | 27 | 35 | 76 |
| `/fixtures/2685/predictions` | 5 | 9 | 14 | 64 |
| `/fixtures/1604/injuries` | 15 | 23 | 48 | 55 |
| `/fixtures/1604/events` | 9 | 14 | 20 | 67 |
| `/fixtures/1604/statistics` | 6 | 9 | 42 | 82 |
| `/teams` | 21 | 24 | 46 | 70 |
| `/teams?search=united` | 13 | 16 | 46 | 56 |
| `/teams/56/metrics` | 28 | 35 | 48 | 95 |
| `/models` | 11 | 14 | 22 | 57 |
| `/models/{version}/metrics` | 7 | 10 | 32 | 71 |
| `/data/runs` | 12 | 32 | 18 | 56 |
| `/data/coverage?limit=100` | 14 | 29 | 63 | 73 |
| `/data/quota` | 9 | 10 | 18 | 54 |
| `/players/2701/metrics` | 18 | 27 | 34 | 80 |
| `/jobs/cf47b147-3b58-4a2d-b8d8-8e72c773f4c8` | 5 | 8 | 17 | 42 |

Se repite con `uv run python ops/scripts/measure_api.py --base URL` (menos de un minuto; opciones para elegir partido, equipo, jugador y trabajo). Los tiempos varían entre corridas: `/fixtures` dio p95 entre 51 y 163 ms sin concurrencia, y `/fixtures?limit=100` llegó a 167 en una corrida anterior. En esa corrida, `/health` concurrente dio 701 ms porque el script creaba los clientes dentro del tiempo medido; se corrigió. El primer `POST /jobs` tras arrancar tardó 220 ms (incluye abrir la conexión).

`EXPLAIN (ANALYZE, BUFFERS)` de `/fixtures?limit=100`, `/leagues` y `/data/coverage`: ninguna consulta pasa de 16 ms; las más costosas recorren y ordenan las 6.667 revisiones. **No se añade ningún índice.**

## Migración en la base principal (2026-12-26, autorizada)
Respaldo local previo y migración 0013. Los conteos de partidos, revisiones, métricas, features, versiones, aperturas, predicciones, cuota y respuestas originales no cambiaron; `metadata.jobs` quedó vacía. Los trabajos siguen apagados: `POST /jobs` responde 403 y las demás rutas funcionan.

## Pendiente de la entrega 4
- Añadir `JOBS_ENABLED=false` a `.env.example` (no se pudo editar desde la sesión de desarrollo).
- Sin comprobar en navegador: el envío desde Swagger (`/docs`) se probó reproduciendo su `Origin`.
- Las filas de `metadata.jobs` no se borran; no hay límite de trabajos encolados. Con un solo usuario local no se consideró necesario.
- Detener el worker con `Ctrl+C` durante un trabajo lo deja tomado hasta que venza el bloqueo (60 s) y cuenta como intento.

## Riesgos, deuda y acciones
- `--reload` no terminó de recargar en un backend lanzado en segundo plano, ni siquiera vigilando sólo el código; en una terminal no se comprobó. Si un cambio no aparece, reiniciar.
- `/fixtures` calcula la frescura sobre todos los partidos filtrados y la vista de revisiones vigentes se ordena en cada consulta. Con mucho más historial habrá que medir de nuevo.
- El contrato pedía el detalle con «lo que se sabe»: no hay marcador al descanso en silver.
- El registro de acceso de uvicorn incluye la cadena de consulta; el de la aplicación, no.

## Aceptación
Aceptado por el usuario el 2026-12-26. El Sprint 08 empieza por el diseño, que requiere aprobación antes de escribir código.
