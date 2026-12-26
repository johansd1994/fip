# Sprint 07 — Plan de pruebas
Entrega 1 ejecutada el 2026-12-26 (ver [review](REVIEW.md)); el resto, sin ejecutar. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A07-01 | Endpoints conforman OpenAPI | Pruebas valid/404/422/503/pagination/freshness/nullable. | PARCIAL: rutas de la entrega 1 pasan |
| A07-02 | Predicciones versionadas | Inputs cutoff/filter correctos, fallback/no model explícitos. | PENDING |
| A07-03 | Job idempotente y seguro | Mismo key no duplica, tipo no autorizado rechazado; sin URLs/paths arbitrarios. | PENDING |
| A07-04 | Performance medida y secrets no expuestos | p95 y hardware, CORS/SQL injection test, response redaction. | PARCIAL: rutas de la entrega 1 |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.

## Casos de la entrega 1
| Archivo | Qué comprueba |
|---|---|
| `tests/unit/test_query_rules.py` | Cursor manipulado o de otros filtros; estados de `freshness` |
| `tests/unit/test_api.py` | Válido, 404, 422, 503, 500, paginación, límites, `null`, `Host`, CORS, id de solicitud y registro sin datos sensibles (puertos falsos) |
| `tests/unit/test_openapi_snapshot.py` | OpenAPI al día, errores declarados y ejemplos válidos |
| `tests/integration/test_api_queries.py` | PostgreSQL: empates de inicio, filtros, `as_of`, inyección SQL, sólo lectura, tiempo máximo, base caída y métricas sin tiros ni xG |
