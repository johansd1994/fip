# Sprint 07 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A07-01 | Endpoints conforman OpenAPI | Pruebas valid/404/422/503/pagination/freshness/nullable. | PENDING |
| A07-02 | Predicciones versionadas | Inputs cutoff/filter correctos, fallback/no model explícitos. | PENDING |
| A07-03 | Job idempotente y seguro | Mismo key no duplica, tipo no autorizado rechazado; sin URLs/paths arbitrarios. | PENDING |
| A07-04 | Performance medida y secrets no expuestos | p95 y hardware, CORS/SQL injection test, response redaction. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
