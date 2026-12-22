# Sprint 12 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A12-01 | Entorno experimental y dataset válidos | CPU smoke, graph batching shape, test future/fixture split; blocked si deps no resuelven. | PENDING |
| A12-02 | Comparación justa y reproducible | Same cohort/split, seed/versions, CI, runtime and memory; GNN no obligado a ganar. | PENDING |
| A12-03 | Modelo utilizable o rechazo documentado | Checkpoint hash and parity, promotion/fallback si adecuado; sin predicción inventada. | PENDING |
| A12-04 | Cierre integral | E2E, docs/RF, licencias, backup/restore, reporte final y decisión siguiente fase. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
