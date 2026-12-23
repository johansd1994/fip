# Sprint 02 — Plan de pruebas
Ejecutado; resultados en [REVIEW](REVIEW.md). Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A02-01 | Esquemas y FKs consistentes | Upgrade en DB prueba y consultas FK/uniques, downgrade seguro o estrategia explícita. | PASS |
| A02-02 | Replay idempotente sin pérdida de historia | Procesar fixtures dos veces: canonical counts estables, observaciones registradas; VAR correction nueva revisión. | PASS |
| A02-03 | Mappings ambiguos bloqueados | Colisiones same name y source ids distintos no se fusionan; audit mapping. | PASS dentro de una fuente |
| A02-04 | DQ y cuarentena verificables | Inyectar payload inválido, nulos, tipos erróneos y comprobar no publicación silver. | PASS |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
