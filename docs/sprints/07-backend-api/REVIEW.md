# Sprint 07 — Review
Estado: entrega 1 implementada, **sin aceptar**. Las entregas 2 a 4 no han empezado.

| Criterio | Evidencia real | Resultado |
|---|---|---|
| A07-01 | Entrega 1: pruebas unitarias y de integración, `docs/api/openapi.json` | PARCIAL |
| A07-02 | Entrega 2 | PENDING |
| A07-03 | Entrega 4 | PENDING |
| A07-04 | Entrega 1: tiempos, CORS, `Host`, inyección SQL y redacción de errores | PARCIAL |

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

## Riesgos, deuda y acciones
- `--reload` no cargó las rutas nuevas en un backend ya abierto: hay que reiniciarlo.
- `/fixtures` calcula la frescura sobre todos los partidos filtrados y la vista de revisiones vigentes se ordena en cada consulta. Con mucho más historial habrá que medir de nuevo.
- El contrato pedía el detalle con «lo que se sabe»: no hay marcador al descanso en silver.
- El registro de acceso de uvicorn incluye la cadena de consulta; el de la aplicación, no.

## Aceptación
Pendiente de revisión del usuario; no se autoriza la siguiente entrega automáticamente.
